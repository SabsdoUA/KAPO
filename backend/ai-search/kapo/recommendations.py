"""Build simple listing recommendations with live Identity authorization."""

from collections.abc import Callable, Mapping
from datetime import datetime
from uuid import UUID

from django.db.models import Count, Q
from django.utils import timezone
from kapo_support.http import ApiProblem

from .models import ListingProjection, RecommendationSignal
from .models.usage import SignalSource

GLOBAL_PURPOSE = "recommendation_personalization"
CONVERSATION_PURPOSE = "conversation_recommendations"
HISTORY_PURPOSE = "recommendation_history"
Authorizer = Callable[[UUID, str], Mapping[str, object]]


def _authorized_version(authorize: Authorizer, user_id: UUID, purpose: str) -> int | None:
    try:
        decision = authorize(user_id, purpose)
    except (ApiProblem, OSError):
        return None
    if not isinstance(decision, Mapping) or decision.get("allowed") is not True:
        return None
    version = decision.get("consent_version")
    return version if type(version) is int and 0 <= version <= 2**63 - 1 else None


def record_signal(
    user_id: UUID,
    source_kind: SignalSource,
    listing_id: UUID,
    *,
    authorize: Authorizer,
    expires_at: datetime,
) -> bool:
    """Associate an eligible listing with an allowed recommendation source."""
    if source_kind not in SignalSource.values:
        raise ValueError("Unsupported recommendation source.")
    version = _authorized_version(authorize, user_id, GLOBAL_PURPOSE)
    if version is None:
        return False
    if source_kind == SignalSource.CONVERSATION and (
        version == 0 or _authorized_version(authorize, user_id, CONVERSATION_PURPOSE) != version
    ):
        return False
    now = timezone.now()
    if (
        expires_at <= now
        or not ListingProjection.objects.filter(
            pk=listing_id,
            eligible=True,
            is_preview=False,
        ).exists()
    ):
        return False
    if RecommendationSignal.objects.filter(
        user_id=user_id,
        source_kind=source_kind,
        source_ref=listing_id,
        consent_version=version,
        expires_at__gt=now,
    ).exists():
        return True
    RecommendationSignal.objects.create(
        user_id=user_id,
        source_kind=source_kind,
        source_ref=listing_id,
        consent_version=version,
        derived_at=now,
        expires_at=expires_at,
    )
    return True


def recommend(user_id: UUID, *, authorize: Authorizer, limit: int = 24) -> list[UUID]:
    if not 1 <= limit <= 100:
        raise ValueError("Recommendation limit must be between 1 and 100.")
    version = _authorized_version(authorize, user_id, GLOBAL_PURPOSE)
    if version is None:
        return []
    signals = RecommendationSignal.objects.filter(
        user_id=user_id, expires_at__gt=timezone.now(), consent_version=version
    )
    if version == 0 or _authorized_version(authorize, user_id, CONVERSATION_PURPOSE) != version:
        signals = signals.exclude(source_kind=SignalSource.CONVERSATION)
    rows = (
        signals.filter(
            source_ref__in=ListingProjection.objects.filter(
                eligible=True,
                is_preview=False,
            ).values("pk")
        )
        .values("source_ref")
        .annotate(score=Count("source_kind", distinct=True))
        .order_by("-score", "source_ref")
    )
    candidates = [row["source_ref"] for row in rows[:limit]]
    if _authorized_version(authorize, user_id, GLOBAL_PURPOSE) != version:
        return []
    return candidates


def apply_consent_event(event: dict) -> int:
    """Purge superseded signals without affecting generation under a later consent version."""
    if event["type"] != "identity.consent_changed":
        return 0
    if event["producer"] != "Identity":
        raise ValueError("Consent events must originate in Identity.")
    data = event["data"]
    purpose = data["purpose"]
    if data["enabled"] or purpose not in {CONVERSATION_PURPOSE, GLOBAL_PURPOSE, HISTORY_PURPOSE}:
        return 0
    version = data["consent_version"]
    user_id = UUID(data["user_id"])
    if version != event["aggregate_version"] or user_id != UUID(event["aggregate_id"]):
        raise ValueError("Consent event does not match its Identity aggregate.")
    signals = RecommendationSignal.objects.filter(user_id=user_id).filter(
        Q(consent_version__lt=version) | Q(consent_version__isnull=True)
    )
    if purpose == CONVERSATION_PURPOSE:
        signals = signals.filter(source_kind=SignalSource.CONVERSATION)
    removed, _ = signals.delete()
    return removed
