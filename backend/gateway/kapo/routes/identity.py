"""Allowlisted gateway transport to the Identity owner on the private network."""

import asyncio
import json
import re
from http.client import HTTPConnection, HTTPException
from secrets import token_urlsafe
from urllib.parse import parse_qs
from uuid import UUID

from kapo_support.auth import (
    CSRF_COOKIE,
    SessionResolution,
    SessionState,
    browser_cookie,
    sign_context,
)

from ..middleware import GatewayAuth, RoutePolicy, _cookie, _reject

GUEST = {
    f"/api/v1/auth/{suffix}"
    for suffix in (
        "register",
        "verify-email",
        "verify-email/resend",
        "login",
        "recovery",
        "reset-password",
        "google/start",
        "google/callback",
    )
}
PROTECTED = {
    "/api/v1/auth/logout",
    "/api/v1/me",
    "/api/v1/me/profile",
    "/api/v1/me/profile/avatar",
    "/api/v1/me/preferences",
    "/api/v1/me/profile-verification",
    "/api/v1/me/profile-verification/evidence",
    "/api/v1/me/recommendation-history",
}
ID = r"[a-fA-F0-9-]{36}"


def route_for(path):
    if path in GUEST:
        return RoutePolicy("identity", forward_cookies=True, guest_csrf=True)
    if path in PROTECTED or re.fullmatch(
        rf"/api/v1/(?:ops/users/{ID}/restrictions|me/recommendation-history/{ID})", path
    ):
        return RoutePolicy("identity", authenticated=True, forward_cookies=True)
    if re.fullmatch(rf"/api/v1/profiles/{ID}", path):
        return RoutePolicy("identity")
    return None


def exchange(method, path, headers, body, *, host="identity", port=8000, timeout=5):
    conn = HTTPConnection(host, port, timeout=timeout)
    try:
        conn.request(method, path, body=body, headers=headers)
        response = conn.getresponse()
        allowed = {
            "content-type",
            "cache-control",
            "set-cookie",
            "location",
            "referrer-policy",
            "x-correlation-id",
            "x-content-type-options",
        }
        return (
            response.status,
            [
                (name.lower().encode(), value.encode("latin-1"))
                for name, value in response.getheaders()
                if name.lower() in allowed
            ],
            response.read(1024 * 1024),
        )
    finally:
        conn.close()


