"""Exercise migrations and record invariants against isolated owner databases."""

from uuid import uuid4

import pytest
from django.db import IntegrityError, connections, transaction


def test_inbox_deduplicates_per_consumer_and_owner(owner_databases):
    from kapo_support.records import Inbox

    event_id = uuid4()
    Inbox.objects.create(consumer="projection", event_id=event_id)
    with pytest.raises(IntegrityError), transaction.atomic():
        Inbox.objects.create(consumer="projection", event_id=event_id)
    Inbox.objects.create(consumer="alerts", event_id=event_id)
    Inbox.objects.using("other_owner").create(consumer="projection", event_id=event_id)


def test_outbox_rolls_back_with_owner_transaction(owner_databases):
    from kapo_support.records import Outbox

    event_id = uuid4()
    with pytest.raises(RuntimeError, match="abort"), transaction.atomic():
        Outbox.objects.create(
            event_id=event_id,
            type="listing.published",
            aggregate_id=uuid4(),
            aggregate_version=1,
            payload={"category_id": str(uuid4())},
        )
        raise RuntimeError("abort")
    assert not Outbox.objects.filter(event_id=event_id).exists()


def test_idempotency_reopens_same_command_and_rejects_changed_body(owner_databases):
    from kapo_support.records import IdempotencyConflict, IdempotencyRecord

    scope = {"actor": uuid4(), "route": "checkout.attempt", "key": str(uuid4())}
    record, created = IdempotencyRecord.claim(**scope, body={"a": 1, "b": 2})
    assert created
    connections["default"].close()
    replay, created = IdempotencyRecord.claim(**scope, body={"b": 2, "a": 1})
    assert replay.pk == record.pk
    assert not created
    with pytest.raises(IdempotencyConflict):
        IdempotencyRecord.claim(**scope, body={"a": 2, "b": 2})
    _, created = IdempotencyRecord.claim(**{**scope, "route": "checkout.cancel"}, body={"a": 2})
    assert created


def test_audit_rejects_free_text_and_records_correlation(owner_databases):
    from django.core.exceptions import ValidationError
    from kapo_support.records import AuditRecord

    correlation_id = uuid4()
    fields = dict(actor=uuid4(), target=uuid4(), correlation_id=correlation_id, outcome="denied")
    with pytest.raises(ValidationError):
        AuditRecord.record(**fields, action="private message or token")
    audit = AuditRecord.record(**fields, action="offer.accept")
    assert AuditRecord.objects.get(pk=audit.pk).correlation_id == correlation_id
