"""Allowlisted browser transport for the local supply profile."""

import asyncio
import re
from http.client import HTTPConnection, HTTPException
from urllib.parse import urlsplit

from ..middleware import RoutePolicy, _reject

ID = r"[0-9a-fA-F-]{36}"
FAVORITES = re.compile(rf"/api/v1/favorites(?:/{ID})?")
MARKETPLACE = re.compile(
    rf"/api/v1/(?:listing-drafts(?:/assist|/{ID}(?:/(?:submit|assist|images(?:/{ID}(?:/complete|/preview)?)?))?)?"
    rf"|me/listings(?:/dashboard|/{ID}(?:/status)?)?|listings/{ID}/withdraw(?:als/{ID})?"
    rf"|ops/moderation/revisions/{ID}/images/{ID})"
)
# Guests may also report a listing view; Marketplace counts one per visitor a day.
LISTING_VIEWS = re.compile(rf"/api/v1/listings/{ID}/views")
MODERATION = re.compile(
    rf"/api/v1/(?:moderation/cases/{ID}|ops/moderation/cases(?:/{ID}/decisions)?)"
)
UPLOAD = re.compile(rf"/kapo-originals/drafts/{ID}/{ID}")
REQUEST_HEADERS = {
    b"accept-language",
    b"content-type",
    b"if-match",
    b"idempotency-key",
    b"x-kapo-context",
}
PHOTO_LIMIT = 10 * 1024 * 1024
# Response headers a download needs; JSON responses carry none of them.
DOWNLOAD_HEADERS = ("Content-Disposition", "Content-Security-Policy", "Cache-Control")


def route_for(path, *, supply_enabled):
    if FAVORITES.fullmatch(path) or (supply_enabled and MARKETPLACE.fullmatch(path)):
        return RoutePolicy("marketplace", authenticated=True)
    if supply_enabled and LISTING_VIEWS.fullmatch(path):
        return RoutePolicy("marketplace", guest_csrf=True)
    if supply_enabled and MODERATION.fullmatch(path):
        return RoutePolicy("moderation", authenticated=True)
    return None


def _target(scope):
    query = scope.get("query_string", b"")
    if len(query) > 4096:
        raise ValueError("Oversized query")
    return scope["path"] + ("?" + query.decode("ascii") if query else "")


async def _body(receive, limit):
    result = bytearray()
    while True:
        event = await receive()
        if event["type"] != "http.request":
            raise ValueError("Incomplete request")
        result.extend(event.get("body", b""))
        if len(result) > limit:
            raise OverflowError
        if not event.get("more_body"):
            return bytes(result)


def _exchange(host, port, method, target, headers, payload, limit, timeout=10):
    connection = HTTPConnection(host, port, timeout=timeout)
    try:
        connection.request(method, target, body=payload, headers=headers)
        response = connection.getresponse()
        data = response.read(limit + 1)
        if len(data) > limit:
            raise ValueError("Upstream response exceeds the limit")
        content_type = response.getheader("Content-Type", "application/json")
        extra = {
            name: response.getheader(name)
            for name in DOWNLOAD_HEADERS
            if response.getheader(name) is not None
        }
        return response.status, content_type, data, extra
    finally:
        connection.close()


def _limits(route, path, method):
    """Request and response byte limits for one route."""
    from .commerce import ATTACHMENT_FILE, ATTACHMENT_LIMIT, ATTACHMENT_UPLOAD

    if route.audience == "messaging":
        upload = method == "POST" and ATTACHMENT_UPLOAD.fullmatch(path)
        download = method == "GET" and ATTACHMENT_FILE.fullmatch(path)
        return (
            ATTACHMENT_LIMIT if upload else 65536,
            ATTACHMENT_LIMIT if download else 1024 * 1024,
        )
    photo = path.endswith("/preview") or "/revisions/" in path
    return 65536, PHOTO_LIMIT if photo else 1024 * 1024


def _timeout(route, scope, request_limit):
    if scope["path"].endswith("/assist"):
        return 28
    if route.audience == "messaging" and scope["method"] == "POST":
        # Sending waits for Moderation's verdict (Messaging allows it 10 seconds).
        if scope["path"].endswith("/messages"):
            return 15
    return 30 if request_limit > 65536 else 10


async def dispatch(scope, receive, send, route):
    request_limit, response_limit = _limits(route, scope["path"], scope["method"])
    try:
        payload = await _body(receive, request_limit)
        headers = {
            key.decode("ascii"): value.decode("latin-1")
            for key, value in scope["headers"]
            if key in REQUEST_HEADERS
        }
        status, content_type, data, extra = await asyncio.to_thread(
            _exchange,
            route.audience,
            8000,
            scope["method"],
            _target(scope),
            headers,
            payload or None,
            response_limit,
            _timeout(route, scope, request_limit),
        )
    except OverflowError:
        await _reject(send, 413, "PAYLOAD_TOO_LARGE")
        return
    except (OSError, HTTPException, ValueError):
        await _reject(send, 503, "SUPPLY_UNAVAILABLE")
        return
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", content_type.encode("latin-1")),
                (b"cache-control", extra.pop("Cache-Control", "no-store").encode("latin-1")),
                (b"x-content-type-options", b"nosniff"),
                *(
                    (name.lower().encode("ascii"), value.encode("latin-1"))
                    for name, value in extra.items()
                ),
            ],
        }
    )
    await send({"type": "http.response.body", "body": data})


async def upload(scope, receive, send, origin):
    """Pass a bounded signed PUT to S3 with the exact origin, URI and upload headers."""
    if scope["method"] != "PUT" or not scope.get("query_string"):
        await _reject(send, 404, "NOT_FOUND")
        return
    expected = urlsplit(origin).netloc
    names = {b"host", b"content-type", b"content-length", b"x-amz-checksum-sha256"}
    raw = [(k, v) for k, v in scope["headers"] if k in names]
    if len(raw) != len(names) or {k for k, _ in raw} != names:
        await _reject(send, 400, "INVALID_UPLOAD")
        return
    headers = {k.decode("ascii"): v.decode("latin-1") for k, v in raw}
    try:
        length = int(headers["content-length"])
        if (
            headers["host"] != expected
            or not 0 < length <= PHOTO_LIMIT
            or headers["content-type"] not in {"image/jpeg", "image/png", "image/webp"}
            or not re.fullmatch(r"[A-Za-z0-9+/]{43}=", headers["x-amz-checksum-sha256"])
            or len(headers["content-length"]) > 8
        ):
            raise ValueError("Invalid upload metadata")
        data = await _body(receive, length)
        if len(data) != length:
            raise ValueError("Incomplete upload")
        status, *_ = await asyncio.to_thread(
            _exchange, "object-storage", 8333, "PUT", _target(scope), headers, data, 65536
        )
    except OverflowError:
        await _reject(send, 413, "PAYLOAD_TOO_LARGE")
        return
    except ValueError:
        await _reject(send, 400, "INVALID_UPLOAD")
        return
    except (OSError, HTTPException):
        await _reject(send, 503, "OBJECT_STORAGE_UNAVAILABLE")
        return
    if status not in {200, 201, 204}:
        await _reject(send, status if status in {400, 403, 409} else 503, "UPLOAD_REJECTED")
        return
    await send(
        {"type": "http.response.start", "status": 204, "headers": [(b"cache-control", b"no-store")]}
    )
    await send({"type": "http.response.body", "body": b""})
