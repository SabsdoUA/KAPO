"""Seed only the reserved synthetic catalog rows in a local owner database."""

import json
import os
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.core.serializers import deserialize
from django.db import transaction

from ...models import AlphaPublication, Category, DemoCategory


def validate_target(target, mode, providers, alpha_root, native_root=None):
    engine = target.get("ENGINE")
    name = target.get("NAME")
    if mode not in {"local", "test"} or providers != "fake":
        raise CommandError("Synthetic seeding requires local/test fake mode")
    if engine == "django.db.backends.sqlite3":
        if mode == "test" and str(name) == ":memory:":
            return
        if name and Path(name).resolve() == (alpha_root / "catalog.sqlite3").resolve():
            # Do not follow a catalog symlink out of the verified Alpha directory.
            if Path(name).resolve().is_relative_to(alpha_root.resolve()):
                return
        if name and native_root is not None:
            resolved = Path(name).resolve()
            if resolved == native_root.resolve() / "marketplace.sqlite3":
                return
    if (
        engine == "django.db.backends.postgresql"
        and name == "marketplace_db"
        and target.get("USER") == "marketplace"
        and target.get("HOST") == "postgres"
    ):
        return
    raise CommandError("Synthetic seeding refused for this database target")


class Command(BaseCommand):
    help = "Populate or restore the local synthetic catalog without deleting rows."

    def add_arguments(self, parser):
        parser.add_argument("--reset-synthetic-data", action="store_true")

    def handle(self, *args, **options):
        source = Path(__file__).resolve()
        validate_target(
            settings.DATABASES["default"],
            os.environ.get("APP_ENV"),
            os.environ.get("PROVIDER_MODE"),
            source.parents[5] / "artifacts/alpha",
            source.parents[5] / "artifacts/native-search",
        )
        fixture = source.parents[2] / "fixtures/alpha_catalog.json"
        data = fixture.read_text(encoding="utf-8")
        allowed = {"kapo.democategory", "kapo.demolisting"}
        if any(row["model"] not in allowed for row in json.loads(data)):
            raise CommandError("Catalog fixture contains a non-catalog model")
        changed = 0
        with transaction.atomic():
            for entry in deserialize("json", data):
                row = entry.object
                exists = type(row).objects.filter(pk=row.pk).exists()
                if exists and not options["reset_synthetic_data"]:
                    continue
                if (
                    row._meta.model_name == "demolisting"
                    and AlphaPublication.objects.filter(listing_id=row.pk).exists()
                ):
                    raise CommandError("A fixture ID belongs to an Alpha publication")
                entry.save(using="default")
                changed += 1
            # A fresh install runs the legacy-copy migration before fixtures exist.
            # Supply navigation still needs those categories, without overwriting rules.
            for category in DemoCategory.objects.all():
                _, created = Category.objects.get_or_create(
                    pk=category.pk, defaults={"labels": category.labels}
                )
                changed += int(created)
        self.stdout.write(f"Synthetic catalog rows written: {changed}")
