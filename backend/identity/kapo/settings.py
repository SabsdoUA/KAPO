"""Django settings for the service-owned Identity database."""

import json
import os
from urllib.parse import urlsplit

from kapo_support.service import service_settings

globals().update(service_settings("identity", os.environ))

IDENTITY_CALLER_KEYS = json.loads(os.environ.get("IDENTITY_CALLER_KEYS", "{}"))
IDENTITY_BROWSER_CSRF_KEY = os.environ.get("IDENTITY_BROWSER_CSRF_KEY", "")
IDENTITY_MARKETPLACE_REPUTATION_KEY = os.environ.get("IDENTITY_MARKETPLACE_REPUTATION_KEY", "")
IDENTITY_EVIDENCE_KEY = os.environ.get("IDENTITY_EVIDENCE_KEY", "")
KAPO_PUBLIC_ORIGIN = os.environ.get("KAPO_PUBLIC_ORIGIN", "http://localhost:8080")
if not isinstance(IDENTITY_CALLER_KEYS, dict) or any(
    not issuer or not isinstance(key, str) or len(key) < 32
    for issuer, key in IDENTITY_CALLER_KEYS.items()
):
    raise RuntimeError("Invalid Identity caller configuration")
if IDENTITY_CALLER_KEYS and len(IDENTITY_BROWSER_CSRF_KEY) < 32:
    raise RuntimeError("Identity browser routes require a configured CSRF key")
if "notifications" in IDENTITY_CALLER_KEYS:
    origin = urlsplit(KAPO_PUBLIC_ORIGIN)
    if (
        not origin.hostname
        or origin.username is not None
        or origin.geturl() != f"{origin.scheme}://{origin.netloc}"
        or not (
            origin.scheme == "https"
            or (origin.scheme == "http" and origin.hostname in {"localhost", "127.0.0.1", "::1"})
        )
        or KAPO_PUBLIC_ORIGIN != origin.geturl()
    ):
        raise RuntimeError("Account email requires a valid public origin")
