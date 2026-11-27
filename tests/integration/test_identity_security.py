"""Use the real Django Identity application through a live loopback HTTP server."""

from test_identity_models import run_identity_probe


def test_gateway_identity_session_resolution_over_http(tmp_path):
    run_identity_probe(
        """
import asyncio
import json
import sys
from datetime import timedelta
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread
from unittest.mock import patch
from wsgiref.simple_server import WSGIRequestHandler, make_server

from django.core.wsgi import get_wsgi_application
from django.test import override_settings
from django.utils import timezone
from kapo.accounts import new_session, revoke_session
from kapo.models import Session, User
from kapo_support.auth import SESSION_COOKIE

sys.path.insert(0, str(Path("backend").resolve()))
from gateway.kapo.routes import identity as gateway

key = "isolated-gateway-signing-key-for-http"
csrf = "isolated-browser-csrf-key-for-gateway"
user = User.objects.create(email="boundary@kapo.invalid", email_verified_at=timezone.now())
good = new_session(user).token
revoked = new_session(user).token
revoke_session(revoked)
expired = new_session(user).token
latest = Session.objects.order_by("-created_at").first()
now = timezone.now()
Session.objects.filter(pk=latest.pk).update(
    created_at=now - timedelta(days=2), expires_at=now - timedelta(days=1)
)

class Silent(WSGIRequestHandler):
    def log_message(self, *args):
        pass

async def public(scope, receive, send):
    await send({"type": "http.response.start", "status": 200, "headers": []})

async def request(app, route, token=""):
    messages = []
    headers = [(b"cookie", f"{SESSION_COOKIE}={token}".encode())] if token else []
    async def receive():
        return {"type": "http.request", "body": b""}
    async def send(message):
        messages.append(message)
    await app({
        "type": "http", "path": route, "method": "GET", "headers": headers,
        "client": ("127.0.0.1", 3210),
    }, receive, send)
    return messages

with override_settings(
    ROOT_URLCONF="kapo.urls", ALLOWED_HOSTS=["127.0.0.1"],
    IDENTITY_CALLER_KEYS={"gateway": key}, IDENTITY_BROWSER_CSRF_KEY=csrf,
):
    with make_server("127.0.0.1", 0, get_wsgi_application(), handler_class=Silent) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        port = server.server_port
        app = gateway.mount_identity(
            public, key=key, origin="https://kapo.invalid", csrf_key=csrf, marketplace_key=key
        )
        def local_connection(_host, _port, *, timeout):
            return HTTPConnection("127.0.0.1", port, timeout=timeout)
        try:
            with patch.object(gateway, "HTTPConnection", local_connection):
                result = asyncio.run(request(app, "/api/v1/me", good))
                assert result[0]["status"] == 200
                assert json.loads(result[1]["body"])["id"] == str(user.pk)
                for token in ("", revoked, expired):
                    assert asyncio.run(request(app, "/api/v1/me", token))[0]["status"] == 401
                assert asyncio.run(request(app, "/api/v1/listings", revoked))[0]["status"] == 200
        finally:
            server.shutdown()
            worker.join(timeout=5)
    with patch.object(gateway, "HTTPConnection", local_connection):
        assert asyncio.run(request(app, "/api/v1/me", good))[0]["status"] == 503
""",
        tmp_path,
    )
