"""Authenticated versioned commands for the AI/Search-owned monitor collection."""

import base64
from uuid import UUID

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.models import Exists, OuterRef, Q
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from kapo_support.http import ApiProblem, CursorCodec, page_limit
from kapo_support.images import sanitize_image
from kapo_support.private_api import caller, idempotency_key, json_body

from .marketplace import catalog_categories, category_rules
from .models import MatchCandidate, MonitorState, SavedSearch
from .monitoring import (
    create_monitor,
    delivery_options,
    owned_monitor,
    update_monitor,
    validated_snapshot,
)
from .visual_search import analyze_photos, visual_query


def _render(monitor):
    return {
        "id": str(monitor.pk),
        "version": monitor.version,
        "criteria": monitor.criteria_snapshot,
        "state": monitor.state,
        **({"channels": monitor.channels} if monitor.channels else {}),
        **(
            {
                "reference_image": monitor.reference["thumbnail"],
                "image_term": monitor.reference["term"],
            }
            if monitor.reference
            else {}
        ),
        **({"has_matches": monitor.has_matches} if hasattr(monitor, "has_matches") else {}),
    }


def _validate(criteria):
    return validated_snapshot(criteria, category_rules)


def _options(data):
    options = {}
    if "channels" in data:
        modes = data["channels"]
        if (
            not isinstance(modes, list)
            or not 1 <= len(modes) <= 2
            or any(mode not in ("kapo", "email") for mode in modes)
            or len(set(modes)) != len(modes)
        ):
            raise ApiProblem(422, "INVALID_CHANNELS", "Choose at least one delivery channel.")
        options["channels"] = modes
    if "reference_image" not in data:
        return options
    encoded = data["reference_image"]
    if encoded is None:
        return {**options, "reference": None}
    try:
        if not isinstance(encoded, str) or not 1 <= len(encoded) <= 56000:
            raise ValueError
        photo = SimpleUploadedFile(
            "reference.jpg", base64.b64decode(encoded, validate=True), "image/jpeg"
        )
        thumb = sanitize_image(photo, max_bytes=42000, edge=128, formats=("JPEG",))
        photo.seek(0)
    except ValueError:
        raise ApiProblem(422, "INVALID_SEARCH_IMAGE", "Choose a valid photo.") from None
    if not settings.AI_SEARCH_VISION_MODEL:
        raise ApiProblem(503, "VISUAL_SEARCH_UNAVAILABLE", "Image analysis is unavailable.")
    facts = analyze_photos([photo], catalog_categories(), monitor=True)
    term = visual_query(facts["brand"], facts["model"]) or facts["product"]
    if len(term.strip()) < 2 or term.lower() in {
        "material",
        "materials",
        "that",
        "both",
        "one",
        "pair",
        "unknown",
    }:
        raise ApiProblem(422, "VISUAL_PRODUCT_UNCLEAR", "Try a clearer photo of one product.")
    options["reference"] = {"thumbnail": base64.b64encode(thumb).decode("ascii"), "term": term}
    return options


def _collection(request, actor):
    if request.method == "POST":
        body = json_body(
            request,
            required={"criteria", "explicit_confirmation"},
            optional={"channels", "reference_image"},
        )
        if body["explicit_confirmation"] is not True:
            raise ApiProblem(
                422, "CONFIRMATION_REQUIRED", "Confirm that this search should be saved."
            )
        if "reference_image" in body and body["reference_image"] is None:
            raise ApiProblem(422, "INVALID_SEARCH_IMAGE", "Choose a valid photo.")
        row, created = create_monitor(
            actor,
            _validate(body["criteria"]),
            confirmed=True,
            key=idempotency_key(request),
            options=_options(body),
        )
        return JsonResponse(_render(row), status=201 if created else 200)
    if request.method != "GET":
        raise ApiProblem(405, "METHOD_NOT_ALLOWED", "Use a GET or POST request.")
    limit = page_limit(request.GET.get("limit"))
    codec = CursorCodec(settings.SECRET_KEY, f"saved-searches:{actor}")
    cursor = codec.decode(request.GET.get("cursor"))
    rows = (
        SavedSearch.objects.filter(user_id=actor)
        .exclude(state=MonitorState.DELETED)
        .annotate(has_matches=Exists(MatchCandidate.objects.filter(saved_search_id=OuterRef("pk"))))
        .order_by("-created_at", "-pk")
    )
    if cursor:
        anchor = SavedSearch.objects.filter(user_id=actor, pk=UUID(cursor)).first()
        if anchor:
            rows = rows.filter(
                Q(created_at__lt=anchor.created_at)
                | Q(created_at=anchor.created_at, pk__lt=anchor.pk)
            )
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
    data = json_body(
        request, required=set(), optional={"criteria", "state", "channels", "reference_image"}
    )
    if not data or (
        "state" in data and data["state"] not in (MonitorState.ACTIVE, MonitorState.PAUSED)
    ):
        raise ApiProblem(422, "INVALID_MONITOR", "Choose valid changes to this saved search.")
    owned_monitor(actor, monitor_id)
    row = update_monitor(
        actor,
        monitor_id,
        if_match=request.headers.get("If-Match"),
        criteria=_validate(data["criteria"]) if "criteria" in data else None,
        state=data.get("state"),
        options=_options(data),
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
        result = delivery_options(ctx.actor, UUID(data["listing_id"]), data["listing_version"])
        return JsonResponse(result, headers={"Cache-Control": "no-store"})
    except (TypeError, ValueError, AttributeError):
        return ApiProblem(422, "INVALID_FIELDS", "Check the required fields.").response()
    except ApiProblem as error:
        return error.response()
