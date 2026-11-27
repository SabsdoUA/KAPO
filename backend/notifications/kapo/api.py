"""Private saved-search notification inbox and versioned email preference."""

from uuid import UUID

from django.conf import settings
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from kapo_support.http import ApiProblem, CursorCodec, page_limit, require_version
from kapo_support.private_api import caller, json_body

from .mailpit import COPY
from .models import Kind, Locale, Notification, NotificationPreferences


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
        data = json_body(request, required={"saved_search_email_enabled"})
        if type(data["saved_search_email_enabled"]) is not bool:
            raise ApiProblem(422, "INVALID_FIELDS", "Choose an email preference.")
        require_version(request.headers.get("If-Match"), row.version)
        row.saved_search_email_enabled = data["saved_search_email_enabled"]
        row.version += 1
        row.save(update_fields=["saved_search_email_enabled", "version"])
    elif request.method != "GET":
        raise ApiProblem(405, "METHOD_NOT_ALLOWED", "Use GET or PATCH.")
    return JsonResponse(
        {
            "saved_search_email_enabled": row.saved_search_email_enabled,
            "version": row.version,
        }
    )


def _inbox(request, actor, notice_id):
    locale = Locale.EN if request.headers.get("Accept-Language", "").startswith("en") else Locale.SK
    rows = Notification.objects.filter(user_id=actor, kind=Kind.SAVED_MATCH)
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
        rows = rows.filter(pk__lt=UUID(position))
    batch = list(rows.order_by("-pk")[: limit + 1])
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
