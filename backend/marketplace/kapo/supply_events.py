"""Idempotent application of Moderation's exact-revision decisions."""

from uuid import UUID

from kapo_support.events import EventConsumer, InvalidEvent

from .models import ModerationState
from .publication import apply_moderation

OUTCOMES = {
    ModerationState.APPROVED,
    ModerationState.REJECTED,
    ModerationState.PROHIBITED,
    ModerationState.REVIEW_REQUIRED,
    ModerationState.UNAVAILABLE,
}


def _validate(event):
    if event["type"] != "moderation.decided":
        return
    try:
        data = event["data"]
        UUID(data["revision_id"])
        if (
            event.get("producer") != "Moderation"
            or type(event.get("schema_version")) is not int
            or event["schema_version"] != 1
            or UUID(data["decision_id"]) != UUID(event["event_id"])
            or UUID(data["case_id"]) != UUID(event["aggregate_id"])
            or not 1 <= event["aggregate_version"] <= 2**63 - 1
            or data["outcome"] not in OUTCOMES
        ):
            raise ValueError
    except (TypeError, AttributeError, KeyError, ValueError):
        raise InvalidEvent("Invalid moderation decision") from None


def moderation_decisions(publish):
    def apply(event, _using):
        if event["type"] == "moderation.decided":
            data = event["data"]
            apply_moderation(
                UUID(data["decision_id"]),
                UUID(data["revision_id"]),
                outcome=data["outcome"],
                version=event["aggregate_version"],
            )

    return EventConsumer("marketplace.moderation-decisions", _validate, apply, publish)