def mount_identity(
    fallback,
    *,
    key,
    origin,
    csrf_key,
    marketplace_key,
    moderation_key=None,
    search_key=None,
    search_host="ai-search",
    search_port=8000,
    identity_enabled=True,
    notifications_key=None,
    commerce_key=None,
    messaging_key=None,
):
    from . import commerce, listings, search

    def order_route(path):
        if identity_enabled:
            return commerce.route_for(
                path,
                commerce_enabled=bool(commerce_key),
                messaging_enabled=bool(messaging_key),
            )

    def marketplace_route(path):
        if identity_enabled:
            return listings.route_for(path, supply_enabled=moderation_key is not None)

    def policy(path):
        if notifications_key and search.NOTIFICATIONS.fullmatch(path):
            return RoutePolicy("notifications", authenticated=True)
        return (
            (route_for(path) if identity_enabled else None)
            or marketplace_route(path)
            or order_route(path)
            or (search.route_for(path) if search_key else None)
        )

    async def resolve(session):
        if not identity_enabled:
            return SessionResolution(SessionState.ABSENT)
        token = sign_context(key=key, issuer="gateway", audience="identity")
        try:
            status, _, body = await asyncio.to_thread(
                exchange,
                "POST",
                "/internal/v1/identity/resolve-session",
                {"X-Kapo-Context": token, "Content-Type": "application/json"},
                json.dumps({"session_token": session}).encode(),
            )
            if status != 200:
                return SessionResolution(SessionState.UNAVAILABLE)
            data = json.loads(body)
            return SessionResolution(
                SessionState(data["state"]), UUID(data["actor"]) if data["actor"] else None
            )
        except (ValueError, KeyError, OSError, HTTPException):
            return SessionResolution(SessionState.UNAVAILABLE)

    async def dispatch(scope, receive, send):
        if scope["type"] != "http":
            await fallback(scope, receive, send)
            return
        path = scope["path"]
        if notifications_key and search.NOTIFICATIONS.fullmatch(path):
            await search.dispatch(scope, receive, send, exchange, "notifications-web", 8000)
            return
        if search_key and search.route_for(path):
            await search.dispatch(
                scope,
                receive,
                send,
                exchange,
                search_host,
                search_port,
                search_key=search_key,
                messaging_key=messaging_key,
            )
            return
        supply = marketplace_route(path) or order_route(path)
        if supply is not None:
            await listings.dispatch(scope, receive, send, supply)
            return
        if not identity_enabled or route_for(path) is None:

            async def decorate(event):
                if (
                    event["type"] == "http.response.start"
                    and scope["method"] == "GET"
                    and not _cookie(scope["headers"], CSRF_COOKIE)
                    and any(
                        k == b"content-type" and v.startswith(b"text/html")
                        for k, v in event["headers"]
                    )
                ):
                    value = browser_cookie(CSRF_COOKIE, token_urlsafe(32), max_age=3600)
                    event["headers"] = [*event["headers"], (b"set-cookie", value.encode())]
                await send(event)

            await fallback(scope, receive, decorate)
            return
        headers = {
            name.decode(): value.decode("latin-1")
            for name, value in scope["headers"]
            if name
            in {
                b"cookie",
                b"content-type",
                b"x-kapo-context",
                b"if-match",
                b"idempotency-key",
                b"x-correlation-id",
            }
        }
        payload = bytearray()
        limit = 4 * 1024 * 1024 if path == "/api/v1/me/profile/avatar" else 2 * 1024 * 1024
        while True:
            event = await receive()
            if event["type"] != "http.request":
                return
            payload.extend(event.get("body", b""))
            if len(payload) > limit:
                await _reject(send, 413, "PAYLOAD_TOO_LARGE")
                return
            if not event.get("more_body"):
                break
        try:
            query = scope.get("query_string", b"").decode("ascii")
            status, outgoing, body = await asyncio.to_thread(
                exchange,
                scope["method"],
                path + ("?" + query if query else ""),
                headers,
                bytes(payload),
            )
        except (OSError, ValueError, HTTPException):
            await _reject(send, 503, "IDENTITY_UNAVAILABLE")
            return
        browser_html = any(
            name == b"accept" and b"text/html" in value for name, value in scope["headers"]
        )
        destination = None
        if browser_html and path == "/api/v1/auth/google/start" and status == 503:
            purpose = parse_qs(query).get("purpose")
            page = "/link-google" if purpose == ["link"] else "/sign-in"
            destination = page + "?error=google-unavailable"
        elif browser_html and path == "/api/v1/auth/google/callback":
            destination = "/sign-in?error=google"
            if status == 200:
                response = json.loads(body)
                if response.get("status") == "ownership_link_required":
                    destination = "/sign-in?error=ownership"
                elif response.get("status") == "signed_in":
                    candidate = response.get("return_path", "/")
                    if (
                        candidate.startswith("/")
                        and not candidate.startswith("//")
                        and "\\" not in candidate
                    ):
                        destination = candidate
        if destination is not None:
            status, body = 303, b""
            outgoing = [(name, value) for name, value in outgoing if name != b"location"]
            outgoing.append((b"location", destination.encode()))
        await send({"type": "http.response.start", "status": status, "headers": outgoing})
        await send({"type": "http.response.body", "body": body})

    return GatewayAuth(
        dispatch,
        route_for=policy,
        resolve_session=resolve,
        origin=origin,
        signing_keys={
            "identity": key,
            "marketplace": marketplace_key,
            **({"moderation": moderation_key} if moderation_key is not None else {}),
            **({"ai-search": search_key} if search_key else {}),
            **({"notifications": notifications_key} if notifications_key else {}),
            **({"commerce": commerce_key} if commerce_key else {}),
            **({"messaging": messaging_key} if messaging_key else {}),
        },
        csrf_key=csrf_key,
    )
