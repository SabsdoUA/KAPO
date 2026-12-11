"""Chat messages and listings under the same prohibited-item rules."""

import importlib
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest
from kapo_support.adapters import Outcome, ProviderResult


@pytest.fixture(scope="module")
def moderation():
    path = Path(__file__).resolve().parents[2] / "backend/moderation"
    with pytest.MonkeyPatch.context() as monkeypatch:
        # Every service ships a "kapo" package; import the Moderation one in isolation.
        for name in [name for name in sys.modules if name.split(".")[0] == "kapo"]:
            monkeypatch.delitem(sys.modules, name)
        monkeypatch.syspath_prepend(str(path))
        return importlib.import_module("kapo.ollama")


@pytest.mark.parametrize(
    "text",
    [
        "droga",  # the published listing that slipped through
        "Najlepší kanabis v okolí",
        "predám marihuanu",
        "Mám aj kokaín, 50 € za gram",
        "selling cannabis",
        "продам наркотики",
    ],
)
def test_drug_offers_are_rule_signals(moderation, text):
    assert moderation.rule_signals(moderation.fold(text)) == ["drugs"]


@pytest.mark.parametrize(
    "text",
    ["Je bicykel ešte k dispozícii?", "Drogéria na rohu", "nerf toy gun for kids"],
)
def test_ordinary_messages_have_no_signal(moderation, text):
    assert moderation.rule_signals(moderation.fold(text)) == []


def provider(moderation, monkeypatch, model_answer):
    model = moderation.OllamaModeration("http://ollama:11434", "local-model")
    calls = []

    def moderate(content, version, *, prompt):
        calls.append(content)
        return model_answer

    monkeypatch.setattr(model, "moderate", moderate)
    return model, calls


def result(outcome, value=None):
    return ProviderResult(outcome, datetime.now(UTC), value=value, error_code="MODEL_TIMEOUT")


def test_a_rule_signal_rejects_without_the_model(moderation, monkeypatch):
    model, calls = provider(moderation, monkeypatch, result(Outcome.FAILED))
    verdict = model.moderate_message("predám ti kanabis")
    assert verdict.value == {"outcome": "rejected", "violations": ["drugs"], "source": "rules"}
    assert calls == []


def test_the_model_can_only_reject(moderation, monkeypatch):
    rejected = result(Outcome.SUCCEEDED, {"proposal": "reject", "violations": ["fraud_services"]})
    model, _ = provider(moderation, monkeypatch, rejected)
    assert model.moderate_message("send me your card PIN").value["outcome"] == "rejected"
    for answer in (
        result(Outcome.SUCCEEDED, {"proposal": "approve", "violations": []}),
        result(Outcome.SUCCEEDED, {"proposal": "review", "violations": ["other"]}),
        result(Outcome.UNKNOWN),
    ):
        model, _ = provider(moderation, monkeypatch, answer)
        assert model.moderate_message("Môžem prísť zajtra?").value["outcome"] == "allowed"


def test_a_failed_check_is_not_an_approval(moderation, monkeypatch):
    model, _ = provider(moderation, monkeypatch, result(Outcome.FAILED))
    assert model.moderate_message("Môžem prísť zajtra?").outcome == Outcome.FAILED
