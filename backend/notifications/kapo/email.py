"""Record every delivery attempt before contacting the provider."""

from collections.abc import Callable
from datetime import timedelta
from uuid import UUID, uuid4

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone
from kapo_support.adapters import EmailProvider, Outcome, Payload, ProviderResult, Result

from .models import (
    DeliveryAttempt,
    EmailDelivery,
    Kind,
    Locale,
    Notification,
    NotificationPreferences,
    State,
)

MAX_ATTEMPTS = 5


class ContextUnavailable(RuntimeError):
    """The source could not be reached, before any provider submission."""


def queue_notice(
    *, user_id: UUID, kind: Kind, subject_ref: UUID, identity: UUID, recipient: str, locale: str
) -> Notification:
    """Deduplicate command notices by source identity and matches by user/listing."""
    if kind not in Kind.values or locale not in Locale.values:
        raise ValidationError("Unsupported notification kind or language")
    validate_email(recipient)
    scope = subject_ref if kind == Kind.SAVED_MATCH else identity
    dedup_key = f"{kind}:{user_id}:{scope}"
    with transaction.atomic():
        notice, created = Notification.objects.get_or_create(
            dedup_key=dedup_key,
            defaults={"user_id": user_id, "kind": kind, "subject_ref": subject_ref},
        )
        if not created and notice.subject_ref != subject_ref:
            raise ValidationError("Notification identity already refers to another subject")
        if created:
            EmailDelivery.objects.create(
                notification=notice,
                stable_message_id=f"<{uuid4()}@notifications.kapo.invalid>",
                recipient=recipient,
                locale=locale,
            )
        return notice


def process_one(
    provider: EmailProvider,
    load_context: Callable[[Notification], Payload | None],
    *,
    kinds: tuple[Kind, ...] | None = None,
) -> bool:
    """Process one ready job. Context may be resolved privately by the source owner."""
    now = timezone.now()
    with transaction.atomic():
        jobs = EmailDelivery.objects.filter(state=State.QUEUED, available_at__lte=now).order_by(
            "available_at", "pk"
        )
        if kinds is not None:
            jobs = jobs.filter(notification__kind__in=kinds)
        job = jobs.select_for_update().first()
        if job is None:
            return False
        notice = job.notification
        if (
            notice.kind == Kind.SAVED_MATCH
            and not hasattr(notice, "savedmatchorigin")
            and not NotificationPreferences.objects.filter(
                user_id=notice.user_id, saved_search_email_enabled=True
            ).exists()
        ):
            job.state = State.SUPPRESSED
            job.save(update_fields=["state"])
            return True
        job.state = State.SENDING
        job.attempts += 1
        job.save(update_fields=["state", "attempts"])
        attempt = DeliveryAttempt.objects.create(delivery=job, number=job.attempts)

    try:
        payload = load_context(notice)
    except ContextUnavailable:
        result = ProviderResult(
            Outcome.FAILED, timezone.now(), error_code="SOURCE_UNAVAILABLE", retryable=True
        )
        _complete_attempt(job.pk, attempt.pk, result)
    else:
        result = (
            None
            if payload is None
            else provider.submit(
                notice.id,
                job.stable_message_id,
                job.locale,
                job.recipient,
                notice.content_ref,
                payload,
            )
        )
        _complete_attempt(job.pk, attempt.pk, result)
    return True


def _complete_attempt(job_id: UUID, attempt_id: int, result: Result | None) -> None:
    with transaction.atomic():
        job = EmailDelivery.objects.select_for_update().get(pk=job_id)
        if job.state != State.SENDING:
            return
        attempt = DeliveryAttempt.objects.filter(
            pk=attempt_id, delivery=job, number=job.attempts, finished_at__isnull=True
        ).first()
        if attempt is None:
            return
        if result is None:
            outcome = State.SUPPRESSED
        elif result.outcome == Outcome.SUCCEEDED:
            outcome = State.ACCEPTED
        elif result.outcome in {Outcome.PENDING, Outcome.UNKNOWN}:
            outcome = State.UNKNOWN
        else:
            outcome = State.FAILED
        attempt.outcome = outcome
        attempt.error_code = (result.error_code or "") if result is not None else "SOURCE_INACTIVE"
        attempt.finished_at = timezone.now()
        attempt.save(update_fields=["outcome", "error_code", "finished_at"])
        job.state = outcome
        job.provider_ref = (result.reference or "") if result is not None else ""
        if result is not None and result.retryable and job.attempts < MAX_ATTEMPTS:
            job.state = State.QUEUED
            job.available_at = attempt.finished_at + timedelta(seconds=2**job.attempts)
        job.save(update_fields=["state", "provider_ref", "available_at"])


def mark_interrupted(older_than: timedelta) -> int:
    """An abandoned send is ambiguous even if the worker received no response."""
    deadline = timezone.now() - older_than
    candidates = DeliveryAttempt.objects.filter(
        finished_at__isnull=True, started_at__lt=deadline, outcome=State.SENDING
    ).values_list("delivery_id", flat=True)
    recovered = 0
    for job_id in list(candidates):
        with transaction.atomic():
            job = EmailDelivery.objects.select_for_update().get(pk=job_id)
            if job.state != State.SENDING:
                continue
            updated = DeliveryAttempt.objects.filter(
                delivery=job, number=job.attempts, finished_at__isnull=True, started_at__lt=deadline
            ).update(
                outcome=State.UNKNOWN, error_code="WORKER_INTERRUPTED", finished_at=timezone.now()
            )
            if updated:
                job.state = State.UNKNOWN
                job.save(update_fields=["state"])
                recovered += 1
    return recovered


def reconcile(delivery_id: UUID, provider: EmailProvider) -> bool:
    """Use definitive provider evidence. No record or a timeout stays ambiguous."""
    job = EmailDelivery.objects.get(pk=delivery_id)
    if job.state not in {State.UNKNOWN, State.ACCEPTED}:
        return False
    result = provider.lookup_submission(job.stable_message_id)
    if result.outcome == Outcome.SUCCEEDED:
        delivered = result.value is not None and result.value.get("delivered") is True
        return bool(
            EmailDelivery.objects.filter(pk=job.pk, state=job.state, attempts=job.attempts).update(
                state=State.DELIVERED if delivered else State.ACCEPTED,
                provider_ref=result.reference or job.provider_ref,
            )
        )
    if job.state == State.UNKNOWN and result.outcome == Outcome.FAILED and result.retryable:
        return bool(
            EmailDelivery.objects.filter(
                pk=job.pk, state=State.UNKNOWN, attempts=job.attempts
            ).update(
                state=State.QUEUED if job.attempts < MAX_ATTEMPTS else State.FAILED,
                available_at=timezone.now() + timedelta(seconds=2**job.attempts),
            )
        )
    return False
