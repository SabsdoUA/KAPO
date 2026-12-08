"""Read current Identity consent at use time across the service boundary."""

from django.conf import settings
from kapo_support.private_api import signed_json


def authorize(actor, action):
    if not settings.AI_SEARCH_IDENTITY_KEY:
        return {"allowed": False}
    return signed_json(
        "identity",
        "/internal/v1/identity/authorize",
        issuer="ai-search",
        audience="identity",
        key=settings.AI_SEARCH_IDENTITY_KEY,
        actor=actor,
        payload={"actor": str(actor), "action": action, "resource": {}},
        unavailable_code="IDENTITY_UNAVAILABLE",
    )
