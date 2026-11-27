"""Run inside the Compose network with Django, PostgreSQL and Kafka clients."""

import json
import os
from datetime import timedelta
from time import monotonic
from uuid import uuid4

import django
from confluent_kafka import Consumer, Producer, TopicPartition
from confluent_kafka.admin import AdminClient, NewTopic
from django.conf import settings
from django.core.management import call_command
from django.db import connection, transaction
from django.utils import timezone
from jsonschema import Draft202012Validator
from kapo_support.service import service_settings


def run(topic, validator):
    from kapo_support.events import EventConsumer, OutboxRelay, enqueue, kafka_publisher
    from kapo_support.records import AuditRecord, Inbox

    bootstrap = "kafka:9092"
    group = f"{topic}-reader"
    producer = Producer({"bootstrap.servers": bootstrap, "acks": "all", "message.timeout.ms": 8000})
    publish = kafka_publisher(producer)
    base = {
        "type": "listing.published",
        "schema_version": 1,
        "producer": "Marketplace",
        "aggregate_type": "listing",
        "aggregate_id": str(uuid4()),
        "occurred_at": "2026-11-21T12:00:00Z",
        "correlation_id": str(uuid4()),
        "causation_id": None,
    }
    events = [
        {
            **base,
            "event_id": str(uuid4()),
            "aggregate_version": v,
            "data": {
                "listing_id": base["aggregate_id"],
                "revision_id": str(uuid4()),
                "category_id": str(uuid4()),
                "version": v,
            },
        }
        for v in (1, 2)
    ]
    with transaction.atomic():
        for event in events:
            validator.validate(event)
            enqueue(event)
    started = timezone.now()

    def crash(topic, key, value):
        publish(topic, key, value)
        raise SystemExit("simulated crash after broker acknowledgement")

    try:
        OutboxRelay(topic, crash).run_once(now=started)
    except SystemExit:
        pass
    else:
        raise AssertionError("Expected a crash after publishing")
    relay = OutboxRelay(topic, publish)
    assert not relay.run_once(now=started + timedelta(seconds=59))
    assert relay.run_once(now=started + timedelta(seconds=61))
    assert relay.run_once(now=started + timedelta(seconds=62))

    def connect():
        client = Consumer(
            {
                "bootstrap.servers": bootstrap,
                "group.id": group,
                "enable.auto.commit": False,
                "auto.offset.reset": "earliest",
            }
        )
        client.subscribe([topic])
        return client

    def next_record(client):
        deadline = monotonic() + 25
        while monotonic() < deadline:
            message = client.poll(1)
            if message is not None:
                assert not message.error(), "Kafka poll failed"
                return message
        raise AssertionError("Kafka replay timed out")

    def effect(event, using):
        AuditRecord.record(
            actor=uuid4(),
            action="listing.project",
            outcome="applied",
            target=event["aggregate_id"],
            correlation_id=event["correlation_id"],
            using=using,
        )

    handler = EventConsumer(group, validator.validate, effect, publish)
    client = connect()
    try:
        message = next_record(client)
        assert json.loads(message.value())["event_id"] == events[0]["event_id"]

        def crash_before_commit():
            assert not connection.in_atomic_block
            assert Inbox.objects.filter(consumer=group, event_id=events[0]["event_id"]).exists()
            raise SystemExit("simulated crash after database commit")

        try:
            handler.handle(
                message.value(), source=(topic, 0, message.offset()), commit=crash_before_commit
            )
        except SystemExit:
            pass
        else:
            raise AssertionError("Expected a crash before offset commit")
    finally:
        client.close()

    client = connect()
    try:
        seen = []
        for expected_offset in range(3):
            message = next_record(client)
            assert message.offset() == expected_offset
            seen.append(json.loads(message.value())["event_id"])

            def commit(message=message):
                assert not connection.in_atomic_block
                result = client.commit(message=message, asynchronous=False)
                assert len(result) == 1 and not result[0].error
                assert result[0].offset == message.offset() + 1

            handler.handle(message.value(), source=(topic, 0, message.offset()), commit=commit)
        assert seen == [events[0]["event_id"], events[0]["event_id"], events[1]["event_id"]]
        assert client.committed([TopicPartition(topic, 0)], timeout=5)[0].offset == 3
        assert Inbox.objects.filter(consumer=group).count() == 2
        assert AuditRecord.objects.count() == 2
    finally:
        client.close()


def main():
    probe = f"replay_{uuid4().hex}"
    options = service_settings("marketplace", {**os.environ, "APP_ENV": "test"})
    settings.configure(**{**options, "INSTALLED_APPS": ["kapo_support"]})
    django.setup()
    admin = AdminClient({"bootstrap.servers": "kafka:9092"})
    admin.create_topics([NewTopic(probe, 1, 1)])[probe].result(15)
    try:
        with connection.cursor() as cursor:
            cursor.execute(f'CREATE SCHEMA "{probe}"')
        try:
            with connection.cursor() as cursor:
                cursor.execute(f'SET search_path TO "{probe}"')
            call_command("migrate", verbosity=0)
            with open("/contract.json", encoding="utf-8") as schema:
                run(probe, Draft202012Validator(json.load(schema)))
        finally:
            with connection.cursor() as cursor:
                cursor.execute("RESET search_path")
                cursor.execute(f'DROP SCHEMA "{probe}" CASCADE')
    finally:
        admin.delete_topics([probe])[probe].result(15)
    print("PostgreSQL and Kafka crash/replay probe passed.")


if __name__ == "__main__":
    main()
