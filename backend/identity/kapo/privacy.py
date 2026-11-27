"""Authoritative preferences and scoped Identity authorization."""

import re
from datetime import datetime
from uuid import UUID, uuid4

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from kapo_support.events import enqueue
from kapo_support.http import ApiProblem, require_version
from kapo_support.observability import correlation_id
from kapo_support.records import AuditRecord

from .models import (
    ConsentRecord,
    Language,
    PrivacyPreferences,
    Restriction,
    StaffGrant,
    Status,
    Theme,
    User,
)

CONVERSATION_PURPOSE = "conversation_recommendations"
GLOBAL_PURPOSE = "recommendation_personalization"
HISTORY_PURPOSE = "recommendation_history"
POLICY = "identity-consent-v1"


def _event(kind: str, aggregate: str, actor: UUID, version: int, data: dict) -> UUID:
    event_id = uuid4()
    enqueue(
        {
            "event_id": str(event_id),
            "type": kind,
            "schema_version": 1,
            "producer": "Identity",
            "aggregate_type": aggregate,
            "aggregate_id": str(actor),
            "aggregate_version": version,
            "occurred_at": timezone.now().isoformat(),
            "correlation_id": str(correlation_id()),
            "causation_id": None,
            "data": data,
        }
    )
    return event_id


def _consent_event(prefs, purpose: str, enabled: bool) -> UUID:
    prefs.consent_version += 1
    return _event(
        "identity.consent_changed",
        "privacy-preferences",
        prefs.user_id,
        prefs.consent_version,
        {
            "user_id": str(prefs.user_id),
            "purpose": purpose,
            "enabled": enabled,
            "consent_version": prefs.consent_version,
        },
    )


def update_preferences(
    actor: UUID, if_match: str | None, changes: dict, *, policy_version: str = POLICY
) -> int:
    allowed = {"locale", "theme", "personalization_enabled", "conversation_opt_in"}
    if not changes or changes.keys() - allowed:
        raise ApiProblem(422, "INVALID_PREFERENCES", "Choose supported preferences.")
    for field in ("personalization_enabled", "conversation_opt_in"):
        if field in changes and type(changes[field]) is not bool:
            raise ApiProblem(422, "INVALID_PREFERENCES", "Choose an explicit privacy preference.")
    if ("locale" in changes and changes["locale"] not in Language.values) or (
        "theme" in changes and changes["theme"] not in Theme.values
    ):
        raise ApiProblem(422, "INVALID_PREFERENCES", "Choose a supported language and theme.")
    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=actor)
        prefs, _ = PrivacyPreferences.objects.get_or_create(user=user)
        require_version(if_match, prefs.version)
        for field, purpose in (
            ("personalization_enabled", GLOBAL_PURPOSE),
            ("conversation_opt_in", CONVERSATION_PURPOSE),
        ):
            if field in changes and changes[field] != getattr(prefs, field):
                enabled = changes[field]
                setattr(prefs, field, enabled)
                ConsentRecord.objects.create(
                    user=user, purpose=purpose, granted=enabled, policy_version=policy_version
                )
                _consent_event(prefs, purpose, enabled)
        if "locale" in changes:
            user.language = changes["locale"]
            user.save(update_fields=["language"])
        if "theme" in changes:
            prefs.theme = changes["theme"]
        prefs.version += 1
        prefs.save()
        return prefs.version


def clear_recommendation_history(actor: UUID) -> UUID:
    """Invalidate previously derived signals immediately and enqueue the purge request."""
    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=actor)
        prefs, _ = PrivacyPreferences.objects.get_or_create(user=user)
        operation = _consent_event(prefs, HISTORY_PURPOSE, False)
        prefs.version += 1
        prefs.save()
        return operation


def _scope_covers(scope: str, action: str) -> bool:
    return (
        scope == "*" or scope == action or (scope.endswith(".*") and action.startswith(scope[:-1]))
    )


def authorize(actor: UUID, action: str) -> dict:
    """Service-side authorization. Each domain owner still checks resource ownership."""
    user = User.objects.filter(pk=actor).first()
    if user is None or user.status == Status.CLOSED:
        return {"allowed": False, "restrictions": [], "consent_version": 0}
    now = timezone.now()
    scopes = list(
        Restriction.objects.filter(user=user, effective_from__lte=now)
        .filter(Q(effective_until__isnull=True) | Q(effective_until__gt=now))
        .values_list("action_scope", flat=True)
    )
    prefs = PrivacyPreferences.objects.filter(user=user).first()
    allowed = bool(scopes or user.status == Status.ACTIVE) and not any(
        _scope_covers(scope, action) for scope in scopes
    )
    if action.startswith("ops."):
        allowed = allowed and any(
            _scope_covers(scope, action)
            for scope in StaffGrant.objects.filter(user=user).values_list("action_scope", flat=True)
        )
    if action in {GLOBAL_PURPOSE, CONVERSATION_PURPOSE}:
        allowed = allowed and bool(prefs and prefs.personalization_enabled)
        if action == CONVERSATION_PURPOSE:
            allowed = allowed and bool(prefs and prefs.conversation_opt_in)
    return {
        "allowed": allowed,
        "restrictions": sorted(set(scopes)),
        "consent_version": prefs.consent_version if prefs else 0,
    }


def restrict(
    staff: UUID, actor: UUID, scope: str, reason: str, effective_until: datetime | None = None
) -> UUID:
    if (
        not re.fullmatch(r"\*|[a-z][a-z0-9_.-]{0,97}(?:\.\*)?", scope)
        or not 1 <= len(reason) <= 500
    ):
        raise ApiProblem(
            422, "INVALID_RESTRICTION", "Provide a valid restriction scope and reason."
        )
    now = timezone.now()
    if effective_until is not None and (
        timezone.is_naive(effective_until) or effective_until <= now
    ):
        raise ApiProblem(422, "INVALID_RESTRICTION", "Choose a future end time.")
    with transaction.atomic():
        # Acquire both users in a stable order before checking the staff grant.
        users = {
            user.pk: user
            for user in User.objects.select_for_update()
            .filter(pk__in={staff, actor})
            .order_by("pk")
        }
        if not authorize(staff, "ops.users.restrict")["allowed"]:
            raise ApiProblem(403, "NOT_AUTHORIZED", "This action requires a staff grant.")
        user = users.get(actor)
        if user is None:
            raise ApiProblem(404, "NOT_FOUND", "Account not found.")
        restriction = Restriction.objects.create(
            staff_actor_id=staff,
            user=user,
            action_scope=scope,
            reason=reason,
            effective_from=now,
            effective_until=effective_until,
        )
        user.restriction_version += 1
        user.save(update_fields=["restriction_version"])
        _event(
            "identity.restriction_changed",
            "user-restrictions",
            actor,
            user.restriction_version,
            {
                "user_id": str(actor),
                "scope": scope,
                "status": "active",
                "version": user.restriction_version,
            },
        )
        AuditRecord.record(
            actor=staff,
            action="identity.restrict",
            target=actor,
            outcome="allowed",
            correlation_id=correlation_id(),
        )
        return restriction.pk
