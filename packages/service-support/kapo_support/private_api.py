"""Signed service context and bounded JSON for private API routes."""

import json
from http.client import HTTPConnection, HTTPException
from typing import Any
from uuid import UUID

from django.core.exceptions import RequestDataTooBig
from django.http import HttpRequest

from .auth import InvalidContext, ServiceContext, sign_context, verify_context
from .http import ApiProblem


def caller(request: HttpRequest, *, key: str, issuer: str, audience: str) -> ServiceContext:
    try:
        return verify_context(
            request.headers.get("X-Kapo-Context", ""), key=key, issuer=issuer, audience=audience
        )
    except (InvalidContext, ValueError):
        raise ApiProblem(401, "UNTRUSTED_CALLER", "Request authentication is required.") from None


def json_body(
    request: HttpRequest, *, required: set[str], optional: set[str] | None = None
) -> dict[str, Any]:
    try:
        if request.content_type != "application/json" or len(request.body) > 65536:
            raise ValueError
        body = json.loads(request.body)
        if (
            not isinstance(body, dict)
            or required - body.keys()
            or body.keys() - (required | (optional or set()))
        ):
            raise ValueError
        return body
    except (RequestDataTooBig, ValueError):
        raise ApiProblem(422, "INVALID_FIELDS", "Check the required fields.") from None


def idempotency_key(request: HttpRequest) -> str:
    key = request.headers.get("Idempotency-Key", "")
    if not 1 <= len(key.strip()) <= 255 or len(key) > 255:
        raise ApiProblem(400, "IDEMPOTENCY_KEY_REQUIRED", "Supply an operation key.")
    return key


def require_identity_grant(
    *, issuer: str, key: str, actor: UUID, action: str, resource: dict[str, Any]
) -> None:
    body = signed_json(
        "identity",
        "/internal/v1/identity/authorize",
        issuer=issuer,
        audience="identity",
        key=key,
        actor=actor,
        payload={"actor": str(actor), "action": action, "resource": resource},
        unavailable_code="IDENTITY_UNAVAILABLE",
    )
    if type(body.get("allowed")) is not bool:
        raise ApiProblem(
            503, "IDENTITY_UNAVAILABLE", "Account authorization is unavailable.", retryable=True
        )
    if not body["allowed"]:
        raise ApiProblem(403, "NOT_AUTHORIZED", "This action is unavailable to your account.")


def signed_json(
    host: str,
    path: str,
    *,
    issuer: str,
    audience: str,
    key: str,
    unavailable_code: str,
    actor: UUID | None = None,
    payload: dict[str, Any] | None = None,
    port: int = 8000,
    response_limit: int = 65536,
    timeout: int = 3,
) -> dict[str, Any]:
    connection = HTTPConnection(host, port, timeout=timeout)
    try:
        token = sign_context(key=key, issuer=issuer, audience=audience, actor=actor)
        connection.request(
            "GET" if payload is None else "POST",
            path,
            body=None if payload is None else json.dumps(payload, allow_nan=False),
            headers={"Content-Type": "application/json", "X-Kapo-Context": token},
        )
        response = connection.getresponse()
        raw = response.read(response_limit + 1)
        if response.status != 200 or len(raw) > response_limit:
            raise ValueError
        body = json.loads(raw)
        if not isinstance(body, dict):
            raise ValueError
        return body
    except (OSError, HTTPException, ValueError):
        raise ApiProblem(
            503, unavailable_code, "The requested service is unavailable.", retryable=True
        ) from None
    finally:
        connection.close()
