"""Validate how the local model's reading of a buyer's request and its picks are accepted."""

import importlib
import sys
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def ollama():
    path = Path(__file__).resolve().parents[2] / "backend/ai-search"
    with pytest.MonkeyPatch.context() as monkeypatch:
        # Every service ships a "kapo" package; import the AI Search one in isolation.
        for name in [name for name in sys.modules if name.split(".")[0] == "kapo"]:
            monkeypatch.delitem(sys.modules, name)
        monkeypatch.syspath_prepend(str(path))
        return importlib.import_module("kapo.providers.ollama")


def provider(module, answer, monkeypatch):
    model = module.Ollama("http://ollama:11434", "local-model")
    monkeypatch.setattr(model, "_structured", lambda *args: answer)
    return model


def test_understanding_cleans_kinds_and_budget(ollama, monkeypatch):
    answer = {
        "new": True,
        "ask": "",
        "kinds": ["drum_kit", "Drum kit", " digital  piano ", 7],
        "not": ["toy"],
        "max_eur": 40,
    }
    result = provider(ollama, answer, monkeypatch).understand_request("music", [])
    assert result.value == {
        "new": True,
        "kinds": ["drum kit", "digital piano"],
        "not": ["toy"],
        "max_eur": 40,
        "ask": "",
    }


@pytest.mark.parametrize("budget", [0, -5, "40", float("nan"), True])
def test_understanding_ignores_an_invalid_budget(ollama, monkeypatch, budget):
    answer = {"new": False, "ask": "", "kinds": ["lipstick"], "not": [], "max_eur": budget}
    result = provider(ollama, answer, monkeypatch).understand_request("makeup", ["gift"])
    assert result.value["max_eur"] is None


def test_picks_keep_only_known_listings_once(ollama, monkeypatch):
    answer = {
        "picks": [
            {"id": "L2", "fit": "good", "why": "Electronic  drum kit for beginners", "check": ""},
            {"id": "L2", "fit": "maybe", "why": "again", "check": "Ignored?"},
            {"id": "L9", "fit": "good", "why": "not shown", "check": "Ignored?"},
            {
                "id": "L1",
                "fit": "maybe",
                "why": "Fits ISOfix cars",
                "check": "Which car do you own?",
            },
        ],
    }
    listings = [("L1", "Car seat"), ("L2", "Drum kit")]
    result = provider(ollama, answer, monkeypatch).pick_listings("music", listings, "en")
    assert result.value == {
        "picks": [
            ("L2", "good", "Electronic drum kit for beginners"),
            ("L1", "maybe", "Fits ISOfix cars"),
        ],
        "ask": "Which car do you own?",
    }


def test_pick_schema_allows_only_shown_codes(ollama):
    schema = ollama.pick_output(3)
    item = schema["properties"]["picks"]["items"]
    assert item["properties"]["id"]["enum"] == ["L1", "L2", "L3"]
    assert schema["properties"]["picks"]["maxItems"] == 3


def test_model_failure_is_reported_not_raised(ollama, monkeypatch):
    failed = ollama.ProviderResult(
        ollama.Outcome.FAILED, ollama.datetime.now(ollama.UTC), error_code="MODEL_BUSY"
    )
    result = provider(ollama, failed, monkeypatch).understand_request("music", [])
    assert result.outcome == ollama.Outcome.FAILED


@pytest.mark.parametrize(("answer", "expected"), [("yes", True), ("no", False)])
def test_enough_check_is_a_yes_or_no(ollama, monkeypatch, answer, expected):
    result = provider(ollama, {"answer": answer}, monkeypatch).says_enough(["gift for mom"])
    assert result.value is expected


def test_enough_check_rejects_other_answers(ollama, monkeypatch):
    result = provider(ollama, {"answer": "maybe"}, monkeypatch).says_enough(["gift"])
    assert result.outcome == ollama.Outcome.FAILED
