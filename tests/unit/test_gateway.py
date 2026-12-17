import importlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def request(path, monkeypatch, tmp_path, method="GET"):
    (tmp_path / "index.html").write_text("KAPO")
    monkeypatch.setenv("FRONTEND_ROOT", str(tmp_path))
    monkeypatch.syspath_prepend(str(ROOT / "backend/gateway"))
    module = importlib.import_module("kapo.asgi")
    events = []

    async def send(event):
        events.append(event)

    response = module.application({"type": "http", "path": path, "method": method}, None, send)
    # Static dispatch has no external I/O or event-loop dependency.
    with pytest.raises(StopIteration):
        response.send(None)
    return events


def test_health_and_static_entry(monkeypatch, tmp_path):
    assert request("/health/live", monkeypatch, tmp_path)[0]["status"] == 200
    assert request("/", monkeypatch, tmp_path)[1]["body"] == b"KAPO"


def test_reload_caches_only_static_assets(monkeypatch, tmp_path):
    def policy(path):
        response = request(path, monkeypatch, tmp_path)
        return dict(response[0]["headers"])[b"cache-control"]

    (tmp_path / "assets").mkdir()
    (tmp_path / "alpha").mkdir()
    (tmp_path / "assets/index-abC_12-3.js").write_text("app")
    (tmp_path / "alpha/icon.svg").write_text("<svg/>")
    assert policy("/assets/index-abC_12-3.js") == b"public, max-age=31536000, immutable"
    assert policy("/alpha/icon.svg") == b"private, max-age=300"
    for path in ("/", "/profile", "/api/v1/me", "/assets/missing-12345678.js"):
        assert policy(path) == b"no-store"


def test_api_cannot_fall_back_to_successful_html(monkeypatch, tmp_path):
    assert request("/api/accounts", monkeypatch, tmp_path)[0]["status"] == 404
    assert request("/api", monkeypatch, tmp_path)[0]["status"] == 404


def test_traversal_and_mutation_are_denied(monkeypatch, tmp_path):
    assert request("/../.env", monkeypatch, tmp_path)[0]["status"] == 404
    assert request("/", monkeypatch, tmp_path, "POST")[0]["status"] == 405


def test_head_has_no_body(monkeypatch, tmp_path):
    assert request("/", monkeypatch, tmp_path, "HEAD")[1]["body"] == b""


def test_order_routes_are_allowlisted_and_authenticated(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "backend/gateway"))
    routes = importlib.import_module("kapo.routes.commerce")
    order = "/api/v1/orders/" + "0" * 8 + "-0000-4000-8000-" + "0" * 12
    for path, audience in (
        ("/api/v1/checkout/" + order[-36:], "commerce"),
        (order + "/decision", "commerce"),
        (order + "/cancel", "commerce"),
        (order + "/shipment/label", "commerce"),
        ("/api/v1/delivery-points", "commerce"),
        ("/api/v1/cart", "commerce"),
        (order + "/receipt", "commerce"),
        (order + "/disputes", "commerce"),
        ("/api/v1/ops/disputes/" + order[-36:] + "/resolution", "commerce"),
        ("/api/v1/checkout/attempts", "commerce"),
        ("/api/v1/checkout/attempts/" + order[-36:], "commerce"),
        ("/api/v1/cart/items/" + order[-36:] + "/delivery", "commerce"),
        ("/api/v1/conversations/" + order[-36:] + "/read", "messaging"),
        ("/api/v1/conversations/" + order[-36:] + "/attachments", "messaging"),
        ("/api/v1/conversations/" + order[-36:] + "/attachments/" + order[-36:], "messaging"),
        ("/api/v1/conversations/system/messages", "messaging"),
        ("/api/v1/conversations/system/read", "messaging"),
        ("/api/v1/order-items/" + order[-36:] + "/reviews", "commerce"),
        ("/api/v1/profiles/" + order[-36:] + "/review-options", "commerce"),
        ("/api/v1/profiles/" + order[-36:] + "/pickup-reviews", "commerce"),
        ("/api/v1/conversations/" + order[-36:] + "/preferences", "messaging"),
    ):
        policy = routes.route_for(path, commerce_enabled=True, messaging_enabled=True)
        assert policy is not None and policy.audience == audience and policy.authenticated
    reviews = "/api/v1/profiles/" + order[-36:] + "/reviews"
    public = routes.route_for(reviews, commerce_enabled=True, messaging_enabled=True)
    assert public is not None and public.audience == "commerce" and not public.authenticated
    assert routes.route_for(reviews, commerce_enabled=False, messaging_enabled=True) is None
    for path in (
        order + "/shipment/../decision",
        "/api/v1/orders/1",
        "/internal/v1/orders",
        "/api/v1/conversations/system/attachments",
        "/api/v1/conversations/" + order[-36:] + "/attachments/x",
    ):
        assert routes.route_for(path, commerce_enabled=True, messaging_enabled=True) is None
    assert routes.route_for(order, commerce_enabled=False, messaging_enabled=True) is None


def _asgi(module, call, scope, body=b""):
    import asyncio

    sent = []

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(event):
        sent.append(event)

    asyncio.run(call(scope, receive, send))
    return sent


