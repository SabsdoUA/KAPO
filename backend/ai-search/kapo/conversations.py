"""Apply structured AI proposals to an owned conversation and approved listing facts."""

import dataclasses
import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import timedelta
from typing import Protocol
from uuid import UUID

from django.db import transaction
from django.utils import timezone
from kapo_support.adapters import Outcome, Payload, Result
from kapo_support.http import ApiProblem, require_version
from kapo_support.listing_content import matches_category_attribute

from .indexing import search_facets
from .judging import Judgment, needs_judgment, settled_by_index
from .lexical import MODEL_SUFFIXES, SearchIntent, extract_details, extract_turn_parts
from .lexical import tokens as _tokens
from .models import ListingProjection, SearchCriteria, SearchSession, SearchTurn
from .models.search import SearchSort
from .providers.offline import (
    LOCATION_FORMS,
    PREFERENCE,
    FallbackSearch,
    OfflineSearch,
    budget_patch,
    folded,
    quick_search,
    restore_spelling,
)
from .refinement import refinement_hint
from .search import (
    conversational_listings,
    exact_listings,
    hard_filtered,
    listings_in_order,
    near_matches,
)
from .search_schema import CRITERIA_FIELDS, TEXT_FILTERS
from .understanding import (
    Picks,
    candidates,
    dialogue,
    exact_lookup,
    named_kinds,
    nothing_found,
    pick,
    request_text,
    understand,
)
from .visual_search import PHOTO_LOOKUP_PREFIX, PHOTO_REFERENCES, visual_matches, visual_query

MAX_CENTS = 2**63 - 1
ACCOUNT_HISTORY_TTL = timedelta(days=90)


def _save_turn(session, message, result, validate_results):
    reply = validate_results(result) if validate_results is not None else None
    if session.owner_user_id is None or reply is None:
        return
    turn = session.turns.create(message=message, reply=reply)
    session.history_started_at = session.history_started_at or turn.created_at
    session.history_updated_at = turn.created_at
    session.expires_at = turn.created_at + ACCOUNT_HISTORY_TTL
    session.save(update_fields=["history_started_at", "history_updated_at", "expires_at"])
    return turn


class InvalidPatch(ValueError):
    """The proposed filters are contradictory, unsupported, or invalid."""


class SearchInterpreter(Protocol):
    def interpret_search(self, message: str, prior_criteria: Payload, locale: str) -> Result: ...


@dataclass(frozen=True)
class TurnResult:
    version: int
    criteria: SearchCriteria
    exact_listing_ids: tuple[UUID, ...]
    clarification: str = ""
    alternatives: tuple = ()
    query: str = ""
    preview_listing_ids: tuple[UUID, ...] = ()
    preview_alternatives: tuple = ()
    history_turn: SearchTurn | None = None
    visual_search: bool = False
    answer: str = ""
    suggestion: str = ""
    exact_versions: dict[UUID, int] | None = None
    # Listings the local model judged a possible but not a clear fit, shown as similar.
    similar_listing_ids: tuple[UUID, ...] = ()
    # Indexed results are shown at once; the local model's judgment follows on request.
    review_pending: bool = False
    # Why the model chose a listing, by listing id, in the buyer's language.
    reasons: dict = dataclasses.field(default_factory=dict)


def save_answer(session_id, *, user_id, guest_hash, if_match, message, answer, validate_results):
    with transaction.atomic():
        session = _owned_session(session_id, user_id, guest_hash, lock=True)
        require_version(if_match, session.criteria_version)
        result = TurnResult(
            session.criteria_version,
            _previous(session),
            (),
            query=session.context.get("query", ""),
            answer=answer,
        )
        return replace(result, history_turn=_save_turn(session, message, result, validate_results))


def _criteria_values(criteria):
    return {field: getattr(criteria, field) for field in CRITERIA_FIELDS}


