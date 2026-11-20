from datetime import UTC, datetime, timedelta, timezone
from uuid import uuid4

import pytest
from kapo_support.types import AggregateVersion, Money, identifier, utc_timestamp


@pytest.mark.parametrize("amount", [-1, 1.2, True, "100", None])
def test_money_rejects_non_integer_or_negative_values(amount):
    with pytest.raises((TypeError, ValueError)):
        Money(amount)


def test_money_preserves_integer_arithmetic():
    assert (Money(30_000) + Money(350)).cents == 30_350
    assert Money(30_000).commission(300).cents == 900
    assert Money(1).commission(300).cents == 0
    with pytest.raises(ValueError):
        Money(10) - Money(11)


def test_version_requires_exact_precondition():
    version = AggregateVersion(3)
    assert version.advance(expected=3).value == 4
    with pytest.raises(ValueError):
        version.advance(expected=2)
    with pytest.raises(TypeError):
        AggregateVersion(True)


def test_ids_and_timestamps_are_validated():
    value = uuid4()
    assert identifier(str(value)) == value
    with pytest.raises(ValueError):
        identifier("not-a-uuid")
    local = datetime(2026, 11, 7, 12, tzinfo=timezone(timedelta(hours=1)))
    assert utc_timestamp(local) == datetime(2026, 11, 7, 11, tzinfo=UTC)
    with pytest.raises(ValueError):
        utc_timestamp(datetime(2026, 11, 7))
