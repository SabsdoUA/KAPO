"""Model-led search for requests written in the buyer's own words.

A buyer often describes a need ("I want to get into music", "something for my new car")
rather than a product. Three steps answer such a request:

1. The local model reads the whole request, with the earlier messages of the same search,
   and names kinds of items that would serve it, what the buyer rules out, a budget, or the
   one question it must ask first. Nothing here maps a word to a product: the model decides.
2. Retrieval embeds the buyer's words and every named kind and takes the nearest listings
   for each from all active listings that pass the hard filters. Title, description,
   category and attributes are all part of each listing's vector, so a listing is found
   even when its title shares no word with the request. Lexical matches on the kinds add
   evidence. The lists are fused by rank, so no fixed similarity threshold can drop an
   item before the model sees it.
3. The model reads the request and the best candidates and returns the ones that help,
   each with a short reason drawn from the listing.

Hard filters (price, condition, delivery, category, age) apply before the model sees any
candidate and again to its picks, so it can never widen them. When the model is busy or
unavailable, the caller falls back to indexed search.
"""

import logging
import re
from dataclasses import dataclass, field
from hashlib import sha256
from statistics import median

from django.core.cache import cache
from kapo_support.adapters import Outcome

from .candidates import _dense_candidates, _lexical_candidates
from .indexing import listing_tags
from .judging import settled_by_index
from .lexical import SearchIntent, same_word, tokens
from .multilingual import PRODUCTS
from .providers.offline import folded
from .providers.ollama import ENOUGH_VERSION, PICK_VERSION, UNDERSTAND_VERSION
from .search import exact_listings, hard_filtered

LOGGER = logging.getLogger(__name__)
CACHE_SECONDS = 3600
# Listings the model reads for one request. On a CPU host each costs about two seconds of
# prompt reading; retrieval orders the whole catalog first, so the best ones are read.
POOL = 8
# Reciprocal-rank fusion: a listing near the top for any one kind is a strong candidate.
RANK_OFFSET = 4
WEIGHT_KIND = 1.0
WEIGHT_REQUEST = 0.8
WEIGHT_WORDS = 0.6
# Before the model's review, only listings that clearly stand out for a kind are shown.
SHOWN_FLOOR = 0.45
SHOWN_MARGIN = 0.06
SHOWN_LEADERS = 3
DESCRIPTION_CHARS = 90
DIALOGUE_TURNS = 4
EXACT_LOOKUP_WORDS = 6


@dataclass(frozen=True)
class Need:
    """What the model understood from the request."""

    kinds: tuple[str, ...]
    exclude: tuple[str, ...] = ()
    max_cents: int | None = None
    ask: str = ""
    new: bool = True

    def data(self):
        return {
            "kinds": list(self.kinds),
            "exclude": list(self.exclude),
            "max_cents": self.max_cents,
            "ask": self.ask,
            "new": self.new,
        }

    @classmethod
    def load(cls, data):
        return cls(
            tuple(data.get("kinds", ())),
            tuple(data.get("exclude", ())),
            data.get("max_cents"),
            data.get("ask", ""),
            data.get("new", True),
        )


@dataclass(frozen=True)
class Picks:
    """The model's choice: listings that fit, ones that could, their reasons and a question."""

    good: tuple = ()
    maybe: tuple = ()
    reasons: dict = field(default_factory=dict)
    ask: str = ""


def exact_lookup(criteria, query, message, listing_ids):
    """A product or model name the index can answer directly, without the model.

    A model name ("iphone 16 pro") or a short query whose every word is in some listing's
    title ("gucci bag", "bicie") is a lookup. A described need is not, even when short:
    "musical instrument" is in no title, so the model reads it."""
    if not query.strip():
        return False
    if settled_by_index(query):
        # A model name is answered by the index only when the index has it ("PS5" is
        # written "PlayStation 5" in a title, so the model reads that request).
        return exact_listings(criteria, text=query, listing_ids=listing_ids).exists()
    terms = SearchIntent.parse(query).product
    if not terms or len(query.split()) > 3 or len(message.split()) > EXACT_LOOKUP_WORDS:
        return False
    rows = hard_filtered(criteria)
    if listing_ids is not None:
        rows = rows.filter(pk__in=listing_ids)
    for row in _lexical_candidates(rows, terms, newest=False)[:50]:
        title = tokens(row.title)
        if all(any(same_word(term, word) for word in title) for term in terms):
            return True
    return False