def apply_patch(
    previous: SearchCriteria,
    patch: dict,
    category_rules: Callable[[UUID], dict | None],
) -> SearchCriteria:
    if not isinstance(patch, dict) or patch.keys() - CRITERIA_FIELDS:
        raise InvalidPatch("Unknown search criteria.")
    values = _criteria_values(previous)
    rules = None
    if "category" in patch:
        try:
            category = UUID(patch["category"]) if patch["category"] is not None else None
        except (AttributeError, TypeError, ValueError):
            raise InvalidPatch("Invalid category identifier.") from None
        rules = category_rules(category) if category is not None else {}
        if rules is None:
            raise InvalidPatch("Unknown category.")
        values["category"] = category

    for field in ("price_min_cents", "price_max_cents"):
        if field in patch:
            value = patch[field]
            if value is not None and (type(value) is not int or not 0 <= value <= MAX_CENTS):
                raise InvalidPatch("Price must be a nonnegative integer in cents.")
            values[field] = value
    low, high = values["price_min_cents"], values["price_max_cents"]
    if low is not None and high is not None and low > high:
        raise InvalidPatch("The minimum price exceeds the maximum price.")

    for field in ("shipping", "pickup"):
        if field in patch:
            if patch[field] is not None and type(patch[field]) is not bool:
                raise InvalidPatch("Invalid fulfillment filter.")
            values[field] = patch[field]
    for field, limit in TEXT_FILTERS.items():
        if field in patch:
            value = patch[field]
            if value is not None and (
                not isinstance(value, str) or not value.strip() or len(value.strip()) > limit
            ):
                raise InvalidPatch("Invalid text filter.")
            values[field] = "" if value is None else value.strip()
    if "condition_set" in patch:
        conditions = patch["condition_set"]
        if conditions is not None and (
            not isinstance(conditions, list) or any(c not in ("used", "new") for c in conditions)
        ):
            raise InvalidPatch("Invalid item condition.")
        values["condition_set"] = sorted(set(conditions or []))
    if "published_within_days" in patch:
        days = patch["published_within_days"]
        if days is not None and (type(days) is not int or not 1 <= days <= 365):
            raise InvalidPatch("Choose a publication age from 1 to 365 days.")
        values["published_within_days"] = days
    if "sort" in patch:
        sort = SearchSort.RELEVANCE if patch["sort"] is None else patch["sort"]
        if sort not in SearchSort.values:
            raise InvalidPatch("Unknown search ordering.")
        values["sort"] = sort
    if "validated_attributes" in patch:
        changes = patch["validated_attributes"]
        if changes is None:
            values["validated_attributes"] = {}
        elif isinstance(changes, dict):
            attributes = values["validated_attributes"].copy()
            for name, value in changes.items():
                if value is None:
                    attributes.pop(name, None)
                else:
                    attributes[name] = value
            values["validated_attributes"] = attributes
        else:
            raise InvalidPatch("Category attributes must be a set of field updates.")
    if "category" in patch or "validated_attributes" in patch:
        attributes = values["validated_attributes"]
        if attributes:
            if rules is None:
                rules = category_rules(values["category"]) if values["category"] else {}
            for name, value in attributes.items():
                rule = (rules or {}).get(name, {})
                if not matches_category_attribute(value, rule.get("type", "")):
                    raise InvalidPatch("Invalid category attribute.")
                if "allowed" in rule and value not in rule["allowed"]:
                    raise InvalidPatch("Unknown category attribute value.")
    return SearchCriteria(**values)


def compare_listings(
    listing_ids: list[UUID],
    *,
    inventory_ids=None,
    allow_previews=False,
) -> list[dict]:
    if not 1 <= len(listing_ids) <= 4 or len(set(listing_ids)) != len(listing_ids):
        raise ApiProblem(422, "INVALID_COMPARISON", "Choose between one and four different items.")
    valid_ids = [pk for pk in listing_ids if inventory_ids is None or pk in inventory_ids]
    candidates = ListingProjection.objects.filter(eligible=True)
    if not allow_previews:
        candidates = candidates.filter(is_preview=False)
    rows = candidates.in_bulk(valid_ids)
    if len(rows) != len(listing_ids):
        raise ApiProblem(404, "LISTING_NOT_FOUND", "A selected listing is unavailable.")
    attributes = set().union(*(row.verified_attributes for row in rows.values()))
    comparisons = []
    for listing_id in listing_ids:
        row = rows[listing_id]
        candidates = {
            field: getattr(row, field)
            for field in ("price_cents", "condition", "color", "brand", "shipping", "pickup")
        }
        candidates.update(
            {f"attributes.{name}": row.verified_attributes.get(name) for name in attributes}
        )
        facts = {field: value for field, value in candidates.items() if value not in (None, "")}
        comparisons.append(
            {
                "listing_id": str(listing_id),
                "facts": facts,
                "unknown_fields": sorted(candidates.keys() - facts.keys()),
            }
        )
    return comparisons


