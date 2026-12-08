from datetime import UTC, datetime
from uuid import uuid4

import pytest
from kapo_support.adapters import Outcome, ProviderResult

NOW = datetime(2026, 11, 21, 12, tzinfo=UTC)


def test_ambiguous_operation_reconciles_using_same_identity(monkeypatch):
    from pathlib import Path

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "fixtures"))
    from providers import ScriptedProvider

    operation = uuid4()
    fake = ScriptedProvider(
        {
            "create_payment": [ProviderResult(Outcome.UNKNOWN, NOW, error_code="TIMEOUT")],
            "get_payment": [ProviderResult(Outcome.SUCCEEDED, NOW, reference="payment-fixture")],
        }
    )
    assert fake.create_payment(operation).outcome == Outcome.UNKNOWN
    assert not fake.calls[0][2]
    assert fake.get_payment(operation).reference == "payment-fixture"
    assert [args[0] for _, args, _ in fake.calls] == [operation, operation]
    fake.assert_drained()


@pytest.mark.parametrize("outcome", [Outcome.UNKNOWN, Outcome.PENDING, Outcome.SUCCEEDED])
def test_only_definite_failures_can_be_retried(outcome):
    with pytest.raises(ValueError, match="definite failure"):
        ProviderResult(outcome, NOW, retryable=True)
    assert ProviderResult(Outcome.FAILED, NOW, retryable=True).retryable


def test_provider_problems_do_not_accept_raw_messages():
    with pytest.raises(ValueError, match="normalized codes"):
        ProviderResult(Outcome.FAILED, NOW, error_code="unfiltered provider message")
    with pytest.raises(ValueError, match="Naive"):
        ProviderResult(Outcome.FAILED, NOW.replace(tzinfo=None))
