"""Service-local Django settings and readiness without shared domain tables."""

from collections.abc import Mapping
from typing import Any
from urllib.parse import unquote, urlsplit

OWNERS = frozenset(
    {"identity", "marketplace", "ai_search", "messaging", "commerce", "moderation", "notifications"}
)


def service_settings(owner: str, environment: Mapping[str, str]) -> dict[str, Any]:
    if owner not in OWNERS:
        raise ValueError("Unknown database owner")
    mode = environment.get("APP_ENV")
    if mode not in {"local", "test", "staging"}:
        raise ValueError("Production settings require an approved release gate")
    url = urlsplit(environment.get(f"{owner.upper()}_DATABASE_URL", ""))
    secret = environment.get(f"{owner.upper()}_SERVICE_SECRET", "")
    if len(secret) < 32:
        raise ValueError("Missing service secret")
    sqlite_path = environment.get(f"{owner.upper()}_LOCAL_SQLITE", "")
    if sqlite_path and (mode not in {"local", "test"} or owner not in {"marketplace", "ai_search"}):
        raise ValueError("Local SQLite is available for Marketplace and AI/Search only")
    if not sqlite_path and (
        url.scheme != "postgresql"
        or url.username != owner
        or not url.password
        or url.path != f"/{owner}_db"
        or not url.hostname
        or url.query
        or url.fragment
    ):
        raise ValueError("Database connection must match the service owner")
    if (
        not sqlite_path
        and mode in {"local", "test"}
        and url.hostname not in {"postgres", "localhost", "127.0.0.1"}
    ):
        raise ValueError("Nonlocal database rejected in local/test mode")
    return {
        "SECRET_KEY": secret,
        "DEBUG": False,
        "ALLOWED_HOSTS": [owner.replace("_", "-"), "localhost", "127.0.0.1", "testserver"],
        "INSTALLED_APPS": ["kapo", "kapo_support"],
        "DATABASES": {
            "default": {
                "ENGINE": "django.db.backends.sqlite3",
                "NAME": sqlite_path,
                "OPTIONS": {"transaction_mode": "IMMEDIATE", "timeout": 5},
            }
            if sqlite_path
            else {
                "ENGINE": "django.db.backends.postgresql",
                "NAME": f"{owner}_db",
                "USER": owner,
                "PASSWORD": unquote(url.password or ""),
                "HOST": url.hostname,
                "PORT": url.port or 5432,
                # ASGI request threads must release their owner connection at request end.
                "CONN_MAX_AGE": 0,
                "OPTIONS": {
                    "connect_timeout": 5,
                    "sslmode": "require" if mode == "staging" else "prefer",
                },
            }
        },
        "USE_TZ": True,
        "TIME_ZONE": "UTC",
        "DEFAULT_AUTO_FIELD": "django.db.models.BigAutoField",
        "ROOT_URLCONF": "kapo.urls",
        "ASGI_APPLICATION": "kapo.asgi.application",
        "MIDDLEWARE": [
            "kapo_support.observability.CorrelationMiddleware",
            "django.middleware.security.SecurityMiddleware",
            "django.middleware.csrf.CsrfViewMiddleware",
        ],
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "SESSION_COOKIE_SECURE": mode == "staging",
        "CSRF_COOKIE_SECURE": mode == "staging",
        "SECURE_CONTENT_TYPE_NOSNIFF": True,
    }


def readiness(request: Any) -> Any:
    from django.db import DatabaseError, connection
    from django.http import JsonResponse

    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        return JsonResponse({"status": "ready"})
    except DatabaseError:
        return JsonResponse({"status": "unavailable"}, status=503)
