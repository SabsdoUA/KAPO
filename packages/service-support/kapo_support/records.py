"""Infrastructure records migrated in each owning service's database."""

from __future__ import annotations

import json
from datetime import datetime
from hmac import compare_digest
from typing import Any
from uuid import UUID, uuid4

from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone
from django.utils.crypto import salted_hmac


class Outbox(models.Model):
    """Persist an event alongside its domain change in the same transaction.

    Payloads must be assembled from the domain event contract, never from raw
    request bodies, provider callbacks or private evidence.
    """

    event_id: models.UUIDField[UUID, UUID] = models.UUIDField(
        primary_key=True, default=uuid4, editable=False
    )
    type: models.CharField[str, str] = models.CharField(max_length=128)
    aggregate_id: models.UUIDField[UUID, UUID] = models.UUIDField()
    aggregate_version: models.PositiveBigIntegerField[int, int] = models.PositiveBigIntegerField()
    payload = models.JSONField()
    publish_state: models.CharField[str, str] = models.CharField(
        max_length=12, choices=(("pending", "Pending"), ("sent", "Sent")), default="pending"
    )
    created_at: models.DateTimeField[datetime, datetime] = models.DateTimeField(
        default=timezone.now
    )
    available_at: models.DateTimeField[datetime, datetime] = models.DateTimeField(
        default=timezone.now
    )
    lease_until: models.DateTimeField[datetime | None, datetime | None] = models.DateTimeField(
        null=True
    )
    attempts: models.PositiveIntegerField[int, int] = models.PositiveIntegerField(default=0)

    class Meta:
        indexes = [
            models.Index(fields=["publish_state", "available_at"], name="outbox_ready_scan"),
            models.Index(
                fields=["aggregate_id", "publish_state", "aggregate_version"],
                name="outbox_aggregate_pending",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(publish_state__in=["pending", "sent"]),
                name="outbox_valid_publish_state",
            )
        ]


class Inbox(models.Model):
    """Store the deduplication marker in the transaction that applies the event."""

    id: models.UUIDField[UUID, UUID] = models.UUIDField(
        primary_key=True, default=uuid4, editable=False
    )
    consumer: models.CharField[str, str] = models.CharField(max_length=128)
    event_id: models.UUIDField[UUID, UUID] = models.UUIDField()
    applied_at: models.DateTimeField[datetime, datetime] = models.DateTimeField(
        default=timezone.now
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["consumer", "event_id"], name="inbox_consumer_event")
        ]


class IdempotencyConflict(ValueError):
    """The same actor and route already used this key with a different request."""


class IdempotencyRecord(models.Model):
    """Durable command identity and result reference without a raw body or TTL."""

    id: models.UUIDField[UUID, UUID] = models.UUIDField(
        primary_key=True, default=uuid4, editable=False
    )
    actor: models.UUIDField[UUID, UUID] = models.UUIDField()
    route: models.CharField[str, str] = models.CharField(max_length=255)
    key: models.CharField[str, str] = models.CharField(max_length=255)
    request_hash: models.CharField[str, str] = models.CharField(max_length=64)
    result_ref: models.UUIDField[UUID | None, UUID | None] = models.UUIDField(null=True, blank=True)
    state: models.CharField[str, str] = models.CharField(
        max_length=12,
        choices=(("pending", "Pending"), ("succeeded", "Succeeded"), ("failed", "Failed")),
        default="pending",
    )
    created_at: models.DateTimeField[datetime, datetime] = models.DateTimeField(
        default=timezone.now
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["actor", "route", "key"], name="idem_actor_route_key"),
            models.CheckConstraint(
                condition=models.Q(state__in=["pending", "succeeded", "failed"]),
                name="idem_valid_state",
            ),
        ]

    @classmethod
    def claim(
        cls, *, actor: UUID, route: str, key: str, body: Any, using: str = "default"
    ) -> tuple[IdempotencyRecord, bool]:
        """Get or create a command in the owner's database using a canonical JSON digest.

        A duplicate resumes the existing command. The caller must run this
        inside its local transaction when committing a related domain change.
        The owner's secret must remain stable throughout the replay horizon.
        """
        if not route or len(route) > 255 or not key or len(key) > 255:
            raise ValueError("Invalid command route or idempotency key")
        canonical = json.dumps(
            body, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        )
        fingerprint = salted_hmac("kapo.command.body.v1", canonical, algorithm="sha256").hexdigest()
        record, created = cls.objects.using(using).get_or_create(
            actor=actor, route=route, key=key, defaults={"request_hash": fingerprint}
        )
        if not compare_digest(record.request_hash, fingerprint):
            raise IdempotencyConflict("Idempotency key already used for a different request")
        return record, created


class AuditRecord(models.Model):
    """Record only actor and resource identifiers and application-defined codes."""

    id: models.UUIDField[UUID, UUID] = models.UUIDField(
        primary_key=True, default=uuid4, editable=False
    )
    actor: models.UUIDField[UUID, UUID] = models.UUIDField()
    action: models.CharField[str, str] = models.CharField(
        max_length=100, validators=[RegexValidator(r"\A[a-z][a-z0-9_.-]*\Z")]
    )
    target: models.UUIDField[UUID | None, UUID | None] = models.UUIDField(null=True, blank=True)
    outcome: models.CharField[str, str] = models.CharField(
        max_length=32, validators=[RegexValidator(r"\A[a-z][a-z0-9_.-]*\Z")]
    )
    time: models.DateTimeField[datetime, datetime] = models.DateTimeField(default=timezone.now)
    correlation_id: models.UUIDField[UUID, UUID] = models.UUIDField()

    @classmethod
    def record(
        cls,
        *,
        actor: UUID,
        action: str,
        target: UUID | None,
        outcome: str,
        correlation_id: UUID,
        using: str = "default",
    ) -> AuditRecord:
        audit = cls(
            actor=actor,
            action=action,
            target=target,
            outcome=outcome,
            correlation_id=correlation_id,
        )
        audit.full_clean()
        audit.save(using=using, force_insert=True)
        return audit
