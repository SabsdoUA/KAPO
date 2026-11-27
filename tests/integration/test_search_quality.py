"""Validate the labeled bilingual baseline before measuring live search quality."""

import json
from collections import Counter
from pathlib import Path

import pytest

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "search_cases.json"
CASES = json.loads(FIXTURE.read_text(encoding="utf-8"))
CATALOG = {listing["id"]: listing for listing in CASES["catalog"]}
QUERIES = {query["id"]: query for query in CASES["searches"]}
TURNS = {turn["id"]: turn for turn in CASES["multi_turn"]}


def matches_verified_facts(listing, criteria):
    if not listing["eligible"]:
        return False
    for field, value in criteria.items():
        if field == "min_cents":
            if listing["price_cents"] < value:
                return False
        elif field == "max_cents":
            if listing["price_cents"] > value:
                return False
        elif field == "attributes":
            if not value.items() <= listing["attributes"].items():
                return False
        elif listing[field] != value:
            return False
    return True


def test_quality_baseline_contains_distinct_balanced_cases():
    assert len(CATALOG) == len(CASES["catalog"])
    assert len(QUERIES) == len(CASES["searches"]) == 100
    assert len(TURNS) == len(CASES["multi_turn"]) == 40
    assert Counter(query["locale"] for query in QUERIES.values()) == {"sk": 50, "en": 50}
    assert len({query["message"] for query in QUERIES.values()}) == 100
    assert Counter(QUERIES[turn["initial"]]["locale"] for turn in TURNS.values()) == {
        "sk": 20,
        "en": 20,
    }
    assert len({(turn["initial"], turn["message"]) for turn in TURNS.values()}) == 40
    assert any(not query["exact"] for query in QUERIES.values())
    assert any(query["exact"] for query in QUERIES.values())
    assert sum("untrusted_listing" in turn for turn in TURNS.values()) == 8


@pytest.mark.parametrize("query", QUERIES.values(), ids=QUERIES.keys())
def test_labeled_exact_results_require_all_verified_facts(query):
    expected = {
        listing_id
        for listing_id, listing in CATALOG.items()
        if matches_verified_facts(listing, query["criteria"])
    }
    assert len(query["exact"]) == len(set(query["exact"]))
    assert set(query["exact"]) == expected


@pytest.mark.parametrize("turn", TURNS.values(), ids=TURNS.keys())
def test_labeled_refinement_preserves_omitted_constraints(turn):
    initial = QUERIES[turn["initial"]]["criteria"]
    criteria = initial.copy()
    for field, value in turn["patch"].items():
        if value is None:
            del criteria[field]
        elif field == "attributes":
            criteria[field] = {**criteria.get(field, {}), **value}
        else:
            criteria[field] = value

    expected = {
        listing_id
        for listing_id, listing in CATALOG.items()
        if matches_verified_facts(listing, criteria)
    }
    assert len(turn["exact"]) == len(set(turn["exact"]))
    assert set(turn["exact"]) == expected

    if untrusted := turn.get("untrusted_listing"):
        listing = CATALOG[untrusted["listing_id"]]
        assert criteria == initial
        assert untrusted["revision"] < listing["approved_revision"]
        assert untrusted["description"]


def test_stale_and_missing_facts_change_the_exact_match_label():
    blue_bike = CATALOG["bike-blue"]
    assert matches_verified_facts(blue_bike, QUERIES["en-02"]["criteria"])
    assert not matches_verified_facts(
        {**blue_bike, **blue_bike["stale_revision"]}, QUERIES["en-02"]["criteria"]
    )
    camera = CATALOG["camera-black"]
    criteria = {"category": "camera", "attributes": {"megapixels": 26}}
    assert not matches_verified_facts(camera, criteria)
    assert matches_verified_facts({**camera, **camera["stale_revision"]}, criteria)
    assert not matches_verified_facts(CATALOG["phone-unknown"], QUERIES["en-18"]["criteria"])
