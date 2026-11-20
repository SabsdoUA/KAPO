"""Validated identifiers, UTC instants and exact EUR minor-unit arithmetic."""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID


def _integer(value: int, name: str) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must be an integer, not a boolean or float")
    if value < 0:
        raise ValueError(f"{name} must be nonnegative")
    return value


@dataclass(frozen=True, slots=True)
class Money:
    cents: int

    def __post_init__(self) -> None:
        _integer(self.cents, "EUR cents")

    def __add__(self, other: "Money") -> "Money":
        if not isinstance(other, Money):
            return NotImplemented
        return Money(self.cents + other.cents)

    def __sub__(self, other: "Money") -> "Money":
        if not isinstance(other, Money):
            return NotImplemented
        return Money(self.cents - other.cents)

    def commission(self, basis_points: int) -> "Money":
        """Round half up to cents; production fee policy remains a release gate."""
        _integer(basis_points, "basis points")
        if basis_points > 10_000:
            raise ValueError("Commission cannot exceed the item amount")
        return Money((self.cents * basis_points + 5_000) // 10_000)


@dataclass(frozen=True, slots=True)
class AggregateVersion:
    value: int = 0

    def __post_init__(self) -> None:
        _integer(self.value, "aggregate version")

    def advance(self, *, expected: int) -> "AggregateVersion":
        _integer(expected, "expected version")
        if expected != self.value:
            raise ValueError("Stale aggregate version")
        # Callers must additionally enforce compare-and-swap in their DB transaction.
        return AggregateVersion(self.value + 1)


def identifier(value: str | UUID) -> UUID:
    return value if isinstance(value, UUID) else UUID(value)


def utc_timestamp(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Naive timestamps are not accepted")
    return value.astimezone(UTC)
