"""Search reads Slovak typed without diacritics, permissive condition phrases and filters in
other languages, and asks its question in the interface language."""

import importlib
import sys
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def search():
    path = Path(__file__).resolve().parents[2] / "backend/ai-search"
    with pytest.MonkeyPatch.context() as monkeypatch:
        for name in [name for name in sys.modules if name.split(".")[0] == "kapo"]:
            monkeypatch.delitem(sys.modules, name)
        monkeypatch.syspath_prepend(str(path))
        return {
            name: importlib.import_module(f"kapo.{name}")
            for name in ("lexical", "multilingual", "providers.offline", "providers.ollama")
        }


@pytest.mark.parametrize("query", ["ruz", "rúž", "ruž"])
def test_lipstick_without_diacritics(search, query):
    assert search["lexical"].SearchIntent.parse(query).product == ("lipstick",)


def test_plain_spelling_of_another_word_is_not_a_product(search):
    # "ruze" is "ruže" (roses), not a form of "rúž".
    assert search["lexical"].SearchIntent.parse("ruze").product != ("lipstick",)


def interpret(search, message):
    result = search["providers.offline"].OfflineSearch().interpret_search(message, {}, "sk")
    return result.value["patch"]


@pytest.mark.parametrize(
    "message",
    ["bicie, môže byť aj použité", "bicie nové alebo použité", "drums, new or used"],
)
def test_used_allowed_is_not_used_only(search, message):
    assert interpret(search, message).get("condition_set") is None


def test_used_only_still_filters(search):
    assert interpret(search, "použité bicie")["condition_set"] == ["used"]


def test_condition_in_ukrainian_without_a_known_product(search):
    assert interpret(search, "шукаю айфон, вживаний")["condition_set"] == ["used"]


def test_question_is_asked_in_the_interface_language(search, monkeypatch):
    module = search["providers.ollama"]
    model = module.Ollama("http://ollama:11434", "local-model")
    seen = []
    monkeypatch.setattr(model, "_structured", lambda system, *args: seen.append(system) or {})
    model.understand_request("ruz", [], "sk")
    assert "ONE short question in Slovak" in seen[0]


def test_turn_budget_is_shared(search, monkeypatch):
    module = search["providers.ollama"]
    model = module.Ollama("http://ollama:11434", "local-model", timeout=5, per_turn=True)
    model.deadline -= 5
    with pytest.raises(module.ModelBusy):
        model._post("/api/chat", {})
