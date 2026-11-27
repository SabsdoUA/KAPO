"""Owner-local event delivery with at-least-once broker semantics."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime, timedelta
from time import sleep
from typing import Any, Protocol
from uuid import UUID

from django.db import connections, transaction
from django.db.models import Exists, F, OuterRef, Q
from django.utils import timezone
from jsonschema.exceptions import ValidationError

from .records import Inbox, Outbox

Event = dict[str, Any]
Publish = Callable[[str, bytes, bytes], None]
Source = tuple[str, int, int]


class KafkaProducer(Protocol):
    def produce(
        self, topic: str, *, key: bytes, value: bytes, on_delivery: Callable[[Any, Any], None]
    ) -> None: ...

    def flush(self, timeout: float) -> int: ...


def kafka_publisher(producer: KafkaProducer, *, timeout: float = 10) -> Publish:
    """Adapt a dedicated Kafka producer to require delivery acknowledgement."""
    if timeout <= 0:
        raise ValueError("Publish timeout must be positive")

    def publish(topic: str, key: bytes, value: bytes) -> None:
        acknowledged = False

        def delivered(error: Any, _message: Any) -> None:
            nonlocal acknowledged
            acknowledged = error is None

        producer.produce(topic, key=key, value=value, on_delivery=delivered)
        if producer.flush(timeout) or not acknowledged:
            raise RuntimeError("Kafka did not acknowledge delivery")

    return publish


class InvalidEvent(ValueError):
    """A permanent envelope or schema error."""


class VersionGap(RuntimeError):
    """The source owner must reconcile this aggregate before replay."""


def _identity(event: Event) -> tuple[UUID, UUID, int, str]:
    try:
        event_id = UUID(event["event_id"])
        aggregate_id = UUID(event["aggregate_id"])
        version = event["aggregate_version"]
        kind = event["type"]
        if type(version) is not int or version < 0 or not isinstance(kind, str) or not kind:
            raise ValueError
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise InvalidEvent("Invalid event identity") from error
    return event_id, aggregate_id, version, kind


def enqueue(event: Event, *, using: str = "default") -> Outbox:
    """Persist a validated envelope in the caller's domain transaction."""
    if not connections[using].in_atomic_block:
        raise RuntimeError("Enqueue requires an owner transaction")
    event_id, aggregate_id, version, kind = _identity(event)
    return Outbox.objects.using(using).create(
        event_id=event_id,
        aggregate_id=aggregate_id,
        aggregate_version=version,
        type=kind,
        payload=event,
    )


def _encode(value: Event) -> bytes:
    return json.dumps(value, separators=(",", ":"), allow_nan=False).encode()


def _backoff(attempt: int) -> int:
    return min(1 << min(attempt, 9), 300)


class OutboxRelay:
    """Lease one row, publish outside the DB transaction, then confirm the lease.

    The publisher must return only after broker acknowledgement. Give its delivery
    timeout less time than the lease. A crash after acknowledgement can repeat an
    event, so consumers must deduplicate by event ID.
    """

    def __init__(
        self, topic: str, publish: Publish, *, using: str = "default", lease_seconds: int = 60
    ) -> None:
        if lease_seconds <= 0:
            raise ValueError("Lease must be positive")
        self.topic = topic
        self.publish = publish
        self.using = using
        self.lease = timedelta(seconds=lease_seconds)

    def run_once(self, *, now: datetime | None = None) -> bool:
        if connections[self.using].in_atomic_block:
            raise RuntimeError("Run the relay outside domain transactions")
        clock = now or timezone.now()
        deadline = clock + self.lease
        pending = Outbox.objects.using(self.using).filter(publish_state="pending")
        earlier = pending.filter(aggregate_id=OuterRef("aggregate_id")).filter(
            Q(aggregate_version__lt=OuterRef("aggregate_version"))
            | Q(
                aggregate_version=OuterRef("aggregate_version"),
                created_at__lt=OuterRef("created_at"),
            )
            | Q(
                aggregate_version=OuterRef("aggregate_version"),
                created_at=OuterRef("created_at"),
                event_id__lt=OuterRef("event_id"),
            )
        )
        eligible = pending.filter(available_at__lte=clock).filter(
            Q(lease_until__isnull=True) | Q(lease_until__lte=clock)
        )
        row = eligible.filter(~Exists(earlier)).order_by("available_at", "event_id").first()
        if row is None or not eligible.filter(pk=row.pk).filter(~Exists(earlier)).update(
            lease_until=deadline, attempts=F("attempts") + 1
        ):
            return False
        claimed = pending.filter(pk=row.pk, lease_until=deadline)
        try:
            self.publish(self.topic, str(row.aggregate_id).encode(), _encode(row.payload))
        except Exception:
            claimed.update(
                lease_until=None,
                available_at=(now or timezone.now()) + timedelta(seconds=_backoff(row.attempts)),
            )
            raise
        claimed.update(publish_state="sent", lease_until=None)
        return True


