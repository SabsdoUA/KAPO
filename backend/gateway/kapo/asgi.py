"""Same-origin static entry point; unavailable API routes fail explicitly."""

import asyncio
import mimetypes
import os
import re
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from typing import Any

from .middleware import GatewayAuth


async def _application(scope: dict[str, Any], receive: Any, send: Any) -> None:
    if scope["type"] == "lifespan":
        while True:
            event = await receive()
            if event["type"] == "lifespan.startup":
                await send({"type": "lifespan.startup.complete"})
            elif event["type"] == "lifespan.shutdown":
                await send({"type": "lifespan.shutdown.complete"})
                return
    if scope["type"] != "http":
        await send({"type": "websocket.close", "code": 1008})
        return
    path = scope.get("path", "/")
    method = scope.get("method", "GET")
    if os.environ.get("KAPO_SUPPLY_ENABLED") == "1":
        from .routes import listings

        if listings.UPLOAD.fullmatch(path):
            await listings.upload(scope, receive, send, os.environ["KAPO_PUBLIC_ORIGIN"])
            return
    if (
        os.environ.get("KAPO_ALPHA_CATALOG") == "1"
        and catalog_path(path)
        and method in ("GET", "HEAD")
    ):
        status, headers, body = await asyncio.to_thread(
            proxy_catalog, path, scope.get("query_string", b""), method
        )
    else:
        status, headers, body = static_response(path, method)
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})


def catalog_path(path: str) -> bool:
    return (
        path in {"/api/v1/listings", "/api/v1/categories", "/health/ready"}
        or bool(re.fullmatch(r"/api/v1/listings/[0-9a-fA-F-]{36}", path))
        or (
            os.environ.get("KAPO_SUPPLY_ENABLED") == "1"
            and bool(
                re.fullmatch(r"/api/v1/listings/[0-9a-fA-F-]{36}/images/[0-9a-fA-F-]{36}", path)
            )
        )
    )


def proxy_catalog(
    path: str, query: bytes, method: str
) -> tuple[int, list[tuple[bytes, bytes]], bytes]:
    conn = HTTPConnection(
        os.environ.get("GATEWAY_MARKETPLACE_HOST", "marketplace"),
        int(os.environ.get("GATEWAY_MARKETPLACE_PORT", "8000")),
        timeout=4,
    )
    try:
        conn.request(method, path + ("?" + query.decode("ascii") if query else ""))
        response = conn.getresponse()
        content_type = response.getheader("Content-Type", "application/json")
        return (
            response.status,
            [(b"content-type", content_type.encode("latin-1")), (b"cache-control", b"no-store")],
            response.read(),
        )
    except (OSError, HTTPException, ValueError):
        return 503, [(b"content-type", b"application/json")], b'{"code":"CATALOG_UNAVAILABLE"}'
    finally:
        conn.close()


def static_response(path: str, method: str) -> tuple[int, list[tuple[bytes, bytes]], bytes]:
    cache = b"no-store"
    status, content, mime = 404, b'{"code":"not_found"}', "application/json"
    if method not in ("GET", "HEAD"):
        status, content = 405, b'{"code":"method_not_allowed"}'
    elif path == "/health/live":
        status, content = 200, b'{"status":"ok","service":"gateway"}'
    elif path not in {"/api", "/internal", "/ops", "/integrations"} and not path.startswith(
        ("/api/", "/internal/", "/ops/", "/integrations/")
    ):
        root = Path(os.environ.get("FRONTEND_ROOT", "/app/frontend")).resolve()
        target = (root / path.lstrip("/")).resolve()
        if target.is_relative_to(root):
            if path == "/" or (not target.suffix and not target.is_file()):
                target = root / "index.html"
            if target.is_file():
                status, content = 200, target.read_bytes()
                mime = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
                # Only successful static files qualify. HTML and session/API responses
                # must always come from the current deployment and account.
                asset = target.relative_to(root).as_posix()
                if re.fullmatch(r"assets/[\w.-]+-[\w-]{8,}\.(js|css)", asset):
                    cache = b"public, max-age=31536000, immutable"
                elif re.fullmatch(r"alpha/[\w.-]+\.(svg|woff2|webp|jpeg|png)", asset):
                    cache = b"private, max-age=300"
    headers = [
        (b"content-type", mime.encode()),
        (b"content-length", str(len(content)).encode()),
        (b"x-content-type-options", b"nosniff"),
        (b"cache-control", cache),
        (
            b"content-security-policy",
            b"default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'; object-src 'none'",
        ),
    ]
    return status, headers, b"" if method == "HEAD" else content


application = GatewayAuth(_application)
identity_enabled = os.environ.get("KAPO_IDENTITY_ENABLED") == "1"
if identity_enabled or os.environ.get("AI_SEARCH_GATEWAY_KEY"):
    from .routes.identity import mount_identity

    application = mount_identity(
        _application,
        key=os.environ.get("IDENTITY_GATEWAY_KEY", ""),
        origin=os.environ["KAPO_PUBLIC_ORIGIN"],
        csrf_key=os.environ["IDENTITY_BROWSER_CSRF_KEY"],
        marketplace_key=os.environ.get("MARKETPLACE_GATEWAY_KEY", ""),
        moderation_key=os.environ["MODERATION_GATEWAY_KEY"]
        if os.environ.get("KAPO_SUPPLY_ENABLED") == "1"
        else None,
        search_key=os.environ.get("AI_SEARCH_GATEWAY_KEY"),
        search_host=os.environ.get("GATEWAY_AI_SEARCH_HOST", "ai-search"),
        search_port=int(os.environ.get("GATEWAY_AI_SEARCH_PORT", "8000")),
        identity_enabled=identity_enabled,
        notifications_key=os.environ.get("NOTIFICATIONS_GATEWAY_KEY"),
        commerce_key=os.environ.get("COMMERCE_GATEWAY_KEY"),
        messaging_key=os.environ.get("MESSAGING_GATEWAY_KEY"),
    )
