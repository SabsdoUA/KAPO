"""Authenticated versioned commands for the AI/Search-owned monitor collection."""

from uuid import UUID

from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from kapo_support.http import ApiProblem, CursorCodec, page_limit
from kapo_support.private_api import caller, idempotency_key, json_body

from .marketplace import category_rules
from .models import MonitorState, SavedSearch
from .monitoring import create_monitor, eligible_match, update_monitor, validated_snapshot


def _render(monitor):
    return {
        "id": str(monitor.pk),
        "version": monitor.version,
        "criteria": monitor.criteria_snapshot,
        "state": monitor.state,
    }


def _validate(criteria):
    return validated_snapshot(criteria, category_rules)


def _collection(request, actor):
    if request.method == "POST":
        body = json_body(request, required={"criteria", "explicit_confirmation"})
        if body["explicit_confirmation"] is not True:
            raise ApiProblem(
                422, "CONFIRMATION_REQUIRED", "Confirm that this search should be saved."
            )
        row, created = create_monitor(
            actor,
            _validate(body["criteria"]),
            confirmed=True,
            key=idempotency_key(request),
        )
        return JsonResponse(_render(row), status=201 if created else 200)
    if request.method != "GET":
        raise ApiProblem(405, "METHOD_NOT_ALLOWED", "Use a GET or POST request.")
    limit = page_limit(request.GET.get("limit"))
    codec = CursorCodec(settings.SECRET_KEY, f"saved-searches:{actor}")
    cursor = codec.decode(request.GET.get("cursor"))
    rows = (
        SavedSearch.objects.filter(user_id=actor).exclude(state=MonitorState.DELETED).order_by("pk")
    )
    if cursor:
        rows = rows.filter(pk__gt=UUID(cursor))
    batch = list(rows[: limit + 1])
    return JsonResponse(
        {
            "items": [_render(row) for row in batch[:limit]],
            "next_cursor": codec.encode(str(batch[limit - 1].pk)) if len(batch) > limit else None,
        }
    )


def _resource(request, actor, monitor_id):
    if request.method == "DELETE":
        update_monitor(actor, monitor_id, state=MonitorState.DELETED)
        return HttpResponse(status=204)
    if request.method != "PATCH":
        raise ApiProblem(405, "METHOD_NOT_ALLOWED", "Use a PATCH or DELETE request.")
    data = json_body(request, required=set(), optional={"criteria", "state"})
    if not data or (
        "state" in data and data["state"] not in (MonitorState.ACTIVE, MonitorState.PAUSED)
    ):
        raise ApiProblem(422, "INVALID_MONITOR", "Choose valid changes to this saved search.")
    row = update_monitor(
        actor,
        monitor_id,
        if_match=request.headers.get("If-Match"),
        criteria=_validate(data["criteria"]) if "criteria" in data else None,
        state=data.get("state"),
    )
    return JsonResponse(_render(row))


@csrf_exempt
def saved_searches(request, monitor_id=None):
    try:
        ctx = caller(
            request, key=settings.AI_SEARCH_GATEWAY_KEY, issuer="gateway", audience="ai-search"
        )
        if ctx.actor is None:
            raise ApiProblem(401, "AUTHENTICATION_REQUIRED", "Sign in to manage saved searches.")
        response = (
            _collection(request, ctx.actor)
            if monitor_id is None
            else _resource(
                request,
                ctx.actor,
                monitor_id,
            )
        )
    except ApiProblem as error:
        response = error.response()
    response["Cache-Control"] = "no-store"
    return response


@csrf_exempt
def match_eligibility(request):
    try:
        ctx = caller(
            request,
            key=settings.AI_SEARCH_NOTIFICATIONS_KEY,
            issuer="notifications",
            audience="ai-search",
        )
        if request.method != "POST" or ctx.actor is None:
            raise ApiProblem(403, "NOT_AUTHORIZED", "An acting account is required.")
        data = json_body(request, required={"listing_id", "listing_version"})
        if type(data["listing_version"]) is not int or not 0 <= data["listing_version"] < 2**63:
            raise ValueError
        result = eligible_match(ctx.actor, UUID(data["listing_id"]), data["listing_version"])
        return JsonResponse({"eligible": result}, headers={"Cache-Control": "no-store"})
    except (TypeError, ValueError, AttributeError):
        return ApiProblem(422, "INVALID_FIELDS", "Check the required fields.").response()
    except ApiProblem as error:
        return error.response()