def test_photo_upload_and_chat_downloads_pass_through(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "backend/gateway"))
    listings = importlib.import_module("kapo.routes.listings")
    middleware = importlib.import_module("kapo.middleware")
    calls = []

    def exchange(host, port, method, target, headers, payload, limit, timeout=10):
        calls.append((host, method, target, limit))
        if host == "object-storage":
            return 200, "application/xml", b"", {}
        return (
            200,
            "application/pdf",
            b"%PDF-1.4",
            {"Content-Disposition": "attachment", "Cache-Control": "private, max-age=86400"},
        )

    monkeypatch.setattr(listings, "_exchange", exchange)
    photo = b"\xff\xd8\xff" + b"0" * 61
    sent = _asgi(
        listings,
        lambda scope, receive, send: listings.upload(scope, receive, send, "http://localhost:8080"),
        {
            "type": "http",
            "method": "PUT",
            "path": "/kapo-originals/drafts/x/y",
            "query_string": b"X-Amz-Signature=abc",
            "headers": [
                (b"host", b"localhost:8080"),
                (b"content-type", b"image/jpeg"),
                (b"content-length", str(len(photo)).encode()),
                (b"x-amz-checksum-sha256", b"A" * 43 + b"="),
            ],
        },
        photo,
    )
    assert sent[0]["status"] == 204 and calls[-1][0] == "object-storage"

    chat = "/api/v1/conversations/" + "0" * 8 + "-0000-4000-8000-" + "0" * 12
    sent = _asgi(
        listings,
        lambda scope, receive, send: listings.dispatch(
            scope, receive, send, middleware.RoutePolicy("messaging", authenticated=True)
        ),
        {
            "type": "http",
            "method": "GET",
            "path": chat + "/attachments/" + "1" * 8 + "-0000-4000-8000-" + "0" * 12,
            "query_string": b"",
            "headers": [],
        },
    )
    headers = dict(sent[0]["headers"])
    assert sent[0]["status"] == 200 and headers[b"content-disposition"] == b"attachment"
    assert headers[b"cache-control"] == b"private, max-age=86400"
    assert headers[b"x-content-type-options"] == b"nosniff"
    assert calls[-1][3] > 10 * 1024 * 1024


@pytest.mark.parametrize(
    "error,status,code",
    [
        (TimeoutError, 504, b"SEARCH_TIMEOUT"),
        (ConnectionError, 503, b"SEARCH_UNAVAILABLE"),
    ],
)
def test_search_gateway_distinguishes_timeout_from_unavailable(monkeypatch, error, status, code):
    monkeypatch.syspath_prepend(str(ROOT / "backend/gateway"))
    search = importlib.import_module("kapo.routes.search")

    def exchange(*args, **kwargs):
        raise error

    async def inline_exchange(call, *args, **kwargs):
        return call(*args, **kwargs)

    monkeypatch.setattr(search.asyncio, "to_thread", inline_exchange)
    result = []

    async def receive():
        return {"type": "http.request", "body": b'{"locale":"en"}'}

    async def send(event):
        result.append(event)

    request = search.dispatch(
        {"method": "POST", "path": "/api/v1/search/sessions", "query_string": b"", "headers": []},
        receive,
        send,
        exchange,
        "ai-search",
        8000,
    )
    with pytest.raises(StopIteration):
        request.send(None)

    assert result[0]["status"] == status
    assert code in result[1]["body"]


@pytest.mark.parametrize("permission", [200, 403, 404])
def test_translation_requires_conversation_access(monkeypatch, permission):
    import asyncio
    from uuid import uuid4

    monkeypatch.syspath_prepend(str(ROOT / "backend/gateway"))
    search = importlib.import_module("kapo.routes.search")
    actor = uuid4()
    key = "test-search-translation-key-00000001"
    messaging = "test-messaging-translation-key-000001"
    token = search.sign_context(key=key, issuer="gateway", audience="ai-search", actor=actor)
    path = f"/api/v1/conversations/{uuid4()}/assist"
    assert search.route_for(path).authenticated
    calls = []
    result = []

    def exchange(method, target, headers, body, *, host, **kwargs):
        calls.append(host)
        assert method == "POST" and target == path
        if host == "messaging":
            assert body == b""
            ctx = search.verify_context(
                headers["X-Kapo-Context"], key=messaging, issuer="gateway", audience=host
            )
            assert ctx.actor == actor
            return permission, [], b""
        assert body == b'{"draft":"hello"}'
        return 200, [], b'{"suggestion":"Dobry den"}'

    async def receive():
        return {"type": "http.request", "body": b'{"draft":"hello"}'}

    async def send(event):
        result.append(event)

    asyncio.run(
        search.dispatch(
            {"method": "POST", "path": path, "headers": [(b"x-kapo-context", token.encode())]},
            receive,
            send,
            exchange,
            "ai-search",
            8000,
            search_key=key,
            messaging_key=messaging,
        )
    )
    assert calls == (["messaging", "ai-search"] if permission == 200 else ["messaging"])
    assert result[0]["status"] == permission
