"""Retry exact-revision assessment from the durable Moderation queue."""

import logging
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from kapo_support.http import ApiProblem
from kapo_support.private_api import signed_json

from .decisions import evaluate_listing, fail_listing
from .models.cases import ModerationCase, Status
from .ollama import OllamaModeration

LOGGER = logging.getLogger(__name__)
# 4: deterministic prohibited-item rules and the distinct prohibited outcome.
# 5: those rules with the wider SK/EN/UK drug vocabulary used for chat moderation.
RULE_VERSION = 5
MAX_ATTEMPTS = 2


def assess_one():
    now = timezone.now()
    with transaction.atomic():
        case = (
            ModerationCase.objects.select_for_update(skip_locked=True)
            .filter(status=Status.PENDING)
            .filter(Q(next_attempt_at__isnull=True) | Q(next_attempt_at__lte=now))
            .order_by("created_at", "id")
            .first()
        )
        if case is None:
            return False
        if case.attempts >= MAX_ATTEMPTS:
            fail_listing(case.pk)
            return True
        case.attempts += 1
        case.next_attempt_at = now + timedelta(seconds=35)
        case.rule_version = RULE_VERSION
        case.save(update_fields=["attempts", "next_attempt_at", "rule_version"])

    try:
        provider = OllamaModeration(
            settings.MODERATION_OLLAMA_URL, settings.MODERATION_OLLAMA_MODEL
        )
        data = signed_json(
            "marketplace",
            f"/internal/v1/listing-revisions/{case.revision_id}/review",
            issuer="moderation",
            audience="marketplace",
            key=settings.MARKETPLACE_MODERATION_KEY,
            timeout=4,
            unavailable_code="MARKETPLACE_UNAVAILABLE",
        )
        snapshot = data["snapshot"]

        def moderate(content, version):
            fields = content["fields"]
            return provider.moderate(
                {
                    "title": fields["title"],
                    "description": fields["description"],
                    "category": data["category"],
                    "attributes": fields.get("attributes", {}),
                },
                version,
            )

        decision = evaluate_listing(
            case.pk, revision_id=case.revision_id, content=snapshot, moderate=moderate
        )
        if decision is not None:
            return True
    except (ApiProblem, KeyError, TypeError, ValueError, OSError):
        LOGGER.warning("Exact revision moderation assessment unavailable")
    if case.attempts >= MAX_ATTEMPTS:
        fail_listing(case.pk)
    return True