def _owned_session(session_id, user_id, guest_hash, *, lock=False):
    if (user_id is None) == (not guest_hash):
        raise ApiProblem(401, "UNTRUSTED_CALLER", "Search requires your session.")
    rows = SearchSession.objects
    if lock:
        rows = rows.select_for_update()
    session = rows.filter(
        pk=session_id,
        owner_user_id=user_id,
        guest_session_hash=guest_hash if user_id is None else None,
        expires_at__gt=timezone.now(),
    ).first()
    if session is None:
        raise ApiProblem(404, "SEARCH_NOT_FOUND", "This search session is unavailable.")
    return session


def _previous(session):
    return session.criteria.filter(version=session.criteria_version).first() or SearchCriteria()


def _interpret(
    category_rules,
    session,
    criteria,
    model,
    message,
    active_listing_id,
    categories,
    inventory_ids,
    prior_query,
    *,
    photo_context=False,
    has_new_photo=False,
):
    if len(message.strip()) == 0 or len(message) > 65535:
        raise InvalidPatch("Invalid search message.")
    previous_intent = SearchIntent.parse(prior_query)
    product_query = " ".join(previous_intent.product)
    public_criteria = _criteria_values(criteria)
    if criteria.category is not None:
        public_criteria["category"] = str(criteria.category)
    if active_listing_id is not None:
        public_criteria["active_listing"] = compare_listings(
            [active_listing_id],
            allow_previews=True,
        )[0]
    if categories is not None:
        public_criteria["categories"] = categories
        public_criteria["prior_query"] = product_query
        words = re.findall(r"[^\W_]+", folded(message))
        names = {
            " ".join(words[start : start + size])
            for start in range(len(words))
            for size in range(1, min(5, len(words) - start) + 1)
        }
        names.update(name for name, inflection in LOCATION_FORMS.items() if inflection in names)
        scope = ListingProjection.objects.filter(eligible=True, is_preview=False)
        if inventory_ids is not None:
            scope = scope.filter(pk__in=inventory_ids)
        public_criteria["facets"] = search_facets(scope, names)
    original_message = message
    clauses, preferred = extract_turn_parts(folded(message))
    details = ()
    if categories is not None and not photo_context:
        terms = []
        details = preferred
        for clause in clauses:
            _, ambiguous, clean = budget_patch(clause)
            if ambiguous:
                raise InvalidPatch("The price limits need clarification.")
            clean, required = extract_details(clean)
            terms.append(clean.strip(" ,.!?"))
            details += required
        if details or len(clauses) > 1:
            message = restore_spelling(" ".join(term for term in terms if term), original_message)
    response = None
    if photo_context:
        # Clear refinements can reuse the recognized product without letting a text
        # model rewrite it or introduce filters that were absent from the message.
        local = OfflineSearch().interpret_search(message, public_criteria, session.locale)
        if not local.value["clarify"] and (
            has_new_photo or set(_tokens(local.value["query"])) <= set(_tokens(prior_query))
        ):
            response = local
    if response is None and not message and details:
        message = product_query or ("all listings" if criteria.category else "")
    if (
        categories is not None
        and not photo_context
        and (proposal := quick_search(message, public_criteria))
    ):
        value = proposal
    else:
        if response is None:
            if isinstance(model, FallbackSearch):
                response = model.interpret_search(
                    message, public_criteria, session.locale, original_message=original_message
                )
            elif isinstance(model, OfflineSearch):
                response = model.interpret_search(message, public_criteria, session.locale)
            else:
                response = model.interpret_search(original_message, public_criteria, session.locale)
        if response.outcome != Outcome.SUCCEEDED:
            raise TimeoutError("Search provider did not return a usable result.")
        value = response.value
    if not isinstance(value, dict) or set(value) - {"patch", "query", "clarify", "suggestion"}:
        raise InvalidPatch("Unknown search provider response.")
    if type(value.get("clarify", False)) is not bool or value.get("clarify"):
        raise InvalidPatch("The request needs clarification.")
    patch = value.get("patch", {})
    if categories is not None:
        text = " ".join(clauses)
        if not PREFERENCE.search(text):
            budgets, ambiguous, _ = budget_patch(text)
            if ambiguous or not isinstance(patch, dict):
                raise InvalidPatch("The price limits need clarification.")
            patch = {**patch, **budgets}
    query = value.get("query", product_query)
    if not isinstance(query, str) or len(query) > 300:
        raise InvalidPatch("Invalid search terms.")
    if categories is not None and not photo_context:
        translated_intent = SearchIntent.parse(query)
        product = translated_intent.product
        prior = previous_intent.product
        suffix = bool(
            prior and product and set(product) <= MODEL_SUFFIXES | {"version", "verzia", "verziu"}
        )
        if suffix:
            product = tuple(word for word in prior if word not in MODEL_SUFFIXES) + tuple(
                word for word in product if word in MODEL_SUFFIXES
            )
        new_category = "category" in patch and patch["category"] not in (
            None,
            public_criteria.get("category"),
        )
        new_product = product and product != prior and not suffix
        reset = bool(prior or criteria.category) and (new_category or new_product)
        if reset:
            criteria = SearchCriteria()
        if suffix or details or previous_intent.details:
            retained = () if reset else previous_intent.details
            merged = {
                detail.words: detail for detail in (*retained, *translated_intent.details, *details)
            }
            query = SearchIntent(product, tuple(merged.values())).query()
    updated = apply_patch(criteria, patch, category_rules)
    suggestion = value.get("suggestion", "")
    return (
        updated,
        query,
        suggestion if isinstance(suggestion, str) and len(suggestion) <= 180 else "",
    )


