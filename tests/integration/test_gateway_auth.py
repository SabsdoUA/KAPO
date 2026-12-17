"""Exercise the ASGI gateway boundary with a stubbed Identity authority."""

import importlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from uuid import UUID

import pytest

ACTOR = UUID("48028317-7058-4357-bf39-fbee461fe54f")
KEY = "fixture-signed-context-key-for-marketplace"
CSRF_KEY = "fixture-gateway-csrf-key-separate-from-context"
ORIGIN = "https://kapo.test"
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def gateway(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "backend/gateway"))
    return importlib.import_module("kapo.middleware")


def request(app, path="/api/v1/private", method="GET", headers=()):
    messages = []

    async def send(message):
        messages.append(message)

    async def receive():
        return {"type": "http.request", "body": b""}

    scope = {"type": "http", "path": path, "method": method, "headers": list(headers)}
    coroutine = app(scope, receive, send)
    with pytest.raises(StopIteration):
        coroutine.send(None)
    return messages[0]["status"]


def make_gateway(gateway, resolver):
    from kapo_support.auth import verify_context

    forwarded = []

    async def route(scope, receive, send):
        headers = dict(scope["headers"])
        forwarded.append(headers)
        if scope["path"] == "/api/v1/private":
            assert (
                verify_context(
                    headers[b"x-kapo-context"].decode(),
                    key=KEY,
                    issuer="gateway",
                    audience="marketplace",
                ).actor
                == ACTOR
            )
        await send({"type": "http.response.start", "status": 200, "headers": []})

    return gateway.GatewayAuth(
        route,
        policies={
            "/api/v1/private": gateway.RoutePolicy("marketplace", authenticated=True),
            "/api/v1/catalog": gateway.RoutePolicy("marketplace"),
            "/api/v1/auth/login": gateway.RoutePolicy("marketplace", guest_csrf=True),
        },
        resolve_session=resolver,
        origin=ORIGIN,
        signing_keys={"marketplace": KEY},
        csrf_key=CSRF_KEY,
    ), forwarded


def test_public_anonymous_and_client_headers_removed(gateway):
    async def resolve(_):
        pytest.fail("Public anonymous request must not contact Identity")

    app, forwarded = make_gateway(gateway, resolve)
    assert (
        request(
            app,
            path="/api/v1/catalog",
            headers=[(b"x-kapo-context", b"untrusted"), (b"X-Kapo-Role", b"staff")],
        )
        == 200
    )
    assert b"x-kapo-context" in forwarded[0]  # Gateway sends its own service context.
    assert forwarded[0][b"x-kapo-context"] != b"untrusted"
    assert b"x-kapo-role" not in forwarded[0]


@pytest.mark.parametrize("state,expected", [("invalid", 401), ("unavailable", 503)])
def test_protected_route_fails_closed(gateway, state, expected):
    from kapo_support.auth import SESSION_COOKIE, SessionResolution, SessionState

    async def resolve(_):
        return SessionResolution(SessionState(state))

    app, forwarded = make_gateway(gateway, resolve)
    assert request(app) == 401
    assert request(app, headers=[(b"cookie", f"{SESSION_COOKIE}=opaque".encode())]) == expected
    assert not forwarded


def test_invalid_session_can_sign_in_again_with_bound_csrf(gateway):
    from kapo_support.auth import (
        CSRF_COOKIE,
        SESSION_COOKIE,
        SessionResolution,
        SessionState,
        csrf_token,
    )

    async def resolve(_):
        return SessionResolution(SessionState.INVALID)

    app, forwarded = make_gateway(gateway, resolve)
    token = csrf_token("expired", key=CSRF_KEY)
    headers = [
        (b"cookie", f"{SESSION_COOKIE}=expired; {CSRF_COOKIE}={token}".encode()),
        (b"x-csrf-token", token.encode()),
        (b"origin", ORIGIN.encode()),
    ]
    path = "/api/v1/auth/login"
    assert request(app, method="POST", headers=headers) == 401
    assert request(app, path, "POST", headers[:-1]) == 403
    assert request(app, path, "POST", headers[::2]) == 403
    assert request(app, path, "POST", headers) == 200
    assert len(forwarded) == 1


def test_valid_session_csrf_and_protected_dispatch(gateway):
    from kapo_support.auth import (
        CSRF_COOKIE,
        SESSION_COOKIE,
        SessionResolution,
        SessionState,
        csrf_token,
    )

    async def resolve(session):
        assert session == "opaque"
        return SessionResolution(SessionState.AUTHENTICATED, ACTOR)

    app, forwarded = make_gateway(gateway, resolve)
    token = csrf_token("opaque", key=CSRF_KEY)
    cookie = f"{SESSION_COOKIE}=opaque; {CSRF_COOKIE}={token}".encode()
    headers = [(b"cookie", cookie), (b"origin", ORIGIN.encode())]
    assert request(app, headers=headers) == 200
    assert request(app, method="POST", headers=headers) == 403
    assert (
        request(
            app,
            method="POST",
            headers=[
                (b"cookie", cookie),
                (b"origin", b"https://different.test"),
                (b"x-csrf-token", token.encode()),
            ],
        )
        == 403
    )
    assert (
        request(
            app,
            method="POST",
            headers=[
                *headers,
                (b"x-csrf-token", csrf_token("other", key=CSRF_KEY).encode()),
            ],
        )
        == 403
    )
    assert request(app, method="POST", headers=[*headers, (b"x-csrf-token", token.encode())]) == 200
    assert all(b"cookie" not in sent for sent in forwarded)