def named_kinds(query):
    """Kinds of items from the shared vocabulary that the buyer's words name ("ruz": lipstick)."""
    return tuple(term for term in SearchIntent.parse(query).product if term in PRODUCTS)


def dialogue(context, message, need):
    """The buyer's messages of the current search, this one last."""
    earlier = [] if need is not None and need.new else context.get("dialogue", [])
    return [*earlier, message][-DIALOGUE_TURNS:]


def _earlier(context):
    lines = [f"shopper: {text}" for text in context.get("dialogue", [])[-DIALOGUE_TURNS:]]
    if asked := context.get("asked"):
        lines.append(f"KAPO asked: {asked}")
    return lines


def understand(provider, message, context, locale="en"):
    """The model's reading of the request; None when it gave no usable answer."""
    earlier = _earlier(context)
    key = (
        "search-need:"
        + sha256(
            "|".join((UNDERSTAND_VERSION, provider.model, locale, *earlier, message)).encode()
        ).hexdigest()
    )
    if (value := cache.get(key)) is None:
        result = provider.understand_request(message, earlier, locale)
        if result.outcome != Outcome.SUCCEEDED:
            LOGGER.warning("search_understanding_unavailable reason=%s", result.error_code)
            return None
        value = result.value
        cache.set(key, value, timeout=CACHE_SECONDS)
    new = bool(value["new"]) or not earlier
    ask = value["ask"]
    if ask:
        # Ask only when the buyer's own words do not say what to look for. Without kinds,
        # retrieval then searches by the buyer's whole request.
        shopper = [line for line in earlier if line.startswith("shopper: ")] if not new else []
        if _says_enough(provider, [*shopper, message]) is not False:
            ask = ""
    budget = value["max_eur"]
    need = Need(
        tuple(value["kinds"]) if not ask else (),
        tuple(value["not"]),
        int(round(budget * 100)) if budget else None,
        ask,
        new,
    )
    LOGGER.warning(
        "search_understanding kinds=%d exclude=%d budget=%s ask=%s new=%s",
        len(need.kinds),
        len(need.exclude),
        need.max_cents is not None,
        bool(need.ask),
        need.new,
    )
    return need


def _says_enough(provider, messages):
    key = (
        "search-enough:"
        + sha256("|".join((ENOUGH_VERSION, provider.model, *messages)).encode()).hexdigest()
    )
    if (value := cache.get(key)) is None:
        result = provider.says_enough(messages)
        if result.outcome != Outcome.SUCCEEDED:
            return None
        value = result.value
        cache.set(key, value, timeout=CACHE_SECONDS)
    return value


def request_text(context, message, need):
    """The buyer's request as the model reads it when choosing listings."""
    words = dialogue(context, message, need)
    text = " / ".join(words)
    if asked := (context.get("asked") if need is None or not need.new else ""):
        text = f"{' / '.join(words[:-1])} / (asked: {asked}) / {words[-1]}".lstrip(" /")
    return " ".join(text.split())[:700]


def _scope(criteria, need, listing_ids):
    rows = hard_filtered(criteria)
    if listing_ids is not None:
        rows = rows.filter(pk__in=listing_ids)
    if need.max_cents is not None and criteria.price_max_cents is None:
        rows = rows.filter(price_cents__lte=need.max_cents)
    return rows


def _excluded(row, exclude):
    words = set(tokens(row.title))
    return any(
        (phrase := tokens(text)) and all(any(same_word(w, t) for t in words) for w in phrase)
        for text in exclude
    )


