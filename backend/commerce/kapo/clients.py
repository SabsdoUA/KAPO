"""Signed private calls from Commerce to the owners it depends on."""

import json
from http.client import HTTPConnection, HTTPException
from uuid import UUID

from django.conf import settings
from kapo_support.auth import sign_context
from kapo_support.http import ApiProblem


class Unavailable(Exception):
    pass


def call(host, audience, key, method, path, payload=None, *, timeout=5):
    connection = HTTPConnection(host, 8000, timeout=timeout)
    try:
        token = sign_context(key=key, issuer="commerce", audience=audience)
        connection.request(
            method,
            path,
            body=None if payload is None else json.dumps(payload),
            headers={"Content-Type": "application/json", "X-Kapo-Context": token},
        )
        response = connection.getresponse()
        raw = response.read(1024 * 1024)
        body = json.loads(raw) if raw else {}
        if not isinstance(body, dict):
            raise ValueError
        return response.status, body
    except (OSError, HTTPException, ValueError) as error:
        raise Unavailable(type(error).__name__) from None
    finally:
        connection.close()


def marketplace(method, path, payload=None):
    return call(
        settings.COMMERCE_MARKETPLACE_HOST,
        "marketplace",
        settings.MARKETPLACE_COMMERCE_KEY,
        method,
        path,
        payload,
    )


def listing_snapshot(listing_id: UUID) -> dict:
    try:
        status, body = marketplace("GET", f"/internal/v1/commerce/listings/{listing_id}")
    except Unavailable:
        raise ApiProblem(
            503, "MARKETPLACE_UNAVAILABLE", "Listings are unavailable.", retryable=True
        ) from None
    if status == 404:
        raise ApiProblem(404, "LISTING_NOT_FOUND", "This listing is unavailable.")
    if status != 200:
        raise ApiProblem(
            503, "MARKETPLACE_UNAVAILABLE", "Listings are unavailable.", retryable=True
        )
    return body


def display_names(*user_ids: UUID) -> dict[str, str]:
    if not settings.COMMERCE_IDENTITY_KEY:
        return {}
    try:
        status, body = call(
            settings.COMMERCE_IDENTITY_HOST,
            "identity",
            settings.COMMERCE_IDENTITY_KEY,
            "POST",
            "/internal/v1/identity/display-names",
            {"user_ids": [str(value) for value in user_ids]},
            timeout=3,
        )
    except Unavailable:
        return {}
    names = body.get("names") if status == 200 else None
    return {k: v for k, v in (names or {}).items() if isinstance(v, str)}


def post_system_message(payload: dict) -> bool:
    try:
        status, _ = call(
            settings.COMMERCE_MESSAGING_HOST,
            "messaging",
            settings.MESSAGING_COMMERCE_KEY,
            "POST",
            "/internal/v1/messaging/system-messages",
            payload,
        )
    except Unavailable:
        return False
    return status in {200, 201}


def pickup_candidates(buyer_id: UUID, seller_id: UUID) -> list[dict]:
    """Chats in which both the buyer and the seller wrote, from Messaging."""
    try:
        status, body = call(
            settings.COMMERCE_MESSAGING_HOST,
            "messaging",
            settings.MESSAGING_COMMERCE_KEY,
            "POST",
            "/internal/v1/messaging/pickup-candidates",
            {"buyer_id": str(buyer_id), "seller_id": str(seller_id)},
        )
    except Unavailable:
        status, body = 503, {}
    items = body.get("items") if status == 200 else None
    if not isinstance(items, list):
        raise ApiProblem(503, "MESSAGING_UNAVAILABLE", "Messages are unavailable.", retryable=True)
    return [row for row in items if isinstance(row, dict)]
