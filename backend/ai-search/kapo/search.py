"""Hard-filtered exact retrieval and PostgreSQL relevance ordering."""

import re

from django.contrib.postgres.search import SearchQuery, SearchRank, SearchVector
from django.db import connection
from django.db.models import Case, F, IntegerField, OuterRef, Q, Subquery, When
from django.db.models.fields.json import KeyTransform
from django.db.models.functions import Lower
from pgvector.django import L2Distance

from .indexing import normalize_filter
from .models import ListingEmbedding, ListingProjection, SearchCriteria
from .models.search import SearchSort
from .providers.offline import folded

# Shared lexical aliases for product terminology across marketplace languages.
PRODUCT_TERMS = {
    "mouse": ("mice", "mys", "mysi", "mysou", "mysiam"),
    "gaming": ("herna", "herny", "herne", "hernu", "hernych", "hernym"),
    "wireless": (
        "bezdrotova",
        "bezdrotovy",
        "bezdrotove",
        "bezdrotovu",
        "bezdrotovych",
        "bezdrotovym",
    ),
}
ALIASES = {alias: name for name, forms in PRODUCT_TERMS.items() for alias in forms}


def _tokens(text):
    return [ALIASES.get(token, token) for token in re.findall(r"\w+", folded(text))]


def hard_filtered(criteria: SearchCriteria, *, previews=False):
    filters = {}
    for field in ("category", "shipping", "pickup"):
        value = getattr(criteria, field)
        if value is not None:
            filters[field] = value
    for field in ("brand", "color", "geography"):
        value = normalize_filter(getattr(criteria, field))
        if value:
            filters[field] = value
    if criteria.price_min_cents is not None:
        filters["price_cents__gte"] = criteria.price_min_cents
    if criteria.price_max_cents is not None:
        filters["price_cents__lte"] = criteria.price_max_cents
    if criteria.condition_set:
        filters["condition__in"] = criteria.condition_set
    rows = ListingProjection.objects.filter(eligible=True, is_preview=previews, **filters)
    if criteria.validated_attributes and connection.vendor == "postgresql":
        return rows.filter(verified_attributes__contains=criteria.validated_attributes)
    for index, (name, value) in enumerate(criteria.validated_attributes.items()):
        alias = f"typed_attribute_{index}"
        rows = rows.alias(**{alias: KeyTransform(name, "verified_attributes")}).filter(
            **{alias: value}
        )
    return rows


def exact_listings(
    criteria: SearchCriteria,
    *,
    text: str = "",
    model_version: str = "",
    vector: list[float] | None = None,
    listing_ids=None,
    require_text: bool = False,
    preferred_ids=(),
    previews=False,
    semantic_cutoff=0.85,
):
    """Rank only listings satisfying every hard constraint, with stable ties."""
    rows = hard_filtered(criteria, previews=previews)
    if listing_ids is not None:
        rows = rows.filter(pk__in=listing_ids)
    order = [F("created_at").desc(nulls_last=True)] if criteria.sort == SearchSort.NEWEST else []
    if preferred_ids:
        order.append(
            Case(
                *(When(pk=pk, then=index) for index, pk in enumerate(preferred_ids)),
                default=len(preferred_ids),
                output_field=IntegerField(),
            )
        )
    if connection.vendor == "sqlite":
        terms = set(_tokens(text))
        if not terms:
            return rows.order_by(*order, "listing_id")
        ranked = []
        for item in rows.only("listing_id", "title", "description"):
            title = set(_tokens(item.title))
            description = set(_tokens(item.description))
            rank = 3 * len(terms & title) + len(terms & description)
            if terms <= (title | description) or not require_text:
                ranked.append((item.pk, rank))
        if not ranked:
            return rows.none()
        ordering = Case(
            *(When(pk=pk, then=rank) for pk, rank in ranked), output_field=IntegerField()
        )
        return rows.filter(pk__in=[pk for pk, _ in ranked]).order_by(
            *order, ordering.desc(), "listing_id"
        )
    if text.strip():
        terms = list(dict.fromkeys(_tokens(text)))[:16]
        if not terms:
            return rows.none() if require_text else rows.order_by(*order, "listing_id")
        query = SearchQuery(terms[0], config="simple")
        for term in terms[1:]:
            query |= SearchQuery(term, config="simple")
        document = SearchVector(_normalized("title"), config="simple", weight="A") + SearchVector(
            _normalized("description"), config="simple", weight="B"
        )
        rows = rows.annotate(lexical_score=SearchRank(document, query))
        order.append("-lexical_score")
    if vector is not None:
        if not model_version or not vector:
            raise ValueError("Semantic ranking requires a model version and vector.")
        embedding = (
            ListingEmbedding.objects.filter(
                listing_id=OuterRef("pk"),
                revision_id=OuterRef("approved_revision_id"),
                model_version=model_version,
                dimensions=len(vector),
            )
            .annotate(distance=L2Distance("vector", vector))
            .values("distance")[:1]
        )
        rows = rows.annotate(semantic_distance=Subquery(embedding))
        order.append(F("semantic_distance").asc(nulls_last=True))
    if require_text and text.strip():
        all_terms = SearchQuery(" ".join(terms), config="simple", search_type="plain")
        rows = rows.annotate(lexical_document=document)
        matches = Q(lexical_document=all_terms)
        if vector is not None:
            matches |= Q(semantic_distance__lte=semantic_cutoff)
        rows = rows.filter(matches)
    return rows.order_by(*order, "listing_id")


