"""Private, account-owned search conversations."""

from uuid import UUID

from django.conf import settings
from django.db.models import Exists, OuterRef, Q, Subquery, Value
from django.db.models.functions import Coalesce, NullIf
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from kapo_support.http import ApiProblem, CursorCodec
from kapo_support.private_api import caller, json_body

from .conversations import TurnResult, _owned_session, _previous
from .marketplace import inventory
from .models import SearchSession, SearchTurn
from .search_api import history_turn_data, result_body, result_cards


def _page(request, query, scope, size):
    codec = CursorCodec(settings.SECRET_KEY, scope)
    try:
        offset = int(codec.decode(request.GET.get("cursor") or None) or "0")
    except ValueError:
        raise ApiProblem(400, "INVALID_CURSOR", "Choose a valid cursor.") from None
    rows = list(query[offset : offset + size + 1])
    return rows[:size], codec.encode(str(offset + size)) if len(rows) > size else None


def _list(request, owner):
    term = request.GET.get("q", "").strip()
    if len(term) > 120:
        raise ApiProblem(422, "INVALID_HISTORY_QUERY", "Search with up to 120 characters.")
    turns = SearchTurn.objects.filter(session_id=OuterRef("pk")).order_by("id")
    rows = SearchSession.objects.filter(
        owner_user_id=owner, history_updated_at__isnull=False, expires_at__gt=timezone.now()
    ).order_by("-history_updated_at", "-pk")
    if term:
        rows = rows.filter(
            Q(history_title__icontains=term)
            | Exists(
                turns.filter(
                    Q(message__icontains=term)
                    | Q(reply__clarification__icontains=term)
                    | Q(reply__answer__icontains=term)
                )
            )
        )
    rows = rows.annotate(
        title=Coalesce(NullIf("history_title", Value("")), Subquery(turns.values("message")[:1]))
    )
    items, cursor = _page(request, rows, f"history:{owner}:{term}", 30)
    return JsonResponse(
        {
            "items": [
                {"id": row.pk, "title": row.title, "updated_at": row.history_updated_at.isoformat()}
                for row in items
            ],
            "next_cursor": cursor,
        }
    )


def _restore(session):
    context = session.context
    latest_reply = session.turns.order_by("-pk").values_list("reply", flat=True).first() or {}
    saved = (
        session.turns.filter(reply__has_key="source_versions")
        .exclude(reply__has_key="clarification")
        .order_by("-pk")
        .first()
    )
    expected = saved.reply.get("source_versions", {}) if saved else {}
    result = TurnResult(
        session.criteria_version,
        _previous(session),
        tuple(UUID(pk) for pk in context.get("exact_listing_ids", [])),
        clarification=latest_reply.get("clarification", ""),
        alternatives=tuple((UUID(pk), names) for pk, names in context.get("alternatives", [])),
        query=context.get("query", ""),
        visual_search=bool(context.get("visual_facts")),
        preview_listing_ids=tuple(UUID(pk) for pk in context.get("preview_listing_ids", [])),
        preview_alternatives=tuple(
            (UUID(pk), names) for pk, names in context.get("preview_alternatives", [])
        ),
    )
    unavailable = False
    cards = {
        key: []
        for key in (
            "exact_matches",
            "alternatives",
            "catalog_previews",
            "catalog_preview_alternatives",
        )
    }
    if expected:
        try:
            versions, _ = inventory()
            previews, _ = inventory(previews=True)
            cards = result_cards(
                result,
                {
                    pk: version
                    for pk, version in versions.items()
                    if expected.get(str(pk)) == version
                },
                {
                    pk: version
                    for pk, version in previews.items()
                    if expected.get(str(pk)) == version
                },
            )
        except ApiProblem:
            unavailable = True
    return result_body(session, result, cards), unavailable


def _detail(request, session):
    rows, cursor = _page(request, session.turns.order_by("id"), f"history-turns:{session.pk}", 100)
    data = {
        "turns": [history_turn_data(row) for row in rows],
        "next_cursor": cursor,
    }
    if not request.GET.get("cursor"):
        data["result"], data["catalog_unavailable"] = _restore(session)
    return JsonResponse(data)


def _rename(request, session):
    title = json_body(request, required={"title"})["title"]
    title = " ".join(title.split()) if isinstance(title, str) else ""
    if not 1 <= len(title) <= 120:
        raise ApiProblem(
            422, "INVALID_HISTORY_TITLE", "Name the conversation in 1 to 120 characters."
        )
    session.history_title = title
    session.save(update_fields=["history_title"])
    return JsonResponse(
        {"id": session.pk, "title": title, "updated_at": session.history_updated_at.isoformat()}
    )


@csrf_exempt
def history(request, session_id=None):
    try:
        ctx = caller(
            request, key=settings.AI_SEARCH_GATEWAY_KEY, issuer="gateway", audience="ai-search"
        )
        if ctx.actor is None:
            raise ApiProblem(401, "AUTHENTICATION_REQUIRED", "Sign in to view search history.")
        if request.method not in ({"GET", "PATCH", "DELETE"} if session_id else {"GET"}):
            raise ApiProblem(405, "METHOD_NOT_ALLOWED", "This operation is unavailable.")
        if session_id is None:
            response = _list(request, ctx.actor)
        else:
            session = _owned_session(session_id, ctx.actor, None)
            if session.history_started_at is None:
                raise ApiProblem(404, "SEARCH_NOT_FOUND", "This conversation is unavailable.")
            if request.method == "DELETE":
                session.delete()
                response = HttpResponse(status=204)
            elif request.method == "PATCH":
                response = _rename(request, session)
            else:
                response = _detail(request, session)
    except ApiProblem as error:
        response = error.response()
    response["Cache-Control"] = "no-store"
    return response