def refine(
    session_id: UUID,
    *,
    user_id: UUID | None,
    guest_hash: str | None,
    if_match: str | None,
    message: str,
    model: SearchInterpreter,
    category_rules: Callable[[UUID], dict | None],
    active_listing_id: UUID | None = None,
    inventory_ids=None,
    preview_ids=(),
    active_scope=None,
    categories=None,
    embed=None,
    model_version: str = "",
    validate_results=None,
    confirm_matches=None,
    personalize=None,
    visual_facts=None,
    judge=None,
    defer_judgment=False,
    reader=None,
) -> TurnResult:
    """Interpret one buyer message and answer it from the catalog.

    `reader` is the local model that reads described needs (see understanding.py). Without
    it, or when it is unavailable, indexed retrieval and the older judgment answer."""
    session = _owned_session(session_id, user_id, guest_hash)
    require_version(if_match, session.criteria_version)
    previous = _previous(session)
    prior_query = session.context.get("query", "")
    visual = visual_facts or session.context.get("visual_facts")
    if visual and not visual_facts:
        prior_query = visual_query(prior_query)
        retained = set(_tokens(prior_query)) & set(visual.get("required_terms", ()))
        visual = {**visual, "required_terms": sorted(retained)}
    history_message = message or (
        "Vyhľadávanie podľa fotky" if session.locale == "sk" else "Photo search"
    )
    active = active_listing_id if active_listing_id is not None else session.active_listing_id
    context_ids = active_scope
    if context_ids is None and inventory_ids is not None:
        context_ids = set(inventory_ids) | set(preview_ids or ())
    catalog_search = categories is not None or inventory_ids is not None
    if active is not None:
        try:
            compare_listings([active], inventory_ids=context_ids, allow_previews=True)
        except ApiProblem as error:
            if active_listing_id is not None or error.status != 404:
                raise
            active = None
    unparsed = False
    try:
        base = previous
        suggestion = ""
        if visual_facts:
            prior_query = visual_query(visual_facts["product"])
            base = apply_patch(
                previous,
                {
                    "category": visual_facts["category"] or None,
                    "validated_attributes": None,
                    "brand": None,
                    "color": None,
                },
                category_rules,
            )
        intent = message
        if visual:
            intent = PHOTO_REFERENCES.sub(" ", PHOTO_LOOKUP_PREFIX.sub("", message.lstrip()))
            intent = intent.strip(" .,!?")
        if intent.strip():
            updated, query, suggestion = _interpret(
                category_rules,
                session,
                base,
                model,
                intent,
                active,
                categories,
                set(inventory_ids) | set(preview_ids or ())
                if visual and inventory_ids is not None
                else inventory_ids,
                prior_query,
                photo_context=bool(visual),
                has_new_photo=bool(visual_facts),
            )
            if visual_facts:
                query = visual_query(prior_query, query)
                required_terms = sorted(set(_tokens(query)) - set(_tokens(prior_query)))
                visual = {**visual_facts, "required_terms": required_terms}
            elif visual:
                query = visual_query(query)
                product_terms = set(_tokens(visual["product"] + " " + visual["local_product"]))
                if updated.category != previous.category:
                    visual = None
                elif query and set(_tokens(query)) <= product_terms:
                    query = prior_query
                elif query != prior_query:
                    visual = None
        else:
            updated, query = base, prior_query
    except InvalidPatch:
        if reader is not None and catalog_search and not visual and message.strip():
            # The model reads requests the rules cannot parse; it asks if it must.
            updated, query, suggestion, intent = previous, "", "", message
            unparsed = True
        else:
            return _clarify(
                session_id,
                user_id,
                guest_hash,
                if_match,
                previous,
                inventory_ids,
                preview_ids,
                history_message,
                validate_results,
            )
    except TimeoutError as error:
        raise ApiProblem(
            503, "SEARCH_UNAVAILABLE", "Search is unavailable. Try again.", retryable=True
        ) from error
    return _answer(
        session_id,
        user_id=user_id,
        guest_hash=guest_hash,
        if_match=if_match,
        session=session,
        previous=previous,
        updated=updated,
        query=query,
        prior_query=prior_query,
        suggestion=suggestion,
        intent=intent,
        visual=visual,
        active=active,
        active_listing_id=active_listing_id,
        context_ids=context_ids,
        catalog_search=catalog_search,
        inventory_ids=inventory_ids,
        preview_ids=preview_ids,
        embed=embed,
        model_version=model_version,
        validate_results=validate_results,
        confirm_matches=confirm_matches,
        personalize=personalize,
        judge=judge,
        defer_judgment=defer_judgment,
        reader=reader,
        categories=categories,
        history_message=history_message,
        unparsed=unparsed,
    )


