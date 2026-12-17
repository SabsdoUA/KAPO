"""Contract-bound conversational catalog endpoints."""

import logging
from datetime import timedelta
from functools import partial
from hashlib import sha256
from time import monotonic
from uuid import UUID

from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from kapo_support.http import ApiProblem, require_version
from kapo_support.private_api import caller, json_body

from .conversations import _owned_session, compare_listings, refine, review, save_answer
from .identity import authorize
from .judging import judged_listings
from .limits import (
    GUEST_COOKIE_AGE,
    QuotaPolicy,
    charge_session_request,
    guest_identity,
    issue_guest_cookie,
    reconcile_abandoned,
    reserve,
    settle,
)
from .marketplace import catalog_categories, current_summaries, projection_versions
from .model_activity import search_running
from .models import SearchSession
from .models.usage import AccountUsage, GuestUsage, SignalSource
from .providers.offline import OfflineSearch
from .providers.ollama import PROMPT_VERSION, Ollama
from .recommendations import recommend, record_signal
from .seller_question import seller_question
from .site_assistant import answer_question, direct_answer, wants_answer
from .visual_search import analyze_photos, photo_fields

COOKIE = "__Host-kapo_search_guest"
LOGGER = logging.getLogger(__name__)
# After an embedding failure, search skips the provider briefly so an unavailable
# Ollama costs one timeout, not one per turn. Indexing retries on its own schedule.
EMBED_COOLDOWN_SECONDS = 10
_EMBED_COOLDOWN = {"until": 0.0}


def _policy():
    return QuotaPolicy(
        daily_budget_micros=0,
        guest_turns=settings.AI_SEARCH_GUEST_TURNS,
        account_turns=settings.AI_SEARCH_ACCOUNT_TURNS,
        network_attempts=settings.AI_SEARCH_NETWORK_ATTEMPTS,
    )


def _usage(actor, guest_hash):
    now = timezone.now()
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    policy = _policy()
    if actor is None:
        row = GuestUsage.objects.filter(guest_hash=guest_hash, window_start=day).first()
        limit = policy.guest_turns
    else:
        row = AccountUsage.objects.filter(user_id=actor, window_start=day).first()
        limit = policy.account_turns
    if row:
        limit -= row.successful_turns + row.pending_slots
    return {"remaining": max(0, limit), "reset_at": (day + timedelta(days=1)).isoformat()}


def _criteria(criteria):
    return {
        "condition": criteria.condition_set,
        "fulfillment": [
            mode if getattr(criteria, mode) else "no_" + mode
            for mode in ("shipping", "pickup")
            if getattr(criteria, mode) is not None
        ],
        "attributes": criteria.validated_attributes,
        "sort": criteria.sort,
        **{
            name: value
            for name, value in {
                "category_id": str(criteria.category) if criteria.category else None,
                "min_cents": criteria.price_min_cents,
                "max_cents": criteria.price_max_cents,
                "brand": criteria.brand,
                "color": criteria.color,
                "geography": criteria.geography,
                "published_within_days": criteria.published_within_days,
            }.items()
            if value not in (None, "")
        },
    }


def _guest(request, actor, *, create=False):
    if actor is not None:
        return None, None
    cookie = request.COOKIES.get(COOKIE, "")
    try:
        return guest_identity(cookie, settings.SECRET_KEY), None
    except ApiProblem:
        if not create:
            raise
    issued = issue_guest_cookie(settings.SECRET_KEY)
    return guest_identity(issued, settings.SECRET_KEY), issued


def _models():
    fallback = OfflineSearch()
    embedding_model = settings.AI_SEARCH_EMBEDDING_MODEL
    search_model = settings.AI_SEARCH_OLLAMA_MODEL
    try:
        embedder = (
            # A stopped runner fails at once; the limit covers reloading the embedding
            # model after it was unloaded while idle (several seconds on CPU).
            Ollama(settings.AI_SEARCH_OLLAMA_URL, embedding_model, timeout=15)
            if embedding_model
            else None
        )
        # The rules parse filters, budgets and model names. A described need is read by
        # the local model later in the turn (understanding.py), with time to read it whole,
        # instead of by a short parsing call that a CPU host cannot answer in time.
        interpreter = fallback
        judge = (
            Ollama(
                settings.AI_SEARCH_OLLAMA_URL,
                search_model,
                timeout=settings.AI_SEARCH_JUDGE_TIMEOUT,
                per_turn=True,
            )
            if search_model
            else None
        )
    except ValueError:
        LOGGER.error("Local model configuration is invalid.")
        return fallback, None, None
    return interpreter, embedder, judge


