"""Bounded hybrid retrieval over the whole filtered projection.

Candidates come from two indexed sources, each capped:

* title-weighted full-text search with prefix terms (inflection and partial words), and
* optional bge-m3 nearest neighbours for cross-language and descriptive requests.

Every candidate is then scored in Python against the full request. Identifiers such as
model numbers must match exactly, titles outweigh descriptions, and buyer details
("with charger", "without box") are verified against the listing text. A listing that
fits the product but leaves a requested detail unstated is returned as a near match
instead of an exact match.
"""

import re
from dataclasses import dataclass

from django.contrib.postgres.search import SearchQuery, SearchRank, SearchVector
from django.db import connection
from django.db.models import F, Func, UUIDField
from django.db.models.expressions import RawSQL

from .lexical import (
    INCIDENTAL,
    INCLUSION,
    MODEL_SUFFIXES,
    NEGATION,
    Detail,
    evidence,
    is_identifier,
    same_word,
    stem,
    tokens,
)
from .models.search import SearchSort
from .multilingual import PRODUCT_GROUPS
from .providers.offline import folded

POOL = 200
DENSE_POOL = 48
# bge-m3 vectors are unit length, so cosine similarity = 1 - L2² / 2. Absolute scores
# vary by query length and language, so a dense-only hit must clear a floor, stand out
# from the scope's typical similarity, and stay close to the best hit. Calibrated on the
# live Alpha catalog (see scripts/test/live_search_probe.py).
DENSE_FLOOR = 0.45
DENSE_MARGIN = 0.08
DENSE_BAND = 0.06
DENSE_STRONG = 0.62
# Longer requests describe a need in the buyer's own words. Their similarity scores are
# lower and closer together, so a dense hit is accepted when the best match stands out
# from the scope (z-score) and stays near it. Calibrated on 68 labelled live queries.
CONVERSATIONAL = 4
LONG_QUERY = 5
LONG_FLOOR = 0.42
LONG_Z = 2.0
LONG_BAND = 0.025
SUFFIXES = MODEL_SUFFIXES


class Document(SearchVector):
    # Projection columns are non-null, so the expression matches the GIN indexes.
    def as_sql(self, compiler, connection, **extra_context):
        template = "%(function)s('simple'::regconfig, %(expressions)s)"
        return Func.as_sql(self, compiler, connection, template=template, **extra_context)


def one_edit(a, b):
    """One substitution, insertion, deletion or adjacent swap in a word of five letters."""
    if a == b or min(len(a), len(b)) < 5 or a[:2] != b[:2]:
        return False
    if not (a.isalpha() and b.isalpha()) or abs(len(a) - len(b)) > 1:
        return False
    mismatch = next(
        (i for i, (x, y) in enumerate(zip(a, b, strict=False)) if x != y), min(len(a), len(b))
    )
    if len(a) == len(b):
        return a[mismatch + 1 :] == b[mismatch + 1 :] or (
            a[mismatch : mismatch + 2] == b[mismatch : mismatch + 2][::-1]
            and a[mismatch + 2 :] == b[mismatch + 2 :]
        )
    if len(a) < len(b):
        a, b = b, a
    return a[mismatch + 1 :] == b[mismatch:]


def _lexical_candidates(rows, terms, *, newest):
    """Up to POOL rows containing any query term, ranked with title weight."""
    if not terms:
        return []
    if connection.vendor == "sqlite":
        match = " OR ".join(
            f'"{stem(term)}"*' if not is_identifier(term) else f'"{term}"' for term in terms
        )
        scope, params = (
            rows.alias(candidate_id=RawSQL("p.listing_id", (), output_field=UUIDField()))
            .filter(pk=F("candidate_id"))
            .order_by()
            .values("pk")
            .query.sql_with_params()
        )
        ordering = "p.created_at DESC NULLS LAST, " if newest else ""
        ids = RawSQL(
            "SELECT p.listing_id FROM kapo_search_fts "
            "JOIN kapo_listingprojection p ON p.rowid = kapo_search_fts.rowid "
            f"WHERE kapo_search_fts MATCH %s AND EXISTS ({scope}) "
            f"ORDER BY {ordering}bm25(kapo_search_fts, 8, 1, 5), p.listing_id LIMIT %s",
            (match, *params, POOL),
        )
        return list(rows.filter(pk__in=ids))
    query = None
    for term in terms:
        if is_identifier(term) or len(term) <= 4:
            word = SearchQuery(term, config="simple")
        else:
            word = SearchQuery(stem(term) + ":*", config="simple", search_type="raw")
        query = word if query is None else query | word
    title_vector = Document("lexical_title") + Document("lexical_model")
    document = title_vector + Document("lexical_description")
    order = [F("created_at").desc(nulls_last=True)] if newest else []
    ids = (
        rows.alias(document=document)
        .filter(document=query)
        .alias(title_rank=SearchRank(title_vector, query), lexical_rank=SearchRank(document, query))
        .order_by(*order, "-title_rank", "-lexical_rank", "pk")
        .values("pk")[:POOL]
    )
    return list(rows.filter(pk__in=ids))


