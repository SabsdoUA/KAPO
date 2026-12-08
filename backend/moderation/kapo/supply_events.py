"""Idempotent intake of submitted listing revisions from Marketplace."""

import re
from uuid import UUID

from kapo_support.events import EventConsumer, InvalidEvent

from .decisions import open_listing_case


def _validate(event):
    if event["type"] != "listing.submitted":
        return
    try:
        data = event["data"]
        revision = UUID(data["revision_id"])
        UUID(data["listing_id"])
        UUID(data["seller_id"])
        if (
            event.get("producer") != "Marketplace"
            or type(event.get("schema_version")) is not int
            or event["schema_version"] != 1
            or UUID(event["aggregate_id"]) != revision
            or not re.fullmatch(r"[a-f0-9]{64}", data["content_hash"])
        ):
            raise ValueError
    except (TypeError, AttributeError, KeyError, ValueError):
        raise InvalidEvent("Invalid listing submission") from None


def listing_submissions(publish, *, rule_version: int):
    if type(rule_version) is not int or not 1 <= rule_version <= 2**31 - 1:
        raise ValueError("A positive Moderation rule version is required.")

    def apply(event, _using):
        if event["type"] == "listing.submitted":
            data = event["data"]
            open_listing_case(
                UUID(data["listing_id"]),
                UUID(data["revision_id"]),
                data["content_hash"],
                rule_version,
                seller_id=UUID(data["seller_id"]),
            )

    return EventConsumer("moderation.listing-submissions", _validate, apply, publish)
