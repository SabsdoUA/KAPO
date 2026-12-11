"""Settings for the Messaging service and its owned database."""

import os

from kapo_support.service import service_settings

globals().update(service_settings("messaging", os.environ))
MESSAGING_GATEWAY_KEY = os.environ.get("MESSAGING_GATEWAY_KEY", "")
MESSAGING_COMMERCE_KEY = os.environ.get("MESSAGING_COMMERCE_KEY", "")
MESSAGING_NOTIFICATIONS_KEY = os.environ.get("MESSAGING_NOTIFICATIONS_KEY", "")
MARKETPLACE_MESSAGING_KEY = os.environ.get("MARKETPLACE_MESSAGING_KEY", "")
MESSAGING_IDENTITY_KEY = os.environ.get("MESSAGING_IDENTITY_KEY", "")
MESSAGING_MODERATION_KEY = os.environ.get("MESSAGING_MODERATION_KEY", "")
MESSAGING_MODERATION_HOST = os.environ.get("MESSAGING_MODERATION_HOST", "moderation")
MESSAGING_MARKETPLACE_HOST = os.environ.get("MESSAGING_MARKETPLACE_HOST", "marketplace")
MESSAGING_IDENTITY_HOST = os.environ.get("MESSAGING_IDENTITY_HOST", "identity")
# Chat uploads are up to 10 MB; larger request bodies are refused before parsing.
DATA_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 11 * 1024 * 1024