def _dense_candidates(rows, vector, model_version):
    """Nearest approved-revision vectors inside the already filtered scope."""
    if vector is None or connection.vendor != "postgresql":
        return {}
    from django.db.models.functions import Cast
    from pgvector.django import L2Distance, VectorField

    from .models import ListingEmbedding

    dimension = len(vector)
    distance = L2Distance(Cast("vector", VectorField(dimensions=dimension)), vector)
    pairs = (
        ListingEmbedding.objects.filter(
            listing_id__in=rows.order_by().values("pk"),
            model_version=model_version,
            dimensions=dimension,
            revision_id=F("listing__approved_revision_id"),
        )
        .annotate(distance=distance)
        .order_by("distance")
        .values_list("listing_id", "distance")[:DENSE_POOL]
    )
    return {pk: 1 - (value * value) / 2 for pk, value in pairs}


@dataclass(frozen=True)
class Ranked:
    pk: object
    version: int
    score: tuple
    unmet: tuple[str, ...] = ()
    similarity: float | None = None


def _terms(intent):
    terms = list(dict.fromkeys(intent.product))
    if len(terms) == 1 and (family := PRODUCT_GROUPS.get(terms[0])):
        return terms, family
    return terms, frozenset()


def _evaluate(row, terms, family, details, similarity, *, single_listing=False):
    """Return (score, unmet details) or None when the listing does not fit the product."""
    head, tail = _title_parts(row.title)
    title = head + row.lexical_model.split()
    description = tail + row.lexical_description.split()
    incidental_title = bool(INCIDENTAL.search(folded(row.title)))
    specs = _specs(terms)
    identifiers = [
        term
        for index, term in enumerate(terms)
        if is_identifier(term) and term not in specs and _anchored(terms, index, title)
    ]
    suffixes = [term for term in terms if term in SUFFIXES] if identifiers else []
    required_ids = identifiers + suffixes + sorted(specs)
    title_hits = description_hits = 0
    for term in terms:
        if any(same_word(term, word) or one_edit(term, word) for word in title):
            title_hits += 1
        elif any(same_word(term, word) for word in description):
            description_hits += 1
        elif term in required_ids:
            return None
    if family and set(title) & family:
        title_hits = max(title_hits, 1)
    count = len(terms) or 1
    coverage = (title_hits + description_hits) / count
    if identifiers:
        # A model number must be stated by the listing itself and the title must be about
        # the item rather than an accessory. Other product words may be in another
        # language, so the dense score can confirm them.
        if not title_hits or incidental_title:
            return None
        lexical = coverage == 1
    elif not terms:
        lexical = True
    else:
        lexical = title_hits >= 1 and (title_hits + description_hits) >= max(1, round(0.6 * count))
        if not lexical and len(terms) >= LONG_QUERY and not incidental_title:
            # A described need is mostly context, so ask instead whether the buyer named
            # this item: most of its title words appear in the request.
            lexical = title_hits >= 2 and title_hits * 2 >= len(set(head))
        if not lexical and not incidental_title:
            lexical = _described(row.description, terms, family)
    floor = LONG_FLOOR if len(terms) >= LONG_QUERY else DENSE_FLOOR
    dense = similarity is not None and similarity >= floor
    if not (lexical or dense or single_listing and coverage == 1):
        return None
    variant = 0
    if identifiers:
        named = [i for i, word in enumerate(title) if word in identifiers or word in suffixes]
        last = named[-1] if named else None
        if last is not None and last + 1 < len(title):
            following = title[last + 1]
            variant = int(following in SUFFIXES and following not in terms)
    phrase = int(bool(terms) and " ".join(terms) in " ".join(row.lexical_title.split()))
    unmet = []
    preferred = 0
    for detail in details:
        if evidence(row, detail):
            preferred += int(not detail.required)
            continue
        if detail.required:
            if _contradicts(row, detail):
                return None
            unmet.append(("with " if detail.positive else "without ") + " ".join(detail.words))
    tier = 2 if lexical else 1
    relevance = (
        2 * title_hits / count
        + description_hits / count
        + phrase
        + (similarity or 0)
        - variant
        + 0.2 * preferred
    )
    return (tier, round(relevance, 6), int(row.lexical_title.startswith(" ".join(terms)))), unmet


def _anchored(terms, index, title):
    """A model code ("ps5", "r18") always names a product. A bare number does only next to a
    word this listing's title uses ("iphone 15", "dell 14"); otherwise it is context, such as
    "GTA 6", "12 rokov" or "size 38", and must not exclude the listing. In a short query
    every number is treated as part of the product name."""
    term = terms[index]
    if not term.isdigit() or len(terms) < CONVERSATIONAL:
        return True
    neighbours = terms[max(0, index - 1) : index] + terms[index + 1 : index + 2]
    return any(
        not is_identifier(word) and any(same_word(word, part) for part in title)
        for word in neighbours
    )


ADD_ON = re.compile(r"^\s*(?:includes?|including|comes with|with|pridavam|vratane)\b")
CLAUSE_BREAK = re.compile(r"[.!?;\n•]+")


TITLE_ADD_ON = re.compile(r"\s(?:\+|&|with|s|so|vratane|including|plus)\s")
BULLET = re.compile(r"^\s*[*•\-–·]")


