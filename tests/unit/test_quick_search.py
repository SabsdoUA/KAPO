"""Verify when catalog search can skip the local language model."""

import importlib.util
from pathlib import Path
from unittest.mock import Mock

import pytest


@pytest.fixture(scope="module")
def offline():
    path = Path(__file__).resolve().parents[2] / "backend/ai-search/kapo/providers/offline.py"
    spec = importlib.util.spec_from_file_location("kapo_quick_search_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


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
        "used Logitech MX Master 3S",
        "blue Sony A6000",
        "Logitech MX Master 3S around €60",
        "Шукаю Logitech MX Master 3S, бажано до 60 євро",
        "Logitech MX Master 3S under €60 or under €50",
        "Can you compare these models?",
    ],
)
def test_qualified_or_ambiguous_search_still_uses_model(offline, message):
    primary = Mock()
    primary.interpret_search.return_value.outcome = offline.Outcome.SUCCEEDED
    search = offline.FallbackSearch(primary, offline.OfflineSearch())
    search.interpret_search(message, {}, "en")
    primary.interpret_search.assert_called_once_with(message, {}, "en")