class EventConsumer:
    """Handle one ordered broker record and advance its offset only after success.

    The caller must stop on a raised error and restart at the committed offset.
    For versioned projections, version() must lock or serialize the projection
    with apply(). reconcile() can fetch and install an authoritative snapshot
    outside the inbox transaction, without overwriting newer local state.
    """

    def __init__(
        self,
        name: str,
        validate: Callable[[Event], None],
        apply: Callable[[Event, str], None],
        publish: Publish,
        *,
        version: Callable[[Event, str], int] | None = None,
        reconcile: Callable[[Event], None] | None = None,
        dlq_topic: str = "kapo.events.dlq",
        using: str = "default",
        max_attempts: int = 3,
        sleep: Callable[[float], None] = sleep,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("At least one attempt is required")
        self.name = name
        self.validate = validate
        self.apply = apply
        self.publish = publish
        self.version = version
        self.reconcile = reconcile
        self.dlq_topic = dlq_topic
        self.using = using
        self.max_attempts = max_attempts
        self.sleep = sleep

    def _apply_once(self, event: Event, event_id: UUID, incoming: int) -> None:
        with transaction.atomic(using=self.using, durable=True):
            _, created = Inbox.objects.using(self.using).get_or_create(
                consumer=self.name, event_id=event_id
            )
            if not created:
                return
            if self.version is not None:
                current = self.version(event, self.using)
                if incoming <= current:
                    return
                if incoming > current + 1:
                    raise VersionGap("Missing aggregate versions")
            self.apply(event, self.using)

    def handle(self, value: bytes | None, *, source: Source, commit: Callable[[], None]) -> None:
        if connections[self.using].in_atomic_block:
            raise RuntimeError("Handle broker records outside domain transactions")
        event_id = None
        try:
            event = json.loads(value) if value is not None else None
            if not isinstance(event, dict):
                raise InvalidEvent("Expected an event object")
            event_id, _, incoming, _ = _identity(event)
            self.validate(event)
        except (UnicodeError, json.JSONDecodeError, InvalidEvent, ValidationError):
            topic, partition, offset = source
            key = str(event_id) if event_id is not None else f"{topic}:{partition}:{offset}"
            self.publish(
                self.dlq_topic,
                key.encode(),
                _encode(
                    {
                        "consumer": self.name,
                        "topic": topic,
                        "partition": partition,
                        "offset": offset,
                        "event_id": str(event_id) if event_id is not None else None,
                        "reason": "invalid_event",
                    }
                ),
            )
            commit()
            return
        for attempt in range(self.max_attempts):
            try:
                self._apply_once(event, event_id, incoming)
            except Exception as error:
                if attempt + 1 == self.max_attempts:
                    raise
                self.sleep(_backoff(attempt))
                if isinstance(error, VersionGap) and self.reconcile is not None:
                    self.reconcile(event)
            else:
                commit()
                return