def _title_parts(title):
    """Title words naming the item, and words naming add-ons after "+" or "with"."""
    head, *rest = TITLE_ADD_ON.split(folded(title), maxsplit=1)
    return tokens(head), tokens(" ".join(rest))


UNITS = frozenset(
    "gb tb mb mp cm mm m kg g km l ml w kw hz mah v palcov palce inch inches ks".split()
)
SPEC = re.compile(r"^\d+(?:[.,]\d+)?(?:" + "|".join(sorted(UNITS, key=len, reverse=True)) + r")$")


def _specs(terms):
    """Quantities such as "16gb" or "256 gb": required, but not a model name."""
    found = set()
    for index, term in enumerate(terms):
        if SPEC.match(term):
            found.add(term)
        elif term.isdigit() and index + 1 < len(terms) and terms[index + 1] in UNITS:
            found.update((term, terms[index + 1]))
    return found


def _described(description, terms, family):
    """Every product word appears in a plain description sentence about the item itself.

    Bulleted lists of contents or features, accessories after "including"/"vrátane",
    negated and compatibility clauses do not describe what is being sold."""
    for line in description.splitlines():
        if BULLET.match(line):
            continue
        for clause in CLAUSE_BREAK.split(line):
            text = folded(clause)
            if INCIDENTAL.search(text) or NEGATION.search(text) or ADD_ON.search(text):
                continue
            words = tokens(clause)
            cut = next((i for i, word in enumerate(words) if INCLUSION.fullmatch(word)), None)
            words = words[:cut]
            if family and set(words) & family:
                return True
            if all(any(same_word(term, word) for word in words) for term in terms):
                return True
    return False


def _contradicts(row, detail):
    """The listing states the opposite of a required detail."""
    opposite = type(detail)(detail.words, detail.required, not detail.positive)
    return evidence(row, opposite)


def _dense_policy(ranked, similarities, *, long_query=False):
    """Keep dense-only hits that are distinctive for this query within this scope."""
    lexical = [item for item in ranked if item.score[0] == 2]
    dense = [item for item in ranked if item.score[0] == 1]
    if not dense:
        return ranked
    if long_query and len(similarities) >= 3:
        values = list(similarities.values())
        best = max(values)
        middle = sorted(values)[len(values) // 2]
        mean = sum(values) / len(values)
        spread = (sum((value - mean) ** 2 for value in values) / len(values)) ** 0.5
        if spread == 0 or (best - middle) / spread < LONG_Z:
            return lexical
        threshold = max(LONG_FLOOR, best - LONG_BAND)
        return lexical + [item for item in dense if item.similarity >= threshold]
    if lexical:
        known = [item.similarity for item in lexical if item.similarity is not None]
        threshold = max(DENSE_STRONG, min(known) if known else DENSE_STRONG)
    else:
        values = sorted(similarities.values())
        background = values[len(values) // 2]
        best = max(item.similarity for item in dense)
        threshold = max(DENSE_FLOOR, background + DENSE_MARGIN, best - DENSE_BAND)
    return lexical + [item for item in dense if item.similarity >= threshold]


def rank(rows, intent, *, sort=SearchSort.RELEVANCE, vector=None, model_version="", single=False):
    """Score bounded lexical and dense candidates from all rows that pass hard filters."""
    terms, family = _terms(intent)
    newest = sort == SearchSort.NEWEST
    details = intent.details
    long_query = len(terms) >= LONG_QUERY
    if long_query:
        # In a described need, extra wording ("for a family with a dog") ranks listings
        # instead of excluding the ones that do not repeat it.
        details = tuple(Detail(d.words, False, d.positive) for d in details)
    if single:
        candidates = list(rows[:1])
        similarities = {}
    else:
        search_terms = sorted(family) if family else terms
        if not search_terms:
            detail_terms = [word for d in details if d.required for word in d.words]
            if detail_terms:
                candidates = _lexical_candidates(rows, detail_terms, newest=newest)
            else:
                order = [F("created_at").desc(nulls_last=True)] if newest else []
                candidates = list(rows.order_by(*order, "pk")[:POOL])
        else:
            candidates = _lexical_candidates(rows, search_terms, newest=newest)
        similarities = _dense_candidates(rows, vector, model_version) if terms else {}
        missing = set(similarities) - {row.pk for row in candidates}
        if missing:
            candidates.extend(rows.filter(pk__in=missing))
    ranked = []
    for row in candidates:
        result = _evaluate(
            row, terms, family, details, similarities.get(row.pk), single_listing=single
        )
        if result is not None:
            score, unmet = result
            ranked.append(
                Ranked(row.pk, row.source_version, score, tuple(unmet), similarities.get(row.pk))
            )
    ranked = _dense_policy(ranked, similarities, long_query=long_query)
    ranked.sort(key=lambda item: (item.score, -item.pk.int), reverse=True)
    if newest:
        created = {row.pk: row.created_at for row in candidates}
        ranked.sort(
            key=lambda item: created[item.pk].timestamp() if created[item.pk] else 0, reverse=True
        )
    return ranked
