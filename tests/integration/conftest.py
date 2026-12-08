"""Shared test databases for owner-local Django integration tests."""

import django
import pytest
from django.conf import settings
from django.core.management import call_command
from django.db import connections
from kapo_support.service import service_settings


@pytest.fixture(scope="session")
def owner_databases(tmp_path_factory):
    directory = tmp_path_factory.mktemp("owner-records")
    options = service_settings(
        "marketplace",
        {
            "APP_ENV": "test",
            "MARKETPLACE_DATABASE_URL": "postgresql://marketplace:fixture@localhost/marketplace_db",
            "MARKETPLACE_SERVICE_SECRET": "fixture-secret-for-record-tests-only",
        },
    )
    apps = [app for app in options["INSTALLED_APPS"] if app != "kapo"]
    settings.configure(
        SECRET_KEY=options["SECRET_KEY"],
        USE_TZ=True,
        INSTALLED_APPS=apps,
        DATABASES={
            alias: {"ENGINE": "django.db.backends.sqlite3", "NAME": directory / f"{alias}.sqlite3"}
            for alias in ("default", "other_owner")
        },
    )
    django.setup()
    for alias in settings.DATABASES:
        call_command("migrate", database=alias, verbosity=0)
    yield
    connections.close_all()
