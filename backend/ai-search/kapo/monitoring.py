"""Apply explicit monitor commands and evaluate new confirmed publications."""

import json
from datetime import datetime
from uuid import UUID, uuid4

from django.db import transaction
from django.db.models import F
from django.utils import timezone
from kapo_support.events import enqueue
from kapo_support.http import ApiProblem, idempotency_conflict, require_version
from kapo_support.observability import correlation_id
from kapo_support.records import IdempotencyConflict, IdempotencyRecord

from .conversations import InvalidPatch, apply_patch
from .marketplace import summaries
from .models import ListingProjection, MatchCandidate, MonitorState, SavedSearch, SearchCriteria
from .search import exact_listings

FIELDS = {
    "category_id": "category",
    "min_cents": "price_min_cents",
    "max_cents": "price_max_cents",
    "condition": "condition_set",
    "brand": "brand",
    "color": "color",
    "geography": "geography",
    "attributes": "validated_attributes",
    "sort": "sort",
}
REQUIRED = {"condition", "fulfillment", "attributes", "sort"}
FULFILLMENT = {
    "shipping": ("shipping", True),
    "pickup": ("pickup", True),
    "no_shipping": ("shipping", False),
    "no_pickup": ("pickup", False),
}


def validated_snapshot(data, category_rules):
    # A monitor reports listings as they publish, so a publication-age filter is moot.
    if isinstance(data, dict):
        data = {key: value for key, value in data.items() if key != "published_within_days"}
    if (
        not isinstance(data, dict)
        or not REQUIRED <= data.keys()
        or data.keys() - (FIELDS.keys() | {"fulfillment", "query"})
        or not isinstance(data["fulfillment"], list)
        or any(
            not isinstance(value, str) or value not in FULFILLMENT for value in data["fulfillment"]
        )
        or not isinstance(data["condition"], list)
        or not isinstance(data["attributes"], dict)
        or any(value is None for value in data.values())
        or any(value is None for value in data["attributes"].values())
        or (
            "query" in data
            and (not isinstance(data["query"], str) or not 1 <= len(data["query"].strip()) <= 300)
        )
    ):
        raise ApiProblem(422, "INVALID_CRITERIA", "Use valid search filters.")
    values = {FIELDS[name]: value for name, value in data.items() if name in FIELDS}
    modes = dict(FULFILLMENT[name] for name in data["fulfillment"])
    if len(modes) != len(data["fulfillment"]):
        raise ApiProblem(422, "INVALID_CRITERIA", "Choose compatible fulfillment filters.")
    values.update(modes)
    try:
        apply_patch(SearchCriteria(), values, category_rules)
    except InvalidPatch as error:
        raise ApiProblem(422, "INVALID_CRITERIA", "Use valid search filters.") from error
    if not data.get("query") and not any(
        value not in (None, "", [], {}) for key, value in values.items() if key != "sort"
    ):
        raise ApiProblem(422, "INVALID_CRITERIA", "Choose at least one matching filter.")
    return data


def owned_monitor(actor, pk, *, lock=False):
    rows = SavedSearch.objects
    if lock:
        rows = rows.select_for_update()
    row = rows.exclude(state=MonitorState.DELETED).filter(user_id=actor, pk=pk).first()
    if row is None:
        raise ApiProblem(404, "SAVED_SEARCH_NOT_FOUND", "This saved search is unavailable.")
    return row


@transaction.atomic
def create_monitor(actor, criteria, *, key, confirmed, options=None):
    if confirmed is not True:
        raise ApiProblem(422, "CONFIRMATION_REQUIRED", "Confirm that this search should be saved.")
    # The receipt identifies owner input, independent of model output.
    payload = {"criteria": criteria, **options} if options else criteria
    if options and options.get("reference"):
        payload["reference"] = options["reference"]["thumbnail"]
    try:
        receipt, created = IdempotencyRecord.claim(
            actor=actor,
            route="saved-searches:create",
            key=key,
            body=payload,
        )
    except IdempotencyConflict as error:
        raise idempotency_conflict() from error
    if not created:
        return SavedSearch.objects.get(pk=receipt.result_ref, user_id=actor), False
    monitor = SavedSearch.objects.create(
        user_id=actor, criteria_snapshot=criteria, **(options or {})
    )
    receipt.result_ref = monitor.pk
    receipt.state = "succeeded"
    receipt.save(update_fields=["result_ref", "state"])
    return monitor, True


