"""Marketplace settings for PostgreSQL and the native discovery profile."""

import os

from kapo_support.service import service_settings

globals().update(service_settings("marketplace", os.environ))

MARKETPLACE_IDENTITY_REPUTATION_KEY = os.environ.get("IDENTITY_MARKETPLACE_REPUTATION_KEY", "")
MARKETPLACE_MODERATION_KEY = os.environ.get("MARKETPLACE_MODERATION_KEY", "")
MARKETPLACE_GATEWAY_KEY = os.environ.get("MARKETPLACE_GATEWAY_KEY", "")
MARKETPLACE_IDENTITY_KEY = os.environ.get("MARKETPLACE_IDENTITY_KEY", "")
MARKETPLACE_AI_KEY = os.environ.get("MARKETPLACE_AI_KEY", "")
MARKETPLACE_SUPPLY_ENABLED = os.environ.get("MARKETPLACE_SUPPLY_ENABLED") == "1"
MARKETPLACE_REDIS_URL = os.environ.get("REDIS_URL", "")
KAPO_TEST_FIXTURES = os.environ.get("KAPO_TEST_FIXTURES") == "1"
SEARCH_CATALOG_PREVIEWS = KAPO_TEST_FIXTURES
MARKETPLACE_COMMERCE_KEY = os.environ.get("MARKETPLACE_COMMERCE_KEY", "")
MARKETPLACE_MESSAGING_KEY = os.environ.get("MARKETPLACE_MESSAGING_KEY", "")