def _session(request, ctx):
    data = json_body(request, required={"locale"})
    if data["locale"] not in ("sk", "en"):
        raise ApiProblem(422, "INVALID_LOCALE", "Choose Slovak or English.")
    guest_hash, issued = _guest(request, ctx.actor, create=True)
    session = SearchSession.objects.create(
        owner_user_id=ctx.actor,
        guest_session_hash=guest_hash,
        locale=data["locale"],
        expires_at=timezone.now() + timedelta(days=1),
    )
    response = JsonResponse(
        {"session_id": str(session.pk), "version": 0, "usage": _usage(ctx.actor, guest_hash)},
        status=201,
    )
    if issued:
        response.set_cookie(
            COOKIE,
            issued,
            secure=True,
            httponly=True,
            samesite="Lax",
            max_age=GUEST_COOKIE_AGE,
        )
    return response


def _turn(request, ctx, session_id):
    photos = []
    if request.content_type == "multipart/form-data":
        data, photos = photo_fields(request)
    else:
        data = json_body(
            request, required={"message"}, optional={"active_listing_id", "defer_review"}
        )
    message = data["message"]
    defer_review = data.get("defer_review", False)
    if not isinstance(defer_review, bool):
        raise ApiProblem(422, "INVALID_SEARCH_MESSAGE", "Choose whether to defer the review.")
    if not isinstance(message, str) or len(message) > 500 or (not message.strip() and not photos):
        raise ApiProblem(422, "INVALID_SEARCH_MESSAGE", "Enter a search of up to 500 characters.")
    guest_hash, _ = _guest(request, ctx.actor)
    session = _owned_session(session_id, ctx.actor, guest_hash)
    require_version(request.headers.get("If-Match"), session.criteria_version)
    answer = direct_answer(message) if not photos else ""
    photo_context = bool(photos or session.context.get("visual_facts"))
    assistant_question = bool(
        answer
        or (
            settings.AI_SEARCH_ASSISTANT_MODEL
            and wants_answer(message, photo_context=photo_context)
        )
    )
    try:
        active = UUID(data["active_listing_id"]) if "active_listing_id" in data else None
    except (TypeError, ValueError, AttributeError):
        raise ApiProblem(422, "INVALID_LISTING_ID", "Choose a valid listing.") from None
    reconcile_abandoned()
    reservation = reserve(
        policy=_policy(),
        network_ip="",
        client_scope=ctx.client_scope,
        key=settings.SECRET_KEY,
        cost_ceiling_micros=0,
        guest_hash=guest_hash,
        user_id=ctx.actor,
        deadline_seconds=185 if photos else 125,
    )
    succeeded = False
    # Background model work yields while this turn runs.
    with search_running():
        try:
            if assistant_question:
                answer = answer or answer_question(message, photos, session.locale)
                cards = {
                    key: []
                    for key in (
                        "exact_matches",
                        "alternatives",
                        "catalog_previews",
                        "catalog_preview_alternatives",
                    )
                }
                result = save_answer(
                    session_id,
                    user_id=ctx.actor,
                    guest_hash=guest_hash,
                    if_match=request.headers.get("If-Match"),
                    message=message,
                    answer=answer,
                    validate_results=lambda result: turn_reply(result, cards),
                )
                succeeded = True
            else:
                result, cards, active_is_public = _search_turn(
                    request, ctx, session, guest_hash, message, photos, active, defer_review
                )
                succeeded = not result.clarification
        finally:
            settle(reservation, succeeded=succeeded, actual_cost_micros=0)

    if not assistant_question and succeeded and ctx.actor and active and active_is_public:
        record_signal(
            ctx.actor,
            SignalSource.CONVERSATION,
            active,
            authorize=authorize,
            expires_at=timezone.now() + timedelta(days=7),
        )

    LOGGER.info(
        "search_turn prompt=%s clarification=%s matches=%d",
        PROMPT_VERSION,
        bool(result.clarification),
        len(cards["exact_matches"]),
    )
    body = result_body(session, result, cards)
    if result.history_turn is not None:
        body["history_turn"] = history_turn_data(result.history_turn)

    return JsonResponse(body)


