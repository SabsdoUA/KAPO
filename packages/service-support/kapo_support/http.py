"""Shared HTTP envelopes, version preconditions and signed cursor pagination."""

import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from django.core.signing import BadSignature, Signer
from django.http import JsonResponse

from .observability import code_is_safe, correlation_id

DEFAULT_LIMIT = 24
MAX_LIMIT = 100


class ApiProblem(Exception):
    """A public error. The caller supplies safe, localized user-facing copy."""

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        *,
        retryable: bool = False,
        current_version: int | None = None,
        field_errors: Mapping[str, Sequence[str]] | None = None,
        action: Mapping[str, Any] | None = None,
    ) -> None:
        if not code_is_safe(code) or not 400 <= status <= 599:
            raise ValueError("Invalid API error")
        super().__init__(code)
        self.status = status
        self.body: dict[str, Any] = {"code": code, "message": message, "retryable": retryable}
        if current_version is not None:
            self.body["current_version"] = current_version
        if field_errors is not None:
            self.body["field_errors"] = {key: list(values) for key, values in field_errors.items()}
        if action is not None:
            self.body["action"] = dict(action)

    def response(self) -> JsonResponse:
        request_id = str(correlation_id())
        return JsonResponse(
            {**self.body, "correlation_id": request_id},
            status=self.status,
            charset="utf-8",
            headers={"Cache-Control": "no-store", "X-Correlation-ID": request_id},
        )


def idempotency_conflict(
    message: str = "This key was already used for different input.",
) -> ApiProblem:
    return ApiProblem(409, "IDEMPOTENCY_CONFLICT", message)


def require_version(if_match: str | None, current: int) -> None:
    """Call while the owning aggregate is locked, or use compare-and-swap on write."""
    if if_match is None:
        raise ApiProblem(428, "PRECONDITION_REQUIRED", "An If-Match version is required.")
    value = if_match.strip()
    if value.startswith('"') and value.endswith('"'):
        value = value[1:-1]
    if not re.fullmatch(r"(?:0|[1-9][0-9]{0,18})", value):
        raise ApiProblem(400, "INVALID_VERSION", "If-Match must name one aggregate version.")
    if int(value) != current:
        raise ApiProblem(
            412, "STALE_VERSION", "This resource has changed.", current_version=current
        )


def page_limit(value: str | None) -> int:
    if value is None:
        return DEFAULT_LIMIT
    if not re.fullmatch(r"[1-9][0-9]{0,2}", value) or int(value) > MAX_LIMIT:
        raise ApiProblem(400, "INVALID_PAGE", "Page size must be between 1 and 100.")
    return int(value)


class CursorCodec:
    """An authenticated cursor scoped to one query, sort, and authorization context."""

    def __init__(self, key: str, scope: str) -> None:
        if len(key) < 32 or not scope:
            raise ValueError("Cursor requires a signing key and a nonempty scope")
        self.signer = Signer(key=key, salt="kapo.page.cursor.v1", fallback_keys=[])
        self.scope = scope

    def encode(self, position: str) -> str:
        if not position or len(position) > 512:
            raise ValueError("Invalid cursor position")
        return self.signer.sign_object([self.scope, position])

    def decode(self, token: str | None) -> str | None:
        if token is None:
            return None
        try:
            if not token or len(token) > 2048:
                raise ValueError
            value = self.signer.unsign_object(token)
            if (
                not isinstance(value, list)
                or len(value) != 2
                or value[0] != self.scope
                or not isinstance(value[1], str)
                or not 0 < len(value[1]) <= 512
            ):
                raise ValueError
            return value[1]
        except (BadSignature, ValueError) as error:
            raise ApiProblem(400, "INVALID_PAGE", "Invalid page cursor.") from error


def cursor_page[T](
    batch: Sequence[T],
    *,
    limit: int,
    cursor: CursorCodec,
    position: Callable[[T], str],
) -> dict[str, Any]:
    """Serialize a keyset batch fetched with one extra row."""
    if not 1 <= limit <= MAX_LIMIT:
        raise ValueError("Invalid page limit")
    items = list(batch[:limit])
    next_cursor = cursor.encode(position(items[-1])) if len(batch) > limit else None
    return {"items": items, "next_cursor": next_cursor}
