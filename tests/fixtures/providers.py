"""Deterministic provider scripts kept outside deployable service packages."""

from collections import deque
from collections.abc import Callable, Iterable, Mapping
from typing import Any

from kapo_support.adapters import Result


class ScriptedProvider:
    """Script per-operation returns and verify that the scenario consumed them all."""

    def __init__(self, script: Mapping[str, Iterable[Result]]) -> None:
        self._script = {operation: deque(results) for operation, results in script.items()}
        self.calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []

    def __getattr__(self, operation: str) -> Callable[..., Result]:
        if operation.startswith("_") or operation not in self._script:
            raise AttributeError(operation)

        def call(*args: Any, **kwargs: Any) -> Result:
            self.calls.append((operation, args, kwargs))
            if not self._script[operation]:
                raise AssertionError(f"Unexpected {operation} call")
            return self._script[operation].popleft()

        return call

    def assert_drained(self) -> None:
        assert not any(self._script.values())
