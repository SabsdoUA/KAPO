"""Request correlation and telemetry with an explicit field allowlist."""

import logging
import re
from collections.abc import Callable
from contextvars import ContextVar
from time import perf_counter
from typing import Protocol
from uuid import UUID, uuid4

_correlation: ContextVar[UUID | None] = ContextVar("kapo_correlation", default=None)
_logger = logging.getLogger("kapo.http")
_methods = frozenset({"GET", "HEAD", "OPTIONS", "POST", "PUT", "PATCH", "DELETE"})


def correlation_id() -> UUID:
    return _correlation.get() or uuid4()


def _request_id(value: str) -> UUID:
    try:
        return UUID(value) if len(value) == 36 else uuid4()
    except ValueError:
        return uuid4()


class Request(Protocol):
    @property
    def method(self) -> str: ...

    @property
    def META(self) -> dict[str, str]: ...


class Response(Protocol):
    status_code: int

    def __setitem__(self, name: str, value: str) -> None: ...


class CorrelationMiddleware[R: Response]:
    """Echo or assign a UUID and log outcome and timing without request content."""

    def __init__(self, get_response: Callable[[Request], R]) -> None:
        self.get_response = get_response

    def __call__(self, request: Request) -> R:
        request_id = _request_id(request.META.get("HTTP_X_CORRELATION_ID", ""))
        token = _correlation.set(request_id)
        started = perf_counter()
        status = 500
        try:
            response = self.get_response(request)
            response["X-Correlation-ID"] = str(request_id)
            status = response.status_code
            return response
        finally:
            _correlation.reset(token)
            method = request.method
            _logger.info(
                "http.response",
                extra={
                    "correlation_id": str(request_id),
                    "http_method": method if method in _methods else "OTHER",
                    "http_status": status,
                    "duration_ms": round((perf_counter() - started) * 1000, 3),
                },
            )


def code_is_safe(value: str) -> bool:
    return re.fullmatch(r"[A-Z][A-Z0-9_]{0,79}", value) is not None
