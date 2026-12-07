"""Deliver saved-search events through the notification owner."""

from datetime import timedelta
from uuid import UUID, uuid4

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from kapo_support.events import EventConsumer, InvalidEvent
from kapo_support.http import ApiProblem
from kapo_support.private_api import signed_json

from .email import ContextUnavailable
from .models import (
    ChatDelivery,
    EmailDelivery,
    Kind,
    Locale,
    Notification,
    NotificationPreferences,
    SavedMatchOrigin,
    State,
)


def _eligible(actor, listing, version):
    reply = signed_json(
        "ai-search",
        "/internal/v1/ai/match-eligibility",
        issuer="notifications",
        audience="ai-search",
        key=settings.AI_SEARCH_NOTIFICATIONS_KEY,
        actor=actor,
        payload={"listing_id": str(listing), "listing_version": version},
        unavailable_code="SEARCH_UNAVAILABLE",
    )
    if type(reply.get("eligible")) is not bool:
        raise ContextUnavailable("AI/Search returned an unknown match state.")
    return reply["eligible"]


def _recipient(actor):
    return signed_json(
        "identity",
        "/internal/v1/identity/saved-match-recipient",
        issuer="notifications",
        audience="identity",
        key=settings.IDENTITY_NOTIFICATIONS_KEY,
        actor=actor,
        payload={},
        unavailable_code="IDENTITY_UNAVAILABLE",
    )


def saved_matches(publish):
    def validate(event):
        if event["type"] != "saved_search.matched":
            return
        try:
            data = event["data"]
            if (
                event.get("producer") != "AI/Search"
                or event.get("schema_version") != 1
                or UUID(data["match_id"]) != UUID(event["aggregate_id"])
                or type(data["listing_version"]) is not int
                or data["listing_version"] < 0
            ):
                raise ValueError
            UUID(data["listing_id"])
            UUID(data["user_id"])
            for source in data.get("source_searches", []):
                UUID(source["id"])
        except (TypeError, ValueError, KeyError, AttributeError):
            raise InvalidEvent("Invalid saved search match.") from None

    def apply(event, _using):
        if event["type"] != "saved_search.matched":
            return
        data = event["data"]
        user, listing = UUID(data["user_id"]), UUID(data["listing_id"])
        version = data["listing_version"]
        if not _eligible(user, listing, version):
            return
        notice, created = Notification.objects.get_or_create(
            dedup_key=f"{Kind.SAVED_MATCH}:{user}:{listing}",
            defaults={"user_id": user, "kind": Kind.SAVED_MATCH, "subject_ref": listing},
        )
        if not created:
            return
        sources = sorted({str(UUID(source["id"])) for source in data.get("source_searches", [])})
        SavedMatchOrigin.objects.create(
            notification=notice, listing_version=version, source_searches=sources
        )
        ChatDelivery.objects.create(notification=notice)
        if NotificationPreferences.objects.filter(
            user_id=user, saved_search_email_enabled=True
        ).exists():
            address = _recipient(user)
            if address.get("recipient") and address.get("locale") in Locale.values:
                EmailDelivery.objects.create(
                    notification=notice,
                    recipient=address["recipient"],
                    locale=address["locale"],
                    stable_message_id=f"<{uuid4()}@notifications.kapo.invalid>",
                )

    return EventConsumer("notifications.saved-matches", validate, apply, publish)


def delivery_context(notice):
    try:
        eligible = _eligible(
            notice.user_id, notice.subject_ref, notice.savedmatchorigin.listing_version
        )
        if not eligible:
            return None
        recipient = _recipient(notice.user_id).get("recipient")
    except ApiProblem as error:
        raise ContextUnavailable("Could not recheck saved-search email eligibility.") from error
    if (
        not recipient
        or not EmailDelivery.objects.filter(notification=notice, recipient=recipient).exists()
    ):
        return None
    if not NotificationPreferences.objects.filter(
        user_id=notice.user_id, saved_search_email_enabled=True
    ).exists():
        return None
    return {"link": f"{settings.KAPO_PUBLIC_ORIGIN}/listings/{notice.subject_ref}"}


CHAT_RETRY = (5, 30, 120, 600, 1800)


def _post_chat(payload):
    return signed_json(
        settings.NOTIFICATIONS_MESSAGING_HOST,
        "/internal/v1/messaging/system-inbox",
        issuer="notifications",
        audience="messaging",
        key=settings.MESSAGING_NOTIFICATIONS_KEY,
        payload=payload,
        unavailable_code="MESSAGING_UNAVAILABLE",
    )


def deliver_chat_one() -> bool:
    """Post one ready saved-search match to the account's KAPO chat, once."""
    if not settings.MESSAGING_NOTIFICATIONS_KEY:
        return False
    now = timezone.now()
    with transaction.atomic():
        job = (
            # Lock only the job row: PostgreSQL refuses FOR UPDATE across the
            # outer join to the match origin.
            ChatDelivery.objects.select_for_update(skip_locked=True, of=("self",))
            .select_related("notification")
            .filter(state=State.QUEUED, available_at__lte=now)
            .order_by("available_at", "pk")
            .first()
        )
        if job is None:
            return False
        notice = job.notification
        job.attempts += 1
        try:
            version = notice.savedmatchorigin.listing_version
            if not _eligible(notice.user_id, notice.subject_ref, version):
                job.state = State.SUPPRESSED
                job.save(update_fields=["state", "attempts"])
                return True
            _post_chat(
                {
                    "dedup_key": notice.dedup_key,
                    "user_id": str(notice.user_id),
                    "kind": "saved_match",
                    "card": {
                        "listing_id": str(notice.subject_ref),
                        "listing_version": version,
                        "notification_id": str(notice.pk),
                        "saved_search_ids": notice.savedmatchorigin.source_searches,
                    },
                }
            )
        except (ApiProblem, ContextUnavailable) as error:
            code = error.body["code"] if isinstance(error, ApiProblem) else "SEARCH_UNAVAILABLE"
            delay = CHAT_RETRY[min(job.attempts, len(CHAT_RETRY)) - 1]
            job.available_at = now + timedelta(seconds=delay)
            job.last_error = code[:80]
            if job.attempts >= 12:
                job.state = State.FAILED
            job.save(update_fields=["attempts", "available_at", "last_error", "state"])
            return False
        job.state = State.DELIVERED
        job.last_error = ""
        job.save(update_fields=["state", "attempts", "last_error"])
    return True