def test_signed_context_is_bound_to_receiver_and_expires():
    from kapo_support.auth import InvalidContext, sign_context, verify_context

    token = sign_context(key=KEY, issuer="gateway", audience="marketplace", actor=ACTOR, now=100)
    assert (
        verify_context(token, key=KEY, issuer="gateway", audience="marketplace", now=101).actor
        == ACTOR
    )
    for override in [
        {"audience": "commerce"},
        {"issuer": "identity"},
        {"now": 131},
        {"key": "wrong-fixture-key-material-xxxxxxxxxx"},
        {"now": 99},
    ]:
        options = {"key": KEY, "issuer": "gateway", "audience": "marketplace", "now": 101}
        with pytest.raises(InvalidContext):
            verify_context(token, **(options | override))


def test_reserved_internal_paths_never_dispatch(gateway):
    async def resolve(_session):
        pytest.fail("Internal URL must not resolve a browser session")

    app, forwarded = make_gateway(gateway, resolve)
    assert request(app, path="/internal/v1/identity/authorize") == 404
    assert not forwarded


def test_browser_cookie_security_flags():
    from http.cookies import SimpleCookie

    from kapo_support.auth import CSRF_COOKIE, SESSION_COOKIE, browser_cookie

    for name in (SESSION_COOKIE, CSRF_COOKIE):
        jar = SimpleCookie(browser_cookie(name, "opaque", max_age=30))
        assert jar[name]["secure"]
        assert jar[name]["path"] == "/"
        assert jar[name]["samesite"] == "Lax"
        assert not jar[name]["domain"]
        assert bool(jar[name]["httponly"]) == (name == SESSION_COOKIE)


def test_identity_transport_signs_and_routes_guest_and_resolved_actor(gateway, monkeypatch):
    from kapo_support.auth import CSRF_COOKIE, SESSION_COOKIE, verify_context

    adapter = importlib.import_module("kapo.routes.identity")
    calls = []

    def exchange(method, path, headers, body):
        token = verify_context(
            headers.get("x-kapo-context") or headers["X-Kapo-Context"],
            issuer="gateway",
            audience="identity",
            key=KEY,
        )
        calls.append((path, token.actor, body))
        if path == "/internal/v1/identity/resolve-session":
            return 200, [], json.dumps({"state": "authenticated", "actor": str(ACTOR)}).encode()
        return 200, [], b"{}"

    async def inline(operation, *args):
        return operation(*args)

    async def fallback(scope, receive, send):
        pytest.fail("Recognized Identity routes should not fall back")

    monkeypatch.setattr(adapter, "exchange", exchange)
    monkeypatch.setattr(adapter.asyncio, "to_thread", inline)
    app = adapter.mount_identity(
        fallback, key=KEY, csrf_key=CSRF_KEY, origin=ORIGIN, marketplace_key=KEY
    )
    token = "a" * 43
    assert (
        request(
            app,
            path="/api/v1/auth/register",
            method="POST",
            headers=[
                (b"cookie", f"{CSRF_COOKIE}={token}".encode()),
                (b"origin", ORIGIN.encode()),
                (b"x-csrf-token", token.encode()),
            ],
        )
        == 200
    )
    assert calls[-1][0:2] == ("/api/v1/auth/register", None)
    assert (
        request(app, path="/api/v1/me", headers=[(b"cookie", f"{SESSION_COOKIE}=opaque".encode())])
        == 200
    )
    assert calls[-1][0:2] == ("/api/v1/me", ACTOR)


@pytest.mark.parametrize("owner", ["identity", "marketplace", "moderation"])
def test_gateway_routes_cover_owner_api(gateway, monkeypatch, owner):
    # Each Django service has its own kapo package, so load its URLConf in isolation.
    config = """
import django
import json
from django.conf import settings
settings.configure(SECRET_KEY="route-test", INSTALLED_APPS=["kapo", "kapo_support"])
django.setup()
from kapo.urls import urlpatterns
print(json.dumps([str(rule.pattern) for rule in urlpatterns]))
"""
    result = subprocess.run(
        [sys.executable, "-c", config],
        env={
            **os.environ,
            "PYTHONPATH": os.pathsep.join(
                map(str, [ROOT / "backend" / owner, ROOT / "packages/service-support"])
            ),
        },
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode == 0, result.stderr
    identity = importlib.import_module("kapo.routes.identity")
    listings = importlib.import_module("kapo.routes.listings")
    application = importlib.import_module("kapo.asgi")
    monkeypatch.setenv("KAPO_SUPPLY_ENABLED", "1")
    for pattern in json.loads(result.stdout):
        path = "/" + re.sub(r"<uuid:[^>]+>", str(ACTOR), pattern)
        identity_route = identity.route_for(path)
        supply_route = listings.route_for(path, supply_enabled=True)
        if path.startswith("/internal/"):
            assert not (identity_route or supply_route or application.catalog_path(path)), path
        if not path.startswith("/api/v1/"):
            continue
        policy = identity_route or supply_route
        if owner == "marketplace" and application.catalog_path(path):
            assert policy is None, path
            continue
        assert policy is not None and policy.audience == owner, path
        if listings.LISTING_VIEWS.fullmatch(path):
            # Guests may report a listing view; the route still requires CSRF and origin.
            assert not policy.authenticated and policy.guest_csrf, path
        elif owner in {"marketplace", "moderation"} or path.startswith("/api/v1/me"):
            assert policy.authenticated, path
        if supply_route:
            identity_only = listings.route_for(path, supply_enabled=False)
            assert bool(identity_only) == path.startswith("/api/v1/favorites"), path
