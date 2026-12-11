"""Settings for the Moderation-owned database."""

import os

from kapo_support.service import service_settings

globals().update(service_settings("moderation", os.environ))

MODERATION_GATEWAY_KEY = os.environ.get("MODERATION_GATEWAY_KEY", "")
MODERATION_IDENTITY_KEY = os.environ.get("MODERATION_IDENTITY_KEY", "")
MARKETPLACE_MODERATION_KEY = os.environ.get("MARKETPLACE_MODERATION_KEY", "")
MESSAGING_MODERATION_KEY = os.environ.get("MESSAGING_MODERATION_KEY", "")
MODERATION_OLLAMA_URL = os.environ.get("MODERATION_OLLAMA_URL", "http://ollama:11434")
MODERATION_OLLAMA_MODEL = os.environ.get("MODERATION_OLLAMA_MODEL", "")
