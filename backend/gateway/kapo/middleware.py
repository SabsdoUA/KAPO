"""Same-origin browser authentication before dispatch to service routes."""

import json
import re
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from hmac import compare_digest
from typing import Any

from django.utils.crypto import salted_hmac
from kapo_support.auth import (
    CONTEXT_HEADER,
    CSRF_COOKIE,
    SESSION_COOKIE,
    SessionResolution,
    SessionState,
    sign_context,
    valid_csrf,
)

Resolver = Callable[[str], Awaitable[SessionResolution]]
ASGIApp = Callable[[dict[str, Any], Any, Any], Awaitable[None]]
Headers = list[tuple[bytes, bytes]]
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
UNTRUSTED = {
    b"authorization",
    b"forwarded",
    b"x-authenticated-user",
    b"x-remote-user",
    b"x-user-id",
    b"x-user-role",
}


@dataclass(frozen=True, slots=True)
class RoutePolicy:
    audience: str
    authenticated: bool = False
    forward_cookies: bool = False
    guest_csrf: bool = False


def _header(headers: Headers, name: bytes) -> str:
    values = [value for key, value in headers if key == name]
    return values[0].decode("latin-1") if len(values) == 1 else ""


def _cookie(headers: Headers, name: str) -> str:
    values = [
        value.strip()
        for key, header in headers
        if key == b"cookie"
        for part in header.decode("latin-1").split(";")
        for field, _, value in (part.strip().partition("="),)
        if field == name
    ]
    if len(values) != 1 or not re.fullmatch(r"[A-Za-z0-9_-]{1,512}", values[0]):
        return ""
    return values[0]


async def _reject(send: Any, status: int, code: str) -> None:
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [(b"content-type", b"application/json"), (b"cache-control", b"no-store")],
        }
    )
    await send({"type": "http.response.body", "body": json.dumps({"code": code}).encode()})


class GatewayAuth:
    """Authorize registered routes using a trusted Identity client.

    A service must still authorize each domain action. Unregistered paths
    receive only sanitized browser headers and no signed context.
    """

    def __init__(
        self,
        app: ASGIApp,
        *,
        policies: Mapping[str, RoutePolicy] | None = None,
        resolve_session: Resolver | None = None,
        origin: str = "",
        signing_keys: Mapping[str, str] | None = None,
        csrf_key: str = "",
        route_for: Callable[[str], RoutePolicy | None] | None = None,
    ) -> None:
        self.app = app
        self.policies = dict(policies or {})
        self.resolve_session = resolve_session
        self.origin = origin
        self.keys = dict(signing_keys or {})
        self.csrf_key = csrf_key
        self.route_for = route_for
        if (self.policies or route_for is not None) and (
            not origin
            or len(csrf_key) < 32
            or any(len(self.keys.get(route.audience, "")) < 32 for route in self.policies.values())
        ):
            raise ValueError("Registered service routes require explicit authentication settings")

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers: Headers = [
            (name.lower(), value)
            for name, value in scope.get("headers", [])
            if name.lower() not in UNTRUSTED
            and not name.lower().startswith((b"x-kapo-", b"x-forwarded-"))
        ]
        path = scope.get("path", "/")
        if path == "/internal" or path.startswith("/internal/"):
            await _reject(send, 404, "NOT_FOUND")
            return
        route = self.policies.get(path) or (self.route_for(path) if self.route_for else None)
        if route is None:
            await self.app({**scope, "headers": headers}, receive, send)
            return

        session = _cookie(headers, SESSION_COOKIE)
        resolution = SessionResolution(SessionState.ABSENT)
        if session:
            try:
                resolution = (
                    await self.resolve_session(session)
                    if self.resolve_session is not None
                    else SessionResolution(SessionState.UNAVAILABLE)
                )
            except (OSError, TimeoutError):
                resolution = SessionResolution(SessionState.UNAVAILABLE)
        if route.authenticated and resolution.state != SessionState.AUTHENTICATED:
            if resolution.state == SessionState.UNAVAILABLE:
                await _reject(send, 503, "IDENTITY_UNAVAILABLE")
            else:
                await _reject(send, 401, "AUTHENTICATION_REQUIRED")
            return

        if scope.get("method", "GET") not in SAFE_METHODS:
            cookie = _cookie(headers, CSRF_COOKIE)
            header = _header(headers, b"x-csrf-token")
            if resolution.state == SessionState.AUTHENTICATED:
                allowed = valid_csrf(cookie, header, session, key=self.csrf_key)
            elif (
                route.guest_csrf and resolution.state == SessionState.INVALID and len(cookie) == 64
            ):
                # The browser can retain both cookies after server-side expiry or revocation.
                # Verify their binding for guest commands only. No actor is restored.
                allowed = valid_csrf(cookie, header, session, key=self.csrf_key)
            else:
                allowed = (
                    route.guest_csrf
                    and resolution.state != SessionState.UNAVAILABLE
                    and len(cookie) == len(header) == 43
                    and header.isascii()
                    and compare_digest(cookie, header)
                )
            if not allowed or _header(headers, b"origin") != self.origin:
                await _reject(send, 403, "CSRF_FAILED")
                return

        peer = scope.get("client")
        client_scope = (
            salted_hmac(
                "kapo.gateway.client.v1", peer[0], secret=self.csrf_key, algorithm="sha256"
            ).hexdigest()
            if peer
            else None
        )
        token = sign_context(
            key=self.keys[route.audience],
            issuer="gateway",
            audience=route.audience,
            actor=resolution.actor,
            client_scope=client_scope,
        )
        excluded = {b"x-csrf-token"} if route.forward_cookies else {b"cookie", b"x-csrf-token"}
        upstream = [(key, value) for key, value in headers if key not in excluded]
        await self.app(
            {**scope, "headers": [*upstream, (CONTEXT_HEADER, token.encode("ascii"))]},
            receive,
            send,
        )
