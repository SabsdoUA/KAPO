"""Private saved-search notification inbox and versioned email preference."""

import re
from datetime import time
from uuid import UUID

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from kapo_support.http import ApiProblem, CursorCodec, page_limit, require_version
from kapo_support.private_api import caller, json_body

from .mailpit import COPY
from .matches import reschedule
from .models import (
    Kind,
    Locale,
    MatchFrequency,
    Notification,
    NotificationPreferences,
    State,
)

SWITCHES = {"saved_search_email_enabled", "in_app_enabled"}
SCHEDULE = {"match_frequency", "match_interval_minutes", "match_time"}
INTERVAL_MINUTES = (5, 24 * 60)


def _preference_changes(request):
    data = json_body(request, required=set(), optional=SWITCHES | SCHEDULE)
    minutes = data.get("match_interval_minutes", INTERVAL_MINUTES[0])
    clock = data.get("match_time", "08:00")
    if (
        not data
        or any(type(data[name]) is not bool for name in SWITCHES & data.keys())
        or data.get("match_frequency", MatchFrequency.INSTANT) not in MatchFrequency.values
        or type(minutes) is not int
        or not INTERVAL_MINUTES[0] <= minutes <= INTERVAL_MINUTES[1]
        or not isinstance(clock, str)
        or not re.fullmatch(r"([01][0-9]|2[0-3]):[0-5][0-9]", clock)
    ):
        raise ApiProblem(422, "INVALID_FIELDS", "Choose valid notification preferences.")
    if "match_time" in data:
        data["match_time"] = time.fromisoformat(clock)
    return data


def _notice(row, locale):
    return {
        "id": str(row.pk),
        "kind": row.kind,
        "subject_ref": str(row.subject_ref),
        "message": COPY[locale][Kind.SAVED_MATCH][1],
        "read_at": row.read_at,
    }


@transaction.atomic
def _preferences(request, actor):
    row, _ = NotificationPreferences.objects.get_or_create(user_id=actor)
    if request.method == "PATCH":
        row = NotificationPreferences.objects.select_for_update().get(pk=actor)
        data = _preference_changes(request)
        require_version(request.headers.get("If-Match"), row.version)
        for name, value in data.items():
            setattr(row, name, value)
        row.version += 1
        row.save(update_fields=[*data, "version"])
        if SCHEDULE & data.keys():
            reschedule(row)
    elif request.method != "GET":
        raise ApiProblem(405, "METHOD_NOT_ALLOWED", "Use GET or PATCH.")
    return JsonResponse(
        {
            "saved_search_email_enabled": row.saved_search_email_enabled,
            "match_frequency": row.match_frequency,
            "match_interval_minutes": row.match_interval_minutes,
            "match_time": row.match_time.strftime("%H:%M"),
            "in_app_enabled": row.in_app_enabled,
            "version": row.version,
        }
    )


def _inbox(request, actor, notice_id):
    locale = Locale.EN if request.headers.get("Accept-Language", "").startswith("en") else Locale.SK
    rows = Notification.objects.filter(
        user_id=actor, kind=Kind.SAVED_MATCH, chatdelivery__isnull=False
    ).exclude(
        # Matches held for the interval or daily delivery are not due yet.
        chatdelivery__state=State.QUEUED,
        chatdelivery__attempts=0,
        chatdelivery__available_at__gt=timezone.now(),
    )
    if notice_id is not None:
        if request.method != "PUT":
            raise ApiProblem(405, "METHOD_NOT_ALLOWED", "Use a PUT request.")
        rows = rows.filter(pk=notice_id)
        rows.filter(read_at=None).update(read_at=timezone.now())
        notice = rows.first()
        if notice is None:
            raise ApiProblem(404, "NOTIFICATION_NOT_FOUND", "This notification is unavailable.")
        return JsonResponse(_notice(notice, locale))
    if request.method != "GET":
        raise ApiProblem(405, "METHOD_NOT_ALLOWED", "Use a GET request.")
    limit = page_limit(request.GET.get("limit"))
    cursor = CursorCodec(settings.SECRET_KEY, f"notifications:{actor}")
    position = cursor.decode(request.GET.get("cursor"))
    if position:
        anchor = rows.filter(pk=UUID(position)).first()
        if anchor:
            rows = rows.filter(
                Q(created_at__lt=anchor.created_at)
                | Q(created_at=anchor.created_at, pk__lt=anchor.pk)
            )
    batch = list(rows.order_by("-created_at", "-pk")[: limit + 1])
    return JsonResponse(
        {
            "items": [_notice(row, locale) for row in batch[:limit]],
            "next_cursor": cursor.encode(str(batch[limit - 1].pk)) if len(batch) > limit else None,
        }
    )


@csrf_exempt
def notification_api(request, preferences=False, notice_id=None):
    try:
        ctx = caller(
            request,
            key=settings.NOTIFICATIONS_GATEWAY_KEY,
            issuer="gateway",
            audience="notifications",
        )
        if ctx.actor is None:
            raise ApiProblem(401, "AUTHENTICATION_REQUIRED", "Sign in to view notifications.")
        response = (
            _preferences(request, ctx.actor)
            if preferences
            else _inbox(
                request,
                ctx.actor,
                notice_id,
            )
        )
    except ApiProblem as error:
        response = error.response()
    response["Cache-Control"] = "no-store"
    return response