def _retrieval_tools(ollama, model_version):
    """Query embedding, match confirmation and reply validation shared by turns and reviews."""

    def embed(query):
        if ollama is None or not model_version or connection.vendor != "postgresql":
            return None
        digest = sha256(f"{model_version}|{query}".encode()).hexdigest()
        key = "search-query-vector:" + digest
        if (vector := cache.get(key)) is not None:
            return vector
        if monotonic() < _EMBED_COOLDOWN["until"]:
            return None
        vector = ollama.embed(query, model_version)
        if vector is None:
            _EMBED_COOLDOWN["until"] = monotonic() + EMBED_COOLDOWN_SECONDS
            LOGGER.warning("search_embedding_unavailable; using lexical retrieval only")
        else:
            cache.set(key, vector, timeout=3600)
        return vector

    cards = {}
    confirmed = {False: {}, True: {}}

    def confirm_matches(rows, *, previews, limit):
        accepted = []
        for offset in range(0, len(rows), limit):
            batch = rows[offset : offset + limit]
            expected = {row.pk: row.source_version for row in batch}
            current = current_summaries(expected, previews=previews, expected=expected)
            confirmed[previews].update(current)
            accepted.extend(row for row in batch if row.pk in current)
            if len(accepted) >= limit:
                break
        return accepted[:limit]

    def validate(result):
        cards.update(result_cards(result, confirmed=confirmed))
        return {
            **turn_reply(result, cards),
            "source_versions": {
                **{item["id"]: item["version"] for item in cards["exact_matches"]},
                **{item["id"]: item["version"] for item in cards["catalog_previews"]},
                **{
                    item["id"]: item["version"]
                    for item in (
                        cards.get("similar_matches", []) + cards.get("catalog_preview_similar", [])
                    )
                },
                **{
                    item["listing"]["id"]: item["listing"]["version"]
                    for item in (cards["alternatives"] + cards["catalog_preview_alternatives"])
                },
            },
        }

    return embed, confirm_matches, validate, cards


def _search_turn(request, ctx, session, guest_hash, message, photos, active, defer_review=False):
    categories = catalog_categories()
    current_active = active or session.active_listing_id
    public = current_summaries([current_active]) if current_active else {}
    visible_active = public or (
        current_summaries([current_active], previews=True) if current_active else {}
    )
    visual_facts = analyze_photos(photos, categories) if photos else None
    model, ollama, judge_model = _models()
    model_version = settings.AI_SEARCH_EMBEDDING_MODEL
    embed, confirm_matches, validate, cards = _retrieval_tools(ollama, model_version)
    result = refine(
        session.pk,
        user_id=ctx.actor,
        guest_hash=guest_hash,
        if_match=request.headers.get("If-Match"),
        message=message,
        model=model,
        category_rules=lambda pk: categories.get(str(pk), {}).get("attributes"),
        active_listing_id=active,
        categories=categories,
        preview_ids=None if settings.KAPO_TEST_FIXTURES else (),
        active_scope=visible_active,
        embed=embed if ollama is not None and connection.vendor == "postgresql" else None,
        model_version=model_version,
        validate_results=validate,
        confirm_matches=confirm_matches,
        personalize=(lambda: recommend(ctx.actor, authorize=authorize)) if ctx.actor else None,
        visual_facts=visual_facts,
        judge=(
            partial(judged_listings, judge_model)
            if judge_model is not None and connection.vendor == "postgresql"
            else None
        ),
        defer_judgment=defer_review and not photos,
        reader=judge_model if connection.vendor == "postgresql" else None,
    )
    return result, cards, active in public