def _clarify(
    session_id,
    user_id,
    guest_hash,
    if_match,
    previous,
    inventory_ids,
    preview_ids,
    history_message,
    validate_results,
):
    session = _owned_session(session_id, user_id, guest_hash)
    question = (
        "Čo presne chceš vyhľadať?"
        if session.locale == "sk"
        else "What exactly would you like to search for?"
    )
    with transaction.atomic():
        session = _owned_session(session_id, user_id, guest_hash, lock=True)
        require_version(if_match, session.criteria_version)
        previous_ids = [UUID(value) for value in session.context.get("exact_listing_ids", [])]
        if inventory_ids is not None:
            previous_ids = [pk for pk in previous_ids if pk in inventory_ids]
        visible = hard_filtered(previous).in_bulk(previous_ids)
        previews = [UUID(value) for value in session.context.get("preview_listing_ids", [])]
        visible_previews = hard_filtered(previous, previews=True).in_bulk(
            [pk for pk in previews if preview_ids is None or pk in preview_ids],
        )
        result = TurnResult(
            session.criteria_version,
            previous,
            tuple(listing_id for listing_id in previous_ids if listing_id in visible),
            clarification=question,
            query=session.context.get("query", ""),
            preview_listing_ids=tuple(pk for pk in previews if pk in visible_previews),
            alternatives=tuple(
                (pk, names)
                for key, names in session.context.get("alternatives", [])
                if (pk := UUID(key)) and (inventory_ids is None or pk in inventory_ids)
            ),
            preview_alternatives=tuple(
                (pk, names)
                for key, names in session.context.get("preview_alternatives", [])
                if (pk := UUID(key)) and (preview_ids is None or pk in preview_ids)
            ),
            visual_search=bool(session.context.get("visual_facts")),
        )
        result = replace(
            result, history_turn=_save_turn(session, history_message, result, validate_results)
        )
    return result


