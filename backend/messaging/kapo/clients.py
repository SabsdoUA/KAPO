"""Signed private calls from Messaging to the listing and account owners."""

import json
from http.client import HTTPConnection, HTTPException
from uuid import UUID

from django.conf import settings
from kapo_support.auth import sign_context
from kapo_support.http import ApiProblem


class Unavailable(Exception):
    pass


def _call(host, audience, key, method, path, payload=None, *, timeout=5):
    connection = HTTPConnection(host, 8000, timeout=timeout)
    try:
        token = sign_context(key=key, issuer="messaging", audience=audience)
        connection.request(
            method,
            path,
            body=None if payload is None else json.dumps(payload),
            headers={"Content-Type": "application/json", "X-Kapo-Context": token},
        )
        response = connection.getresponse()
        raw = response.read(256 * 1024)
        body = json.loads(raw) if raw else {}
        if not isinstance(body, dict):
            raise ValueError
        return response.status, body
    except (OSError, HTTPException, ValueError) as error:
        raise Unavailable(type(error).__name__) from None
    finally:
        connection.close()


def listing_snapshot(listing_id: UUID) -> dict:
    """The listing's seller, title, cover and availability from Marketplace."""
    if not settings.MARKETPLACE_MESSAGING_KEY:
        raise ApiProblem(
            503, "MARKETPLACE_UNAVAILABLE", "Listings are unavailable.", retryable=True
        )
    try:
        status, body = _call(
            settings.MESSAGING_MARKETPLACE_HOST,
            "marketplace",
            settings.MARKETPLACE_MESSAGING_KEY,
            "GET",
            f"/internal/v1/messaging/listings/{listing_id}",
        )
    except Unavailable:
        status, body = 503, {}
    if status == 404:
        raise ApiProblem(404, "LISTING_NOT_FOUND", "This listing is unavailable.")
    try:
        if status != 200:
            raise ValueError
        UUID(str(body["seller_id"]))
    except (KeyError, ValueError):
        raise ApiProblem(
            503, "MARKETPLACE_UNAVAILABLE", "Listings are unavailable.", retryable=True
        ) from None
    return body


def display_names(*user_ids: UUID) -> dict[str, str]:
    """Public handles only; an outage leaves the stored names in place."""
    if not settings.MESSAGING_IDENTITY_KEY:
        return {}
    try:
        status, body = _call(
            settings.MESSAGING_IDENTITY_HOST,
            "identity",
            settings.MESSAGING_IDENTITY_KEY,
            "POST",
            "/internal/v1/identity/display-names",
            {"user_ids": [str(value) for value in user_ids]},
            timeout=3,
        )
    except Unavailable:
        return {}
    names = body.get("names") if status == 200 else None
    return {k: v for k, v in (names or {}).items() if isinstance(v, str)}
