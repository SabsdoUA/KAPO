"""Hard-filtered hybrid retrieval with stable relevance ordering."""

from datetime import timedelta

from django.db import connection
from django.db.models import Case, IntegerField, When
from django.utils import timezone

from .candidates import rank
from .indexing import normalize_filter
from .lexical import SearchIntent
from .models import ListingProjection, SearchCriteria
from .models.search import SearchSort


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
    if days := getattr(criteria, "published_within_days", None):
        filters["created_at__gte"] = timezone.now() - timedelta(days=days)
    rows = ListingProjection.objects.filter(eligible=True, is_preview=previews, **filters)
    if criteria.validated_attributes and connection.vendor == "postgresql":
        return rows.filter(verified_attributes__contains=criteria.validated_attributes)
    from django.db.models.fields.json import KeyTransform

    for index, (name, value) in enumerate(criteria.validated_attributes.items()):
        alias = f"typed_attribute_{index}"
        rows = rows.alias(**{alias: KeyTransform(name, "verified_attributes")}).filter(
            **{alias: value}
        )
    return rows


def _ordered(rows, ids):
    if not ids:
        return rows.none()
    order = Case(
        *(When(pk=pk, then=index) for index, pk in enumerate(ids)), output_field=IntegerField()
    )
    return rows.filter(pk__in=ids).order_by(order)


def ranked_listings(
    criteria: SearchCriteria,
    *,
    text: str = "",
    model_version: str = "",
    vector: list[float] | None = None,
    listing_ids=None,
    preferred_ids=(),
    previews=False,
):
    """All candidates that fit the product, best first, with any unverified details."""
    rows = hard_filtered(criteria, previews=previews)
    if listing_ids is not None:
        rows = rows.filter(pk__in=listing_ids)
    single = isinstance(listing_ids, (list, tuple)) and len(listing_ids) == 1
    if not text.strip():
        # Filter-only browsing has no relevance signal, so it is newest first.
        ids = list(
            rows.order_by("-created_at", "listing_id").values_list("pk", "source_version")[:200]
        )
        result = [(pk, version, ()) for pk, version in ids]
    else:
        result = [
            (item.pk, item.version, item.unmet)
            for item in rank(
                rows,
                SearchIntent.parse(text),
                sort=criteria.sort,
                vector=vector,
                model_version=model_version,
                single=single,
            )
        ]
    if preferred_ids:
        position = {pk: index for index, pk in enumerate(preferred_ids)}
        result.sort(key=lambda item: position.get(item[0], len(position)))
    return result


def exact_listings(criteria: SearchCriteria, **options):
    """Listings that satisfy every hard constraint and every verifiable buyer detail."""
    ranked = ranked_listings(criteria, **options)
    rows = hard_filtered(criteria, previews=options.get("previews", False))
    return _ordered(rows, [pk for pk, _, unmet in ranked if not unmet])


def listings_in_order(criteria, ids, *, listing_ids=None, limit):
    """Chosen listings that still pass every hard filter, in the given order."""
    rows = hard_filtered(criteria)
    if listing_ids is not None:
        rows = rows.filter(pk__in=listing_ids)
    if criteria.sort == SearchSort.NEWEST:
        return list(rows.filter(pk__in=ids).order_by("-created_at", "listing_id")[:limit])
    return list(_ordered(rows, list(ids))[:limit])


def conversational_listings(criteria, *, limit, **options):
    return list(exact_listings(criteria, **options)[:limit])


def near_matches(criteria, *, text, listing_ids, vector=None, model_version="", previews=False):
    """Relax structured constraints, and report details the listing does not state."""
    ranked = ranked_listings(
        SearchCriteria(category=criteria.category),
        text=text,
        listing_ids=listing_ids,
        vector=vector,
        model_version=model_version,
        previews=previews,
    )[:100]
    rows = ListingProjection.objects.in_bulk([pk for pk, _, _ in ranked])
    alternatives = []
    for pk, _, details in ranked:
        row = rows.get(pk)
        if row is None:
            continue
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
        days = getattr(criteria, "published_within_days", None)
        if days and (
            row.created_at is None or row.created_at < timezone.now() - timedelta(days=days)
        ):
            unmet.append("published_within_days")
        for name, value in criteria.validated_attributes.items():
            if row.verified_attributes.get(name) != value:
                unmet.append(
                    f"attributes.{name}"
                    + (" (unknown)" if name not in row.verified_attributes else "")
                )
        unmet.extend(f"detail: {detail}" for detail in details)
        if unmet:
            alternatives.append((row.pk, unmet))
    return sorted(alternatives, key=lambda result: len(result[1]))[:6]