def _answer(
    session_id,
    *,
    user_id,
    guest_hash,
    if_match,
    session,
    previous,
    updated,
    query,
    prior_query,
    suggestion,
    intent,
    visual,
    active,
    active_listing_id,
    context_ids,
    catalog_search,
    inventory_ids,
    preview_ids,
    embed,
    model_version,
    validate_results,
    confirm_matches,
    personalize,
    judge,
    defer_judgment,
    reader,
    categories,
    history_message,
    unparsed=False,
):
    preferred_ids = []
    if updated.sort == SearchSort.FOR_YOU and catalog_search:
        preferred_ids = personalize() if personalize is not None else []
        if not preferred_ids:
            updated.sort = SearchSort.RELEVANCE
    if visual:
        vector = embed(f"{query} {visual['features']}") if embed and query.strip() else None
    else:
        # One bounded query embedding gives cross-language and descriptive recall. It is
        # computed before the session lock and is optional: lexical retrieval still runs.
        product_text = " ".join(SearchIntent.parse(query).product) if query.strip() else ""
        # The buyer's own sentence keeps context (who it is for, what it is used for) that
        # the extracted product words lose; a filter-only follow-up reuses the query.
        own_words = bool(intent.strip()) and set(_tokens(query)) <= set(_tokens(intent))
        embed_text = (intent if own_words else query) if product_text else ""
        vector = embed(embed_text) if embed and embed_text else None
    judged = None
    review = None
    need = None
    clarification = ""
    context = session.context
    if (
        reader is not None
        and catalog_search
        and not visual
        and intent.strip()
        and not exact_lookup(updated, query, intent, inventory_ids)
    ):
        need = understand(reader, intent, context, session.locale)
    if unparsed and need is None:
        # Only the model could read this request and it is unavailable; with no search
        # words the catalog fallback would list everything, so ask instead.
        return _clarify(
            session_id,
            user_id,
            guest_hash,
            if_match,
            previous,
            inventory_ids,
            preview_ids,
            history_message,
            validate_results,
        )
    if need is not None:
        if need.new and context.get("dialogue"):
            # A different search keeps only what this message asked for.
            updated = _fresh(previous, updated)
        low = updated.price_min_cents
        if need.max_cents is not None and updated.price_max_cents is None:
            if low is None or low <= need.max_cents:
                updated.price_max_cents = need.max_cents
        if need.ask and (kinds := named_kinds(query)):
            # The buyer named a known kind of item; search for it instead of asking.
            need = replace(need, kinds=kinds, ask="")
        request = request_text(context, intent, need)
        if need.ask:
            clarification = need.ask
            judged = Picks()
        else:
            pool, shown = candidates(
                updated,
                need,
                embed=embed,
                model_version=model_version,
                request=request,
                listing_ids=inventory_ids,
            )
            if defer_judgment and pool:
                review = {
                    "query": query,
                    "request": request,
                    "embed": "",
                    "pool": [str(row.pk) for row in pool],
                }
                judged = Picks(tuple(shown))
            else:
                judged = pick(
                    reader, request, pool, locale=session.locale, categories=categories
                ) or Picks(tuple(shown))
                if judged.ask and not judged.good and not judged.maybe:
                    clarification = judged.ask
                elif judged.ask:
                    suggestion = judged.ask
    elif judge is not None and catalog_search and not visual and query.strip():
        if query == prior_query and session.context.get("judged_query") == query:
            # A follow-up that only changes filters keeps the model's earlier choice; the
            # new hard filters are applied to it below.
            judged = Judgment(
                tuple(UUID(pk) for pk in session.context.get("judged_ids", [])),
                tuple(UUID(pk) for pk in session.context.get("judged_similar", [])),
            )
        else:
            options = {"text": query, "vector": vector, "model_version": model_version}
            indexed = _indexed(updated, options, inventory_ids)
            if needs_judgment(query, indexed):
                request = intent if own_words else f"{query}. {intent}"
                if defer_judgment:
                    review = {"query": query, "request": request, "embed": embed_text}
                else:
                    judged = _judged(judge, updated, request, options, inventory_ids, indexed)
    with transaction.atomic():
        session = _owned_session(session_id, user_id, guest_hash, lock=True)
        require_version(if_match, session.criteria_version)
        if active is not None:
            try:
                compare_listings([active], inventory_ids=context_ids, allow_previews=True)
            except ApiProblem as error:
                if active_listing_id is not None or error.status != 404:
                    raise
                active = None
        retrieval = {"text": query, "model_version": model_version, "vector": vector}
        similar = []
        if visual:
            ids, alternatives = visual_matches(
                updated, visual, **retrieval, listing_ids=inventory_ids
            )
            previews, preview_alternatives = visual_matches(
                updated,
                visual,
                **retrieval,
                listing_ids=preview_ids,
                previews=True,
            )
            if updated.category is None:
                matched_ids = (
                    *ids,
                    *previews,
                    *(pk for pk, _ in alternatives + preview_alternatives),
                )
                matched_categories = list(
                    ListingProjection.objects.filter(pk__in=matched_ids)
                    .order_by()
                    .values_list("category", flat=True)
                    .distinct()[:2]
                )
                if len(matched_categories) == 1:
                    updated.category = matched_categories[0]
        else:
            found = _catalog_results(
                updated,
                retrieval,
                judged,
                inventory_ids=inventory_ids,
                preview_ids=preview_ids,
                preferred_ids=preferred_ids,
                confirm_matches=confirm_matches,
                catalog_search=catalog_search,
                relax=need is None,
            )
            matches, ids, similar, alternatives, previews, preview_alternatives = found
            # While the model still reviews the turn, an empty result is not final yet.
            if not ids and not previews and catalog_search and review is None:
                if need is None:
                    suggestion = refinement_hint(updated, query, alternatives, session.locale)
                elif not clarification and not similar:
                    suggestion = nothing_found(session.locale)
        reasons = (
            {
                key: why
                for key, why in judged.reasons.items()
                if UUID(key) in {*ids, *(row.pk for row in similar)}
            }
            if isinstance(judged, Picks)
            else {}
        )
        result = TurnResult(
            session.criteria_version + 1,
            updated,
            ids,
            alternatives=alternatives,
            query=query,
            preview_listing_ids=previews,
            preview_alternatives=preview_alternatives,
            visual_search=bool(visual),
            suggestion=suggestion,
            exact_versions=None
            if visual
            else {row.pk: row.source_version for row in (*matches, *similar)},
            similar_listing_ids=tuple(row.pk for row in similar),
            review_pending=review is not None,
            clarification=clarification,
            reasons=reasons,
        )
        result = replace(
            result, history_turn=_save_turn(session, history_message, result, validate_results)
        )
        asked = clarification or (suggestion if isinstance(judged, Picks) and judged.ask else "")
        updated.session = session
        updated.version = session.criteria_version + 1
        updated.save()
        session.criteria_version = updated.version
        session.active_listing_id = active
        session.context = {
            **session.context,
            "query": query,
            "exact_listing_ids": list(map(str, ids)),
            "preview_listing_ids": list(map(str, previews)),
            "alternatives": [(str(pk), names) for pk, names in alternatives],
            "preview_alternatives": [(str(pk), names) for pk, names in preview_alternatives],
            "visual_facts": visual,
            "judged_query": query if judged is not None else "",
            "judged_ids": list(map(str, judged.good if judged else ())),
            "judged_similar": list(map(str, judged.maybe if judged else ())),
            "review": {**review, "version": updated.version, "suggestion": suggestion}
            if review
            else None,
            # The buyer's messages and the question asked, so a reply continues the search.
            "dialogue": dialogue(context, intent, need) if need is not None else [],
            "asked": asked,
            "need": need.data() if need is not None else None,
            "reasons": reasons,
        }
        session.save(update_fields=["criteria_version", "active_listing_id", "context"])
    return result