@transaction.atomic
def update_monitor(actor, pk, *, if_match=None, criteria=None, state=None, options=None):
    row = owned_monitor(actor, pk, lock=True)
    if state != MonitorState.DELETED:
        require_version(if_match, row.version)
    if options:
        row.channels = options.get("channels", row.channels)
        row.reference = options.get("reference", row.reference)
    if criteria is not None:
        row.criteria_snapshot = criteria
    if state is not None:
        row.state = state
    if row.state == MonitorState.DELETED:
        row.reference = None
        row.channels = None
        row.criteria_snapshot = {
            "condition": [],
            "fulfillment": [],
            "attributes": {},
            "sort": "relevance",
        }
    if row.state == MonitorState.ACTIVE:
        row.active_since = timezone.now()
    row.version += 1
    row.save(
        update_fields=[
            "criteria_snapshot",
            "state",
            "active_since",
            "version",
            "channels",
            "reference",
        ]
    )
    MatchCandidate.objects.filter(saved_search=row, state="eligible").update(state="superseded")
    return row


def _criteria(snapshot):
    values = {FIELDS[name]: snapshot[name] for name in FIELDS if name in snapshot}
    if values.get("category"):
        values["category"] = UUID(values["category"])
    values.update(dict(FULFILLMENT[name] for name in snapshot["fulfillment"]))
    return SearchCriteria(**values)


@transaction.atomic
def match_publication(event):
    """Match currently available inventory for monitors already active when it published."""
    listing_id = UUID(event["aggregate_id"])
    version = event["aggregate_version"]
    occurred_at = datetime.fromisoformat(event["occurred_at"])
    published = summaries([listing_id]).get(listing_id)
    if (
        published is None
        or published["version"] != version
        or not published["purchase_eligible"]
        or not ListingProjection.objects.filter(
            pk=listing_id, source_version=version, eligible=True
        ).exists()
    ):
        return 0
    matches = {}
    matches_by_snapshot = {}
    active = (
        SavedSearch.objects.select_for_update()
        .filter(
            state=MonitorState.ACTIVE,
            active_since__lte=occurred_at,
        )
        .order_by("pk")
    )
    for row in active.iterator(chunk_size=64):
        snapshot = row.criteria_snapshot
        term = (row.reference or {}).get("term", "")
        snapshot_key = (json.dumps(snapshot, sort_keys=True), term)
        if snapshot_key not in matches_by_snapshot:
            # A reference refines the description. Never relax the budget or text.
            filters = _criteria(snapshot)
            queries = [snapshot.get("query", "")]
            if term:
                queries.append(term)
            matches_by_snapshot[snapshot_key] = all(
                exact_listings(filters, listing_ids=[listing_id], text=query).exists()
                for query in dict.fromkeys(queries)
            )
        if not matches_by_snapshot[snapshot_key]:
            continue
        candidate, created = MatchCandidate.objects.get_or_create(
            saved_search=row,
            saved_search_version=row.version,
            listing_id=listing_id,
            listing_version=version,
            defaults={"evidence": {"hard_constraints_satisfied": True}},
        )
        if created:
            matches.setdefault(row.user_id, []).append(candidate)
    for user, candidates in matches.items():
        match_id = uuid4()
        enqueue(
            {
                "event_id": str(match_id),
                "type": "saved_search.matched",
                "producer": "AI/Search",
                "schema_version": 1,
                "occurred_at": timezone.now().isoformat(),
                "correlation_id": str(correlation_id()),
                "causation_id": event["event_id"],
                "aggregate_type": "saved-search-match",
                "aggregate_id": str(match_id),
                "aggregate_version": 1,
                "data": {
                    "user_id": str(user),
                    "listing_id": str(listing_id),
                    "listing_version": version,
                    "match_id": str(match_id),
                    "source_searches": [
                        {
                            "id": str(candidate.saved_search_id),
                            "version": candidate.saved_search_version,
                        }
                        for candidate in candidates
                    ],
                },
            }
        )
    return sum(map(len, matches.values()))


def eligible_match(actor, listing_id, listing_version):
    return bool(delivery_options(actor, listing_id, listing_version)["eligible"])


def delivery_options(actor, listing_id, listing_version):
    """Combine only current, eligible sources for this recipient and publication."""
    candidates = MatchCandidate.objects.filter(
        saved_search__user_id=actor,
        saved_search__state=MonitorState.ACTIVE,
        saved_search_version=F("saved_search__version"),
        listing_id=listing_id,
        listing_version=listing_version,
        state="eligible",
    )
    listing = summaries([listing_id]).get(listing_id)
    sources = {}
    if listing and listing["purchase_eligible"] and listing["version"] == listing_version:
        sources = {
            str(pk): channels
            for pk, channels in candidates.values_list("saved_search_id", "saved_search__channels")
        }
    return {
        "eligible": bool(sources),
        "active_source_ids": list(sources),
        "kapo_sources": [pk for pk, modes in sources.items() if modes is None or "kapo" in modes],
        "email": any("email" in (modes or []) for modes in sources.values()),
        "legacy": None in sources.values(),
    }
