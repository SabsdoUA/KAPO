"""Browser transport for explicitly registered catalog AI operations."""

import asyncio
import re
from http.client import HTTPException

from ..middleware import RoutePolicy, _reject
from .listings import ID, _body, _target

ROUTE = re.compile(rf"/api/v1/search/(?:sessions(?:/{ID}/(?:turns|review))?|comparisons)")
TURN = re.compile(rf"/api/v1/search/sessions/{ID}/turns")
# A review waits for the local model like a turn does.
MODEL_WAIT = re.compile(rf"/api/v1/search/sessions/{ID}/(?:turns|review)")
SAVED = re.compile(rf"/api/v1/saved-searches(?:/{ID})?")
HISTORY = re.compile(rf"/api/v1/search/history(?:/{ID})?")
NOTIFICATIONS = re.compile(rf"/api/v1/(?:notifications(?:/{ID}/read)?|me/notification-preferences)")
GUEST_COOKIE = re.compile(r"(?:^|;\s*)__Host-kapo_search_guest=([A-Za-z0-9_:-]{1,200})(?=;|$)")


def route_for(path):
    if path == "/api/v1/search/models" or SAVED.fullmatch(path) or HISTORY.fullmatch(path):
        return RoutePolicy("ai-search", authenticated=True)
    if ROUTE.fullmatch(path):
        return RoutePolicy("ai-search", forward_cookies=True, guest_csrf=True)
    return None


async def dispatch(scope, receive, send, exchange, host, port):
    if ROUTE.fullmatch(scope["path"]) and (scope["method"] != "POST" or scope.get("query_string")):
        await _reject(send, 405, "METHOD_NOT_ALLOWED")
        return
    try:
        headers = {
            key.decode("ascii"): value.decode("latin-1")
            for key, value in scope["headers"]
            if key
            in {
                b"accept-language",
                b"content-type",
                b"if-match",
                b"idempotency-key",
                b"x-kapo-context",
            }
        }
        photo_turn = TURN.fullmatch(scope["path"]) and (
            headers.get("content-type", "").partition(";")[0].strip().lower()
            == "multipart/form-data"
        )
        payload = await _body(receive, 3 * 4 * 1024 * 1024 + 65536 if photo_turn else 65536)
        guests = [
            match
            for key, value in scope["headers"]
            if key == b"cookie"
            for match in GUEST_COOKIE.findall(value.decode("latin-1"))
        ]
        if len(guests) == 1:
            headers["Cookie"] = "__Host-kapo_search_guest=" + guests[0]
        status, response_headers, data = await asyncio.to_thread(
            exchange,
            scope["method"],
            _target(scope),
            headers,
            payload,
            host=host,
            port=port,
            timeout=175 if photo_turn else 115 if MODEL_WAIT.fullmatch(scope["path"]) else 25,
        )
    except OverflowError:
        await _reject(send, 413, "PAYLOAD_TOO_LARGE")
        return
    except TimeoutError:
        # The search service did not answer in time; the client says so and
        # offers a retry instead of reporting an outage.
        await _reject(send, 504, "SEARCH_TIMEOUT")
        return
    except (OSError, HTTPException, ValueError):
        await _reject(send, 503, "SEARCH_UNAVAILABLE")
        return
    await send({"type": "http.response.start", "status": status, "headers": response_headers})
    await send({"type": "http.response.body", "body": data})