def _fresh(previous, updated):
    """Criteria with only the changes this message made."""
    fresh = SearchCriteria()
    for name in CRITERIA_FIELDS:
        if getattr(updated, name) != getattr(previous, name):
            setattr(fresh, name, getattr(updated, name))
    return fresh


def _indexed(criteria, options, listing_ids):
    return list(
        exact_listings(criteria, **options, listing_ids=listing_ids).values_list("pk", flat=True)[
            :24
        ]
    )


def _judged(judge, criteria, request, options, listing_ids, indexed):
    judged = judge(criteria, request=request, **options, listing_ids=listing_ids)
    if judged is not None and settled_by_index(options["text"]):
        # A model name is matched exactly by the index; another model or variant the
        # model judged a fit is offered as similar instead.
        judged = Judgment(
            tuple(pk for pk in judged.good if pk in indexed),
            tuple(pk for pk in judged.good if pk not in indexed) + judged.maybe,
        )
    return judged


def _catalog_results(
    criteria,
    retrieval,
    judged,
    *,
    inventory_ids,
    preview_ids,
    preferred_ids,
    confirm_matches,
    catalog_search=True,
    relax=True,
):
    """Matches, their ids, similar listings, alternatives, previews and preview alternatives.

    With `relax`, an empty result offers listings outside the filters; the model's own
    picks are final and offer none."""
    limit = 48 if confirm_matches is not None else 24
    if judged is not None:
        matches = listings_in_order(criteria, judged.good, listing_ids=inventory_ids, limit=limit)
    else:
        matches = conversational_listings(
            criteria,
            **retrieval,
            listing_ids=inventory_ids,
            preferred_ids=preferred_ids,
            limit=limit,
        )
    if confirm_matches is not None:
        matches = confirm_matches(matches, previews=False, limit=24)
    ids = tuple(row.pk for row in matches)
    similar = (
        listings_in_order(
            criteria,
            [pk for pk in judged.maybe if pk not in ids],
            listing_ids=inventory_ids,
            limit=12,
        )
        if judged is not None
        else []
    )
    alternatives = (
        tuple(near_matches(criteria, **retrieval, listing_ids=inventory_ids))
        if not ids and catalog_search and relax
        else ()
    )
    previews = ()
    preview_alternatives = ()
    if not ids and relax and (preview_ids is None or preview_ids):
        preview_matches = conversational_listings(
            criteria,
            **retrieval,
            listing_ids=preview_ids,
            previews=True,
            limit=24 if confirm_matches is not None else 12,
        )
        if confirm_matches is not None:
            preview_matches = confirm_matches(preview_matches, previews=True, limit=12)
        matches = [*matches, *preview_matches]
        previews = tuple(row.pk for row in preview_matches)
        if not previews:
            preview_alternatives = tuple(
                near_matches(criteria, **retrieval, listing_ids=preview_ids, previews=True)
            )
    return matches, ids, similar, alternatives, previews, preview_alternatives


