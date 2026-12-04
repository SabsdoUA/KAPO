"""Local-model judgment of which retrieved listings fit a conversational request.

Indexed retrieval is fast and exact about words, numbers and filters, but it cannot tell
that a "gift for my girlfriend" may be a handbag or lipstick, or that a buyer who wants to
play a new game without a console needs a console. For such requests the local model reads
the buyer's own words and a bounded list of candidates and picks the ones that fit.

The model only chooses among listings that already pass every hard filter, so it can never
widen a budget, a location or a publication-age limit, and it never sees anything outside
the visible catalog. When it is busy, slow or unavailable the caller keeps the indexed
result, so search always answers.
"""

import logging
from hashlib import sha256
from typing import NamedTuple

from django.core.cache import cache
from kapo_support.adapters import Outcome

from .candidates import _dense_candidates, _lexical_candidates
from .lexical import SearchIntent, is_identifier
from .providers.offline import MODEL_QUERY, folded
from .providers.ollama import JUDGE_VERSION
from .search import hard_filtered

LOGGER = logging.getLogger(__name__)
# A filtered scope this small is sent whole; a larger one is narrowed by retrieval first.
# On CPU the model reads about 25 tokens a second and writes only a few, and every listing
# costs a line of prompt and a verdict in the answer, so the pool stays small.
WHOLE_SCOPE = 10
POOL = 10
DESCRIPTION_CHARS = 40
CACHE_SECONDS = 3600


def settled_by_index(query):
    """A query that is only a model name ("iphone 16 pro max") needs an exact match."""
    terms = SearchIntent.parse(query).product
    return len(query.split()) <= 5 and bool(MODEL_QUERY.fullmatch(" ".join(terms)))


def needs_judgment(query, indexed_ids):
    """Short product and model queries that already matched are settled by the index."""
    terms = SearchIntent.parse(query).product
    if not terms:
        return False
    # A model name mixes letters and digits ("r18", "ps5"); a bare number ("50 koní") is not.
    model_name = bool(MODEL_QUERY.fullmatch(" ".join(terms))) or any(
        is_identifier(term) and not term.isdigit() for term in terms
    )
    # Product terms stop at the first detail ("with ..."), so the whole query decides
    # whether it is short.
    return not (indexed_ids and (len(query.split()) <= 3 or model_name))


def _pool(criteria, *, text, vector, model_version, listing_ids):
    rows = hard_filtered(criteria)
    if listing_ids is not None:
        rows = rows.filter(pk__in=listing_ids)
    scope = list(rows.order_by("created_at", "pk")[: WHOLE_SCOPE + 1])
    if len(scope) <= WHOLE_SCOPE:
        return scope
    similarities = _dense_candidates(rows, vector, model_version)
    dense = sorted(similarities, key=similarities.get, reverse=True)
    terms = [term for term in SearchIntent.parse(text).product if len(term) > 2]
    lexical = [row.pk for row in _lexical_candidates(rows, terms, newest=False)]
    ids = []
    for pair in zip(dense, lexical, strict=False):
        ids.extend(pair)
    ids.extend(dense[len(lexical) :] or lexical[len(dense) :])
    if not ids and vector is None:
        # Without the embedding, retrieval cannot reach other languages or wording; this
        # says nothing about whether a listing fits.
        return None
    ids = list(dict.fromkeys(ids))[:POOL]
    found = rows.in_bulk(ids)
    return [found[pk] for pk in ids if pk in found]


def _describe(row):
    description = " ".join(row.description.split())[:DESCRIPTION_CHARS]
    return f"{row.title} | {description} | {row.price_cents / 100:g} EUR"


class Judgment(NamedTuple):
    """Listings that fit the request, and listings that could still suit the buyer."""

    good: tuple
    maybe: tuple


def judged_listings(provider, criteria, *, request, text, vector, model_version, listing_ids):
    """The model's picks, best first; None when it gave no usable answer."""
    pool = _pool(
        criteria, text=text, vector=vector, model_version=model_version, listing_ids=listing_ids
    )
    if pool is None:
        LOGGER.warning("search_judgment_unavailable reason=NO_CANDIDATES_WITHOUT_EMBEDDING")
        return None
    if not pool:
        return Judgment((), ())
    # The model tends to reject whatever it rates first, so the best retrieved candidate
    # is shown last; results keep retrieval order.
    shown = pool[::-1]
    listings = [(f"L{index}", _describe(row)) for index, row in enumerate(shown, start=1)]
    by_code = {code: row.pk for (code, _), row in zip(listings, shown, strict=True)}
    rank = {row.pk: index for index, row in enumerate(pool)}
    request = " ".join(request.split())[:600]
    key = (
        "search-judgment:"
        + sha256(
            "|".join(
                (
                    JUDGE_VERSION,
                    getattr(provider, "model", ""),
                    folded(request),
                    *(f"{row.pk}:{row.source_version}" for row in pool),
                )
            ).encode()
        ).hexdigest()
    )
    if (cached := cache.get(key)) is None:
        result = provider.judge_listings(request, listings)
        if result.outcome != Outcome.SUCCEEDED:
            LOGGER.warning("search_judgment_unavailable reason=%s", result.error_code)
            return None
        cached = result.value
        cache.set(key, cached, timeout=CACHE_SECONDS)
        LOGGER.warning(
            "search_judgment candidates=%d good=%d maybe=%d",
            len(pool),
            len(cached["good"]),
            len(cached["maybe"]),
        )
    picks = {
        level: sorted((by_code[code] for code in cached[level] if code in by_code), key=rank.get)
        for level in ("good", "maybe")
    }
    return Judgment(tuple(picks["good"]), tuple(picks["maybe"]))
