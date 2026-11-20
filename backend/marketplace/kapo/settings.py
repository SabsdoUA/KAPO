"""Local demonstration catalog and service-owned PostgreSQL deployment."""

import os

from kapo_support.service import service_settings

if os.environ.get("KAPO_ALPHA_SQLITE"):
    if os.environ.get("APP_ENV") not in {"local", "test"}:
        raise RuntimeError("SQLite alpha profile requires a local or test environment")
    SECRET_KEY = os.environ["MARKETPLACE_SERVICE_SECRET"]
    DATABASES = {
        "default": {"ENGINE": "django.db.backends.sqlite3", "NAME": os.environ["KAPO_ALPHA_SQLITE"]}
    }
    ALLOWED_HOSTS = ["localhost", "127.0.0.1", "testserver"]
    INSTALLED_APPS = ["kapo"]
    USE_TZ = True
    ROOT_URLCONF = "kapo.urls"
    MIDDLEWARE = ["django.middleware.security.SecurityMiddleware"]
    ALPHA_PUBLISHING = os.environ.get("KAPO_ALPHA_PUBLISHING") == "1"
else:
    globals().update(service_settings("marketplace", os.environ))

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
DEBUG = False
