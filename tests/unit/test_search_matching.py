"""Word matching and seller extraction rules behind AI search and listing assistance."""

import importlib
import sys
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def kapo():
    path = Path(__file__).resolve().parents[2] / "backend/ai-search"
    with pytest.MonkeyPatch.context() as monkeypatch:
        # Every service ships a "kapo" package; import the AI Search one in isolation.
        for name in [name for name in sys.modules if name.split(".")[0] == "kapo"]:
            monkeypatch.delitem(sys.modules, name)
        monkeypatch.syspath_prepend(str(path))
        return {
            "lexical": importlib.import_module("kapo.lexical"),
            "model": importlib.import_module("kapo.providers.model"),
            "offline": importlib.import_module("kapo.providers.offline"),
        }


@pytest.mark.parametrize(
    ("query", "word"),
    [
        ("konzola", "konzolu"),
        ("stolicka", "stolickou"),
        ("herna", "hernu"),
        ("auto", "auta"),
        ("phone", "phones"),
        ("kabelka", "kabelku"),
    ],
)
def test_inflections_of_one_word_match(kapo, query, word):
    assert kapo["lexical"].same_word(query, word)


@pytest.mark.parametrize(
    ("query", "word"),
    [
        ("steinway", "steiff"),
        ("stolicka", "stolik"),
        ("auto", "autodeacku"),
        ("16", "160"),
        ("ps5", "ps4"),
    ],
)
def test_different_words_and_model_numbers_do_not_match(kapo, query, word):
    assert not kapo["lexical"].same_word(query, word)


@pytest.mark.parametrize(
    ("message", "days"),
    [
        ("pridané dnes", 1),
        ("only listings added this week", 7),
        ("za posledných 3 dní", 3),
        ("listed in the last 14 days", 14),
        ("tento mesiac", 30),
    ],
)
def test_publication_age_is_a_filter(kapo, message, days):
    offline = kapo["offline"]
    patch, rest = offline.recency_patch(offline.folded(message))
    assert patch == {"published_within_days": days}
    assert not rest.strip()


def test_seller_prose_proposals_quote_the_seller(kapo):
    text = "Predám dubový stôl. Šírka 120 cm, výška nastaviteľná. Materiál: wood"
    rules = {
        "width_cm": {"type": "integer"},
        "material": {"type": "string", "allowed": ["wood", "metal"]},
        "weight_kg": {"type": "integer"},
    }
    result = kapo["model"].ExplicitAttributeExtractor().analyze_listing([], text, rules)
    proposals = {row["attribute"]: row for row in result.value["proposed_attributes"]}
    assert proposals["width_cm"]["value"] == 120
    assert proposals["width_cm"]["evidence"]["quote"] in text
    assert proposals["material"]["value"] == "wood"
    assert "weight_kg" not in proposals


def test_seller_prose_skips_ambiguous_values(kapo):
    text = "Width 120 cm, or 140 cm with the extension. Wood or metal legs."
    rules = {
        "width_cm": {"type": "integer"},
        "material": {"type": "string", "allowed": ["wood", "metal"]},
    }
    result = kapo["model"].ExplicitAttributeExtractor().analyze_listing([], text, rules)
    assert result.value["proposed_attributes"] == []
