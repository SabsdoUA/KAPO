"""Persistence, failure handling and broker acknowledgement tests for T013."""

import json
import subprocess
from pathlib import Path
from uuid import uuid4

import pytest


def envelope(version=1):
    return {
        "event_id": str(uuid4()),
        "aggregate_id": str(uuid4()),
        "aggregate_version": version,
        "aggregate_type": "listing",
        "type": "listing.published",
        "schema_version": 1,
        "producer": "Marketplace",
        "occurred_at": "2026-11-21T12:00:00Z",
        "correlation_id": str(uuid4()),
        "causation_id": None,
        "data": {"category_id": str(uuid4())},
    }


def test_publish_before_marking_and_replay_after_lease_expiry(owner_databases):
    from datetime import timedelta

    from django.db import transaction
    from django.utils import timezone
    from kapo_support.events import OutboxRelay, enqueue
    from kapo_support.records import Outbox

    now = timezone.now()
    event = envelope()
    with transaction.atomic():
        row = enqueue(event)
    sent = []

    def crash_after_publish(topic, key, value):
        sent.append((topic, key, value))
        raise SystemExit(1)

    with pytest.raises(SystemExit):
        OutboxRelay("events", crash_after_publish).run_once(now=now + timedelta(seconds=1))
    row.refresh_from_db()
    assert row.publish_state == "pending"
    later = envelope(2)
    later["aggregate_id"] = event["aggregate_id"]
    with transaction.atomic():
        enqueue(later)
    relay = OutboxRelay("events", lambda *record: sent.append(record))
    assert not relay.run_once(now=row.lease_until - timedelta(seconds=1))
    assert relay.run_once(now=row.lease_until + timedelta(seconds=1))
    assert relay.run_once(now=row.lease_until + timedelta(seconds=2))
    assert [json.loads(record[2])["event_id"] for record in sent] == [
        event["event_id"],
        event["event_id"],
        later["event_id"],
    ]
    assert all(record[1] == event["aggregate_id"].encode() for record in sent)
    assert Outbox.objects.filter(event_id=row.event_id, publish_state="sent").exists()


def test_commit_offset_only_after_effect_and_skip_duplicate(owner_databases):
    from django.db import connections
    from kapo_support.events import EventConsumer
    from kapo_support.records import Inbox

    event = envelope()
    calls = []

    def apply(payload, using):
        assert connections[using].in_atomic_block
        calls.append(payload["event_id"])

    def commit():
        assert not connections["default"].in_atomic_block
        assert Inbox.objects.filter(consumer="index", event_id=event["event_id"]).exists()

    consumer = EventConsumer("index", lambda _: None, apply, lambda *_: None)
    for _ in range(2):
        consumer.handle(json.dumps(event).encode(), source=("events", 0, 8), commit=commit)
    assert calls == [event["event_id"]]


def test_failed_effect_remains_replayable_and_dlq_precedes_commit(owner_databases):
    from kapo_support.events import EventConsumer
    from kapo_support.records import Inbox

    event = envelope()
    steps = []

    def failed_effect(event, using):
        raise RuntimeError("rollback")

    consumer = EventConsumer(
        "retry",
        lambda _: None,
        failed_effect,
        lambda *record: steps.append(record),
        sleep=lambda _: None,
    )
    with pytest.raises(RuntimeError, match="rollback"):
        consumer.handle(
            json.dumps(event).encode(), source=("events", 0, 9), commit=lambda: steps.append("ack")
        )
    assert not Inbox.objects.filter(consumer="retry", event_id=event["event_id"]).exists()
    assert not steps
    consumer.handle(b"not JSON", source=("events", 0, 10), commit=lambda: steps.append("ack"))
    assert steps[1:] == ["ack"]
    assert json.loads(steps[0][2])["offset"] == 10


def test_reconcile_versions_before_applying_and_ignore_older_events(owner_databases):
    from kapo_support.events import EventConsumer
    from kapo_support.records import IdempotencyRecord

    state = IdempotencyRecord.objects.create(
        actor=uuid4(), route="projection", key=str(uuid4()), request_hash="0" * 64
    )

    def version(event, using):
        return int(
            IdempotencyRecord.objects.using(using).select_for_update().get(pk=state.pk).request_hash
        )

    def apply(event, using):
        IdempotencyRecord.objects.using(using).filter(pk=state.pk).update(
            request_hash=str(event["aggregate_version"])
        )

    def reconcile(event):
        assert event["aggregate_version"] == 2
        IdempotencyRecord.objects.filter(pk=state.pk, request_hash="0" * 64).update(
            request_hash="1"
        )

    consumer = EventConsumer(
        "versioned",
        lambda _: None,
        apply,
        lambda *_: None,
        version=version,
        reconcile=reconcile,
        sleep=lambda _: None,
    )
    event = envelope(2)
    stale = {**event, "event_id": str(uuid4()), "aggregate_version": 1}
    for offset, payload in enumerate([event, stale]):
        consumer.handle(
            json.dumps(payload).encode(), source=("events", 0, offset), commit=lambda: None
        )
    state.refresh_from_db()
    assert state.request_hash == "2"


@pytest.mark.skipif(
    not (Path(__file__).resolve().parents[2] / "artifacts/test-stack/.env").is_file(),
    reason="Requires the isolated TestStack",
)
def test_postgres_kafka_crash_replay():
    root = Path(__file__).resolve().parents[2]
    probe = Path(__file__).with_name("event_replay_probe.py")
    schema = root / "packages/contracts/events/catalog.schema.json"
    result = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--network",
            "kapo-test_default",
            "--env-file",
            str(root / "artifacts/test-stack/.env"),
            "--env",
            "PYTHONPATH=/source",
            "--mount",
            f"type=bind,source={root / 'packages/service-support'},target=/source,readonly",
            "--mount",
            f"type=bind,source={probe},target=/probe.py,readonly",
            "--mount",
            f"type=bind,source={schema},target=/contract.json,readonly",
            "kapo-backend:test",
            "python",
            "/probe.py",
        ],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    assert "PostgreSQL and Kafka crash/replay probe passed." in result.stdout
