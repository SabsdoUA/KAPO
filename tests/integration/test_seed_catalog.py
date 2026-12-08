"""Verify the seed guard and fixture isolation in the Marketplace app."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def test_local_fixture_reset_preserves_unrelated_rows():
    code = """
from io import StringIO
from pathlib import Path
from uuid import uuid4
import django
django.setup()
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from kapo.management.commands.seed_catalog import validate_target
from kapo.models import Category, DemoCategory, DemoListing, Favorite

native_root = Path("artifacts/native-search")
validate_target(
    {"ENGINE": "django.db.backends.sqlite3", "NAME": native_root / "marketplace.sqlite3"},
    "local", "fake", native_root,
)
try:
    validate_target(
        {"ENGINE": "django.db.backends.sqlite3", "NAME": Path("artifacts/alpha/catalog.sqlite3")},
        "local", "fake", native_root,
    )
except CommandError:
    pass
else:
    raise AssertionError("Retired Alpha seed target was accepted")

try:
    validate_target({"ENGINE": "django.db.backends.postgresql", "NAME": "marketplace_db",
                     "HOST": "outside.example", "USER": "marketplace"},
                    "local", "fake", native_root)
except CommandError:
    pass
else:
    raise AssertionError("Remote database must be rejected")
try:
    validate_target(connection.settings_dict, "staging", "fake", native_root)
except CommandError:
    pass
else:
    raise AssertionError("Staging seed must be rejected")
call_command("migrate", verbosity=0)
call_command("seed_catalog", stdout=StringIO())
assert Category.objects.count() == DemoCategory.objects.count() == 16
category = Category.objects.first()
custom_labels = {"sk": "Upravená kategória", "en": "Edited category"}
Category.objects.filter(pk=category.pk).update(labels=custom_labels)
fixture = DemoListing.objects.first()
title = fixture.title
fixture.title = "Edited fixture"
fixture.save(update_fields=["title"])
extra = DemoCategory.objects.create(pk=uuid4(), labels={"sk": "Vlastné", "en": "Custom"})
Favorite.objects.create(legacy_user_id=1, listing_id=fixture.id)
call_command("seed_catalog", stdout=StringIO())
category.refresh_from_db()
assert category.labels == custom_labels
fixture.refresh_from_db()
assert fixture.title == "Edited fixture"
call_command("seed_catalog", reset_synthetic_data=True, stdout=StringIO())
fixture.refresh_from_db()
assert fixture.title == title
assert DemoCategory.objects.filter(pk=extra.pk).exists()
assert Favorite.objects.filter(legacy_user_id=1, listing_id=fixture.pk).exists()
"""
    env = {
        **os.environ,
        "APP_ENV": "test",
        "PROVIDER_MODE": "fake",
        "MARKETPLACE_LOCAL_SQLITE": ":memory:",
        "DJANGO_SETTINGS_MODULE": "kapo.settings",
        "MARKETPLACE_SERVICE_SECRET": "isolated-seed-fixture-test-only-key",
        "PYTHONPATH": os.pathsep.join(
            str(ROOT / path) for path in ("backend/marketplace", "packages/service-support")
        ),
    }
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.skipif(
    not (Path(__file__).resolve().parents[2] / "artifacts/test-stack/.env").is_file(),
    reason="Requires the isolated TestStack",
)
def test_fresh_postgres_migrations_and_catalog_seed():
    code = """
import os
from io import StringIO
from urllib.parse import unquote, urlsplit
from uuid import uuid4
import psycopg
from psycopg import sql

url = urlsplit(os.environ['MARKETPLACE_DATABASE_URL'])
schema = 'kapo_audit_seed_' + uuid4().hex
assert schema.startswith('kapo_audit_seed_') and len(schema) == 48
with psycopg.connect(
    host='postgres', dbname='marketplace_db', user='marketplace',
    password=unquote(url.password), autocommit=True,
) as owner:
    owner.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
    try:
        import django
        from django.conf import settings
        from django.core.management import call_command
        from django.db import connections
        settings.DATABASES['default']['OPTIONS']['options'] = '-c search_path=' + schema
        django.setup()
        call_command('migrate', verbosity=0)
        call_command('seed_catalog', stdout=StringIO())
        from kapo.models import Category, DemoCategory, DemoListing
        from kapo.urls import categories
        from django.test import RequestFactory
        import json
        assert Category.objects.count() == DemoCategory.objects.count() == 16
        assert DemoListing.objects.count() == 12
        response = categories(RequestFactory().get('/api/v1/categories'))
        assert response.status_code == 200
        assert len(json.loads(response.content)['items']) == 16
        call_command('seed_catalog', stdout=StringIO())
        assert Category.objects.count() == 16 and DemoListing.objects.count() == 12
    finally:
        connections.close_all()
        owner.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))
print('Fresh PostgreSQL owner migrations, category navigation and additive seed passed.')
"""
    result = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--network",
            "kapo-test_default",
            "--env-file",
            str(ROOT / "artifacts/test-stack/.env"),
            "-e",
            "APP_ENV=test",
            "-e",
            "PROVIDER_MODE=fake",
            "-e",
            "DJANGO_SETTINGS_MODULE=kapo.settings",
            "-e",
            "MARKETPLACE_SUPPLY_ENABLED=1",
            "-e",
            "PYTHONPATH=/source/backend/marketplace",
            "--mount",
            f"type=bind,source={ROOT / 'backend/marketplace'},"
            "target=/source/backend/marketplace,readonly",
            "kapo-test-marketplace",
            "python",
            "-c",
            code,
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=90,
    )
    assert result.returncode == 0, result.stderr
    assert "Fresh PostgreSQL owner migrations" in result.stdout