def _normalized(field):
    from django.db.models import Func, TextField, Value

    accents = "áäčďéěíĺľňóôŕřšťúůýž"
    value = Func(
        Lower(field),
        Value(accents),
        Value(folded(accents)),
        function="translate",
        output_field=TextField(),
    )
    for term, forms in PRODUCT_TERMS.items():
        value = Func(
            value,
            Value(r"\m(" + "|".join(forms) + r")\M"),
            Value(term),
            Value("g"),
            function="regexp_replace",
            output_field=TextField(),
        )
    return value


def conversational_listings(criteria, *, limit, **options):
    """Use the same lexical and strong semantic matches first, then try a wider semantic range."""
    matches = list(exact_listings(criteria, **options)[:limit])
    if not matches and options.get("vector") is not None and options.get("text"):
        matches = list(exact_listings(criteria, semantic_cutoff=0.96, **options)[:limit])
    return matches


def near_matches(criteria, *, text, listing_ids, vector=None, model_version="", previews=False):
    """Relax structured constraints only, and derive the differences from indexed facts."""
    candidates = conversational_listings(
        SearchCriteria(category=criteria.category),
        text=text,
        listing_ids=listing_ids,
        require_text=True,
        vector=vector,
        model_version=model_version,
        previews=previews,
        limit=100,
    )
    alternatives = []
    for row in candidates:
        unmet = []
        for field in ("brand", "color", "geography", "shipping", "pickup"):
            expected = getattr(criteria, field)
            actual = getattr(row, field)
            if (
                expected not in ("", None)
                and (normalize_filter(expected) if isinstance(expected, str) else expected)
                != actual
            ):
                unmet.append(field + (" (unknown)" if actual in ("", None) else ""))
        if criteria.condition_set and row.condition not in criteria.condition_set:
            unmet.append("condition" + (" (unknown)" if not row.condition else ""))
        if criteria.price_max_cents is not None and row.price_cents > criteria.price_max_cents:
            unmet.append("max_cents")
        if criteria.price_min_cents is not None and row.price_cents < criteria.price_min_cents:
            unmet.append("min_cents")
        for name, value in criteria.validated_attributes.items():
            if row.verified_attributes.get(name) != value:
                unmet.append(
                    f"attributes.{name}"
                    + (" (unknown)" if name not in row.verified_attributes else "")
                )
        if unmet:
            alternatives.append((row.pk, unmet))
    return sorted(alternatives, key=lambda result: len(result[1]))[:6]
