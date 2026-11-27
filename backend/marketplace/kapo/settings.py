"""Marketplace PostgreSQL deployment with an isolated SQLite test mode."""

import os

from kapo_support.service import service_settings

if os.environ.get("KAPO_TEST_SQLITE"):
    if os.environ.get("APP_ENV") != "test":
        raise RuntimeError("Marketplace SQLite requires a test environment")
    SECRET_KEY = os.environ["MARKETPLACE_SERVICE_SECRET"]
    DATABASES = {
        "default": {"ENGINE": "django.db.backends.sqlite3", "NAME": os.environ["KAPO_TEST_SQLITE"]}
    }
    ALLOWED_HOSTS = ["localhost", "127.0.0.1", "testserver"]
    INSTALLED_APPS = ["kapo"]
    USE_TZ = True
    ROOT_URLCONF = "kapo.urls"
    MIDDLEWARE = ["django.middleware.security.SecurityMiddleware"]
else:
    globals().update(service_settings("marketplace", os.environ))

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
DEBUG = False
MARKETPLACE_IDENTITY_REPUTATION_KEY = os.environ.get("IDENTITY_MARKETPLACE_REPUTATION_KEY", "")
MARKETPLACE_MODERATION_KEY = os.environ.get("MARKETPLACE_MODERATION_KEY", "")
MARKETPLACE_GATEWAY_KEY = os.environ.get("MARKETPLACE_GATEWAY_KEY", "")
MARKETPLACE_IDENTITY_KEY = os.environ.get("MARKETPLACE_IDENTITY_KEY", "")
MARKETPLACE_AI_KEY = os.environ.get("MARKETPLACE_AI_KEY", "")
MARKETPLACE_SUPPLY_ENABLED = os.environ.get("MARKETPLACE_SUPPLY_ENABLED") == "1"
SEARCH_CATALOG_PREVIEWS = os.environ.get("APP_ENV") in {"local", "test"}