def _review(request, ctx, session_id):
    guest_hash, _ = _guest(request, ctx.actor)
    _owned_session(session_id, ctx.actor, guest_hash)
    _, ollama, judge_model = _models()
    if judge_model is None or connection.vendor != "postgresql":
        raise ApiProblem(409, "REVIEW_NOT_PENDING", "These results are already final.")
    model_version = settings.AI_SEARCH_EMBEDDING_MODEL
    embed, confirm_matches, validate, cards = _retrieval_tools(ollama, model_version)
    with search_running():
        result = review(
            session_id,
            user_id=ctx.actor,
            guest_hash=guest_hash,
            if_match=request.headers.get("If-Match"),
            judge=partial(judged_listings, judge_model),
            embed=embed if ollama is not None else None,
            model_version=model_version,
            preview_ids=None if settings.KAPO_TEST_FIXTURES else (),
            validate_results=validate,
            confirm_matches=confirm_matches,
            reader=judge_model,
            categories=catalog_categories(),
        )
    session = SearchSession.objects.get(pk=session_id)
    body = result_body(session, result, cards)
    if result.history_turn is not None:
        body["history_turn"] = history_turn_data(result.history_turn)
    return JsonResponse(body)


def result_cards(result, expected=None, *, confirmed=None):
    ids = (
        result.exact_listing_ids
        + tuple(pk for pk, _ in result.alternatives)
        + result.similar_listing_ids
    )
    preview_ids = result.preview_listing_ids + tuple(pk for pk, _ in result.preview_alternatives)
    if expected is None and result.exact_versions is not None:
        expected = (
            projection_versions([pk for pk, _ in result.alternatives])
            | projection_versions([pk for pk, _ in result.preview_alternatives], previews=True)
            | result.exact_versions
        )
    if confirmed is None:
        confirmed = {False: {}, True: {}}
    visible = confirmed[False] | current_summaries(
        [pk for pk in ids if pk not in confirmed[False]], expected=expected
    )
    examples = confirmed[True] | current_summaries(
        [pk for pk in preview_ids if pk not in confirmed[True]], previews=True, expected=expected
    )
    cards = {
        "exact_matches": [visible[pk] for pk in result.exact_listing_ids if pk in visible],
        "alternatives": []
        if result.visual_search
        else [
            {"listing": visible[pk], "unmet_constraints": names}
            for pk, names in result.alternatives
            if pk in visible
        ],
        "catalog_previews": [examples[pk] for pk in result.preview_listing_ids if pk in examples],
        "catalog_preview_alternatives": []
        if result.visual_search
        else [
            {"listing": examples[pk], "unmet_constraints": names}
            for pk, names in result.preview_alternatives
            if pk in examples
        ],
    }
    if result.similar_listing_ids:
        cards["similar_matches"] = [
            visible[pk] for pk in result.similar_listing_ids if pk in visible
        ]
    if result.visual_search:
        cards["similar_matches"] = [visible[pk] for pk, _ in result.alternatives if pk in visible]
        cards["catalog_preview_similar"] = [
            examples[pk] for pk, _ in result.preview_alternatives if pk in examples
        ]
    return cards


def turn_reply(result, cards):
    return {
        **({"answer": result.answer} if result.answer else {}),
        **({"suggestion": result.suggestion} if result.suggestion else {}),
        "criteria": {
            **_criteria(result.criteria),
            **({"query": result.query} if result.query else {}),
        },
        "match_count": len(cards["exact_matches"]),
        "alternative_count": len(cards["alternatives"]) + len(cards.get("similar_matches", [])),
        "preview_count": len(cards["catalog_previews"])
        + len(cards["catalog_preview_alternatives"])
        + len(cards.get("catalog_preview_similar", [])),
        **({"clarification": result.clarification} if result.clarification else {}),
    }


def result_body(session, result, cards):
    reply = turn_reply(result, cards)
    return {
        "session_id": str(session.pk),
        "version": result.version,
        "criteria": reply["criteria"],
        **({"answer": result.answer} if result.answer else {}),
        **({"suggestion": result.suggestion} if result.suggestion else {}),
        **({"visual_search": True} if result.visual_search else {}),
        **({"model_review_pending": True} if result.review_pending else {}),
        **cards,
        **({"reasons": _shown_reasons(result.reasons, cards)} if result.reasons else {}),
        "usage": _usage(session.owner_user_id, session.guest_session_hash),
        **({"clarification": reply["clarification"]} if "clarification" in reply else {}),
    }