def candidates(criteria, need, *, embed, model_version, request, listing_ids):
    """Listings for the model to read, best first, and the ones clear enough to show now."""
    rows = _scope(criteria, need, listing_ids)
    score = {}
    best_kind = {}
    shown = []
    vectors = [(text, WEIGHT_KIND) for text in need.kinds] + [(request, WEIGHT_REQUEST)]
    for text, weight in vectors:
        vector = embed(text) if embed is not None else None
        similarities = _dense_candidates(rows, vector, model_version)
        ranked = sorted(similarities, key=similarities.get, reverse=True)
        for rank, pk in enumerate(ranked):
            score[pk] = score.get(pk, 0) + weight / (RANK_OFFSET + rank)
            if weight == WEIGHT_KIND:
                best_kind[pk] = max(best_kind.get(pk, 0), similarities[pk])
        if weight == WEIGHT_KIND and len(ranked) >= 3:
            typical = median(similarities.values())
            top = ranked[0]
            if similarities[top] >= max(SHOWN_FLOOR, typical + SHOWN_MARGIN):
                shown.append(top)
    for text in need.kinds:
        terms = [term for term in SearchIntent.parse(text).product if len(term) > 2]
        for rank, row in enumerate(_lexical_candidates(rows, terms, newest=False)[:20]):
            score[row.pk] = score.get(row.pk, 0) + WEIGHT_WORDS / (RANK_OFFSET + rank)
            if rank == 0:
                shown.append(row.pk)
    if need.exclude and embed is not None:
        # A listing nearer to something the buyer ruled out than to anything they want.
        for text in need.exclude:
            similarities = _dense_candidates(rows, embed(text), model_version)
            for pk, value in similarities.items():
                if value > best_kind.get(pk, 1) and value >= SHOWN_FLOOR:
                    score.pop(pk, None)
    ordered = sorted(score, key=lambda pk: (-score[pk], pk.int))
    found = rows.in_bulk(ordered[: POOL * 2])
    pool = [found[pk] for pk in ordered if pk in found and not _excluded(found[pk], need.exclude)]
    pool = pool[:POOL]
    in_pool = {row.pk for row in pool}
    # Before the model has read them, show only clear winners that also rank high overall.
    leaders = {row.pk for row in pool[:SHOWN_LEADERS]}
    shown = [pk for pk in dict.fromkeys(shown) if pk in in_pool and pk in leaders]
    return pool, sorted(shown, key=lambda pk: -score[pk])


def _kinds(row):
    tags = listing_tags(row.pk, row.approved_revision_id)
    plain = [tag for tag in tags if not re.search(r"\b(?:gift|darcek|darček)\b", folded(tag))]
    return ", ".join(plain[:3])


def describe(row, categories):
    """A listing as the model reads it: title, category, price, condition, facts, text."""
    labels = (categories or {}).get(str(row.category), {}).get("labels", {})
    attributes = ", ".join(
        f"{name}={value}"
        for name, value in list(row.verified_attributes.items())[:3]
        if isinstance(value, (str, int, float, bool))
    )
    description = " ".join(re.sub(r"[^\w\s.,:;€%/+'-]", " ", row.description).split())
    parts = [
        row.title,
        labels.get("en", ""),
        f"{row.price_cents / 100:g} EUR",
        row.condition,
        _kinds(row),
        attributes,
        description[:DESCRIPTION_CHARS],
    ]
    return " | ".join(part for part in parts if part)


def pick(provider, request, pool, *, locale, categories):
    """The model's picks among the pool; None when it gave no usable answer."""
    if not pool:
        return Picks()
    listings = [(f"L{index}", describe(row, categories)) for index, row in enumerate(pool, 1)]
    by_code = {code: row.pk for (code, _), row in zip(listings, pool, strict=True)}
    key = (
        "search-picks:"
        + sha256(
            "|".join(
                (
                    PICK_VERSION,
                    provider.model,
                    locale,
                    folded(request),
                    *(f"{row.pk}:{row.source_version}" for row in pool),
                )
            ).encode()
        ).hexdigest()
    )
    if (value := cache.get(key)) is None:
        result = provider.pick_listings(request, listings, locale)
        if result.outcome != Outcome.SUCCEEDED:
            LOGGER.warning("search_picks_unavailable reason=%s", result.error_code)
            return None
        value = result.value
        cache.set(key, value, timeout=CACHE_SECONDS)
    good = tuple(by_code[code] for code, fit, _ in value["picks"] if fit == "good")
    maybe = tuple(by_code[code] for code, fit, _ in value["picks"] if fit == "maybe")
    reasons = {str(by_code[code]): why for code, _, why in value["picks"] if why}
    ask = value["ask"]
    LOGGER.warning(
        "search_picks candidates=%d good=%d maybe=%d ask=%s",
        len(pool),
        len(good),
        len(maybe),
        bool(ask),
    )
    return Picks(good, maybe, reasons, ask)


def nothing_found(locale):
    return (
        "V katalógu teraz nie je nič, čo by sa na túto požiadavku hodilo."
        if locale == "sk"
        else "Nothing in the catalog suits this request right now."
    )