def review(
    session_id: UUID,
    *,
    user_id: UUID | None,
    guest_hash: str | None,
    if_match: str | None,
    judge,
    embed=None,
    model_version: str = "",
    inventory_ids=None,
    preview_ids=(),
    validate_results=None,
    confirm_matches=None,
    reader=None,
    categories=None,
) -> TurnResult:
    """Replace the indexed results of the latest turn with the local model's judgment.

    The criteria and their version stay as they are, so a new turn sent meanwhile wins and
    this review is discarded. When the model gives no answer the indexed results stand."""
    session = _owned_session(session_id, user_id, guest_hash)
    require_version(if_match, session.criteria_version)
    pending = session.context.get("review")
    if not pending or pending.get("version") != session.criteria_version:
        raise ApiProblem(409, "REVIEW_NOT_PENDING", "These results are already final.")
    criteria = _previous(session)
    query = pending["query"]
    vector = embed(pending["embed"]) if embed and pending["embed"] else None
    options = {"text": query, "vector": vector, "model_version": model_version}
    picked = "pool" in pending
    if picked:
        # The model reads the listings retrieval chose for the described need. Hard
        # filters are checked again, so a listing changed meanwhile is not shown.
        pool = listings_in_order(
            criteria,
            [UUID(pk) for pk in pending["pool"]],
            listing_ids=inventory_ids,
            limit=len(pending["pool"]),
        )
        judged = None
        if reader is not None:
            judged = pick(
                reader, pending["request"], pool, locale=session.locale, categories=categories
            )
        if judged is None:
            shown = tuple(UUID(pk) for pk in session.context.get("exact_listing_ids", []))
            judged = Picks(shown, (), {}, "")
    else:
        indexed = _indexed(criteria, options, inventory_ids)
        judged = _judged(judge, criteria, pending["request"], options, inventory_ids, indexed)
    with transaction.atomic():
        session = _owned_session(session_id, user_id, guest_hash, lock=True)
        require_version(if_match, session.criteria_version)
        if session.context.get("review") != pending:
            raise ApiProblem(409, "REVIEW_NOT_PENDING", "These results are already final.")
        retrieval = {"text": query, "model_version": model_version, "vector": vector}
        found = _catalog_results(
            criteria,
            retrieval,
            judged,
            inventory_ids=inventory_ids,
            preview_ids=preview_ids,
            preferred_ids=[],
            confirm_matches=confirm_matches,
            relax=not picked,
        )
        matches, ids, similar, alternatives, previews, preview_alternatives = found
        suggestion = pending.get("suggestion", "")
        clarification = asked = ""
        reasons = {}
        if picked:
            shown = {str(pk) for pk in (*ids, *(row.pk for row in similar))}
            reasons = {key: why for key, why in judged.reasons.items() if key in shown}
            if judged.ask and not shown:
                clarification = asked = judged.ask
            elif judged.ask:
                suggestion = asked = judged.ask
            elif not shown:
                suggestion = nothing_found(session.locale)
        elif not ids and not previews:
            suggestion = refinement_hint(criteria, query, alternatives, session.locale)
        result = TurnResult(
            session.criteria_version,
            criteria,
            ids,
            alternatives=alternatives,
            query=query,
            preview_listing_ids=previews,
            preview_alternatives=preview_alternatives,
            suggestion=suggestion,
            exact_versions={row.pk: row.source_version for row in (*matches, *similar)},
            similar_listing_ids=tuple(row.pk for row in similar),
            clarification=clarification,
            reasons=reasons,
        )
        turn = session.turns.order_by("-pk").first() if session.owner_user_id else None
        reply = validate_results(result) if validate_results is not None else None
        if turn is not None and reply is not None:
            turn.reply = reply
            turn.save(update_fields=["reply"])
            result = replace(result, history_turn=turn)
        session.context = {
            **session.context,
            "exact_listing_ids": list(map(str, ids)),
            "preview_listing_ids": list(map(str, previews)),
            "alternatives": [(str(pk), names) for pk, names in alternatives],
            "preview_alternatives": [(str(pk), names) for pk, names in preview_alternatives],
            "judged_query": query if judged is not None else "",
            "judged_ids": list(map(str, judged.good if judged else ())),
            "judged_similar": list(map(str, judged.maybe if judged else ())),
            "review": None,
            **({"asked": asked, "reasons": reasons} if picked else {}),
        }
        session.save(update_fields=["context"])
    return result