def _shown_reasons(reasons, cards):
    """The model's reason for each listing card the buyer sees."""
    shown = {item["id"] for item in cards["exact_matches"] + cards.get("similar_matches", [])}
    return {key: why for key, why in reasons.items() if key in shown}


def history_turn_data(row):
    return {
        "id": str(row.pk),
        "message": row.message,
        "created_at": row.created_at.isoformat(),
        "reply": {key: value for key, value in row.reply.items() if key != "source_versions"},
    }


def _comparison(request, ctx):
    data = json_body(request, required={"listing_ids"}, optional={"session_id"})
    if not isinstance(data["listing_ids"], list) or not 1 <= len(data["listing_ids"]) <= 4:
        raise ApiProblem(422, "INVALID_COMPARISON", "Choose between one and four different items.")
    try:
        ids = [UUID(value) for value in data["listing_ids"]]
        if "session_id" in data:
            guest_hash, _ = _guest(request, ctx.actor)
            _owned_session(UUID(data["session_id"]), ctx.actor, guest_hash)
    except (TypeError, ValueError, AttributeError):
        raise ApiProblem(422, "INVALID_COMPARISON", "Choose valid listings.") from None
    matching = current_summaries(ids)
    return JsonResponse({"items": compare_listings(ids, inventory_ids=matching)})


@csrf_exempt
def search_models(request):
    try:
        ctx = caller(
            request, key=settings.AI_SEARCH_GATEWAY_KEY, issuer="gateway", audience="ai-search"
        )
        if ctx.actor is None:
            raise ApiProblem(401, "AUTHENTICATION_REQUIRED", "Sign in to view search settings.")
        if request.method != "GET":
            raise ApiProblem(405, "METHOD_NOT_ALLOWED", "Use a GET request.")
        response = JsonResponse(
            {
                "assistant": settings.AI_SEARCH_ASSISTANT_MODEL or None,
                "catalog": settings.AI_SEARCH_OLLAMA_MODEL or None,
                "vision": settings.AI_SEARCH_VISION_MODEL or None,
            }
        )
    except ApiProblem as error:
        response = error.response()
    response["Cache-Control"] = "no-store"
    return response


@csrf_exempt
def search_api(request, action, session_id=None):
    try:
        ctx = caller(
            request,
            key=settings.AI_SEARCH_GATEWAY_KEY,
            issuer="gateway",
            audience="ai-search",
        )
        if not ctx.client_scope:
            raise ApiProblem(401, "UNTRUSTED_CALLER", "Search requires a trusted gateway.")
        if request.method != "POST":
            raise ApiProblem(405, "METHOD_NOT_ALLOWED", "Use a POST request.")
        if action not in ("turn", "review"):
            charge_session_request(ctx.client_scope, settings.SECRET_KEY, _policy())
        if action == "seller_question":
            if ctx.actor is None:
                raise ApiProblem(401, "AUTHENTICATION_REQUIRED", "Sign in to draft a message.")
            data = json_body(
                request,
                required={"draft", "purpose", "consent"},
                optional={"target_language", "previous_draft", "recent_messages"},
            )
            if (
                data["consent"] is not True
                or data["purpose"] not in ("write", "translate")
                or data.get("target_language", "sk") not in ("sk", "en")
            ):
                raise ApiProblem(422, "INVALID_FIELDS", "Confirm Slovak translation.")
            response = JsonResponse(
                {
                    "suggestion": seller_question(
                        data["draft"],
                        previous=data.get("previous_draft", ""),
                        recent=data.get("recent_messages", []),
                        language=data.get("target_language", "sk"),
                    )
                }
            )
        elif action == "session":
            response = _session(request, ctx)
        elif action == "turn":
            response = _turn(request, ctx, session_id)
        elif action == "review":
            response = _review(request, ctx, session_id)
        else:
            response = _comparison(request, ctx)
    except ApiProblem as error:
        response = error.response()
    response["Cache-Control"] = "no-store"
    return response
