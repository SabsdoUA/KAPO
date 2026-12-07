"""Settings for the Notifications service and its owned database."""

import os

from kapo_support.service import service_settings

globals().update(service_settings("notifications", os.environ))
AI_SEARCH_NOTIFICATIONS_KEY = os.environ.get("AI_SEARCH_NOTIFICATIONS_KEY", "")
IDENTITY_NOTIFICATIONS_KEY = os.environ.get("IDENTITY_NOTIFICATIONS_KEY", "")
NOTIFICATIONS_GATEWAY_KEY = os.environ.get("NOTIFICATIONS_GATEWAY_KEY", "")
MESSAGING_NOTIFICATIONS_KEY = os.environ.get("MESSAGING_NOTIFICATIONS_KEY", "")
NOTIFICATIONS_MESSAGING_HOST = os.environ.get("NOTIFICATIONS_MESSAGING_HOST", "messaging")
KAPO_PUBLIC_ORIGIN = os.environ.get("KAPO_PUBLIC_ORIGIN", "http://localhost:8080")
