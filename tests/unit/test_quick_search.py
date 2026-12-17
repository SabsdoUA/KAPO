"""Verify when catalog search can skip the local language model."""

import importlib
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest


@pytest.fixture(scope="module")
def offline():
    path = Path(__file__).resolve().parents[2] / "backend/ai-search"
    with pytest.MonkeyPatch.context() as monkeypatch:
        # Every service ships a "kapo" package; import the AI Search one in isolation.
        for name in [name for name in sys.modules if name.split(".")[0] == "kapo"]:
            monkeypatch.delitem(sys.modules, name)
        monkeypatch.syspath_prepend(str(path))
        return importlib.import_module("kapo.providers.offline")


@pytest.mark.parametrize(
    "message",
    [
        "Logitech MX Master 3S under €60",
        "I’m looking for a Logitech MX Master 3S under €60.",
        "Шукаю Logitech MX Master 3S дешевше ніж 60 євро",
    ],
)
def test_model_name_and_budget_refinement_skip_inference(offline, message):
    primary = Mock()
    search = offline.FallbackSearch(primary, offline.OfflineSearch())
    first = search.interpret_search(message, {}, "en")
    assert first.value == {
        "query": "logitech mx master 3s",
        "patch": {"price_max_cents": 5999},
        "clarify": False,
    }

    refined = search.interpret_search(
        "do 70 €",
        {"prior_query": first.value["query"], "condition_set": ["used"]},
        "sk",
    )
    assert refined.value == {
        "query": first.value["query"],
        "patch": {"price_max_cents": 7000},
        "clarify": False,
    }
    primary.interpret_search.assert_not_called()


@pytest.mark.parametrize(
    "message",
    [
        "Logitech MX Master 3S around €60",
        "Шукаю Logitech MX Master 3S, бажано до 60 євро",
        "Logitech MX Master 3S under €60 or under €50",
    ],
)
def test_ambiguous_search_still_uses_model(offline, message):
    primary = Mock()
    primary.interpret_search.return_value.outcome = offline.Outcome.SUCCEEDED
    search = offline.FallbackSearch(primary, offline.OfflineSearch())
    search.interpret_search(message, {}, "en")
    primary.interpret_search.assert_called_once_with(message, {}, "en")


@pytest.mark.parametrize(
    ("message", "locale", "query", "patch"),
    [
        ("used Logitech MX Master 3S", "en", "logitech mx master 3s", {"condition_set": ["used"]}),
        ("blue Sony A6000", "en", "sony a6000", {"color": "blue"}),
        (
            "Použitý iPhone 16 Pro do 750 €",
            "sk",
            "iphone 16 pro",
            {"condition_set": ["used"], "price_max_cents": 75000},
        ),
    ],
)
def test_model_with_recognized_filters_skips_inference(offline, message, locale, query, patch):
    primary = Mock()
    search = offline.FallbackSearch(primary, offline.OfflineSearch())
    assert search.interpret_search(message, {}, locale).value == {
        "query": query,
        "patch": patch,
        "clarify": False,
    }
    primary.interpret_search.assert_not_called()


@pytest.mark.parametrize(
    ("message", "prior", "query", "patch"),
    [
        ("game console without disc drive", "", "game console without disc drive", {}),
        ("Find the same mouse", "", "mouse", {}),
        ("Find the same mouse", "desk", "mouse", {}),
        ("Nájdi rovnakú hernú myš", "mouse", "hernú myš", {}),
        ("rozkladací gauč v Bratislave", "", "rozkladací gauč bratislave", {}),
        (
            "only listings added this week",
            "playstation 5",
            "playstation 5",
            {"published_within_days": 7},
        ),
        ("iba pridané tento týždeň", "stolička", "stolička", {"published_within_days": 7}),
        ("za posledné 3 dni", "lampa", "lampa", {"published_within_days": 3}),
        ("the same model under €450", "iphone 16 pro", "iphone 16 pro", {"price_max_cents": 44999}),
        ("rovnaký model do 450 €", "iphone 16 pro", "iphone 16 pro", {"price_max_cents": 45000}),
        ("lacnejší ako 650 eur", "iphone 16 pro", "iphone 16 pro", {"price_max_cents": 64999}),
    ],
)
def test_free_text_and_followups_are_interpreted_without_the_model(
    offline, message, prior, query, patch
):
    primary = Mock()
    search = offline.FallbackSearch(primary, offline.OfflineSearch())
    context = {"prior_query": prior} if prior else {}
    value = search.interpret_search(message, context, "en").value
    assert (value["query"], value["patch"], value["clarify"]) == (query, patch, False)
    primary.interpret_search.assert_not_called()


def test_same_model_without_a_product_needs_clarification(offline):
    result = offline.OfflineSearch().interpret_search("Find the same model", {}, "en")
    assert result.value["clarify"] is True


def test_slovak_example_keeps_spelling_after_clause_cleanup(offline):
    original = "Chcem začať behať. Napríklad bežecké topánky do 55 eur."
    cleaned = offline.restore_spelling("chcem zacat behat napriklad bezecke topanky", original)
    result = offline.OfflineSearch().interpret_search(cleaned, {}, "sk")
    assert result.value["query"] == "bežecké topánky"
