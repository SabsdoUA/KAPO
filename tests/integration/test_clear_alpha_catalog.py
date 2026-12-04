"""Verify that catalog cleanup preserves categories and leaves a restorable backup."""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_catalog_backup_restores_published_revision_and_draft(tmp_path):
    code = """
import sys
from io import StringIO
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile
import django
django.setup()
from django.core.management import call_command
from django.db import transaction
from django.utils import timezone
from kapo.models import (
    Category, DemoCategory, DemoListing, Draft, DraftUpload, Favorite, Listing,
    ListingImage, ListingRevision, ListingWithdrawal, RevisionPublication,
)
from kapo.management.commands.clear_alpha_catalog import (
    Command, catalog_rows, delete_catalog_rows, media_keys, validate_keys, write_backup,
)
from kapo_support.records import Outbox

call_command("migrate", verbosity=0)
call_command("seed_catalog", stdout=StringIO())
seller = uuid4()
category = Category.objects.first()
draft_listing = Listing.objects.create(seller_id=seller, category=category)
draft = Draft.objects.create(listing=draft_listing, owner_id=seller)
upload = DraftUpload.objects.create(
    draft=draft, mime="image/jpeg", size=3, checksum="a"*64, position=0,
    upload_deadline=timezone.now(),
)
listing = Listing.objects.create(seller_id=seller, category=category)
revision = ListingRevision.objects.create(
    listing=listing, revision_number=1, title="Visible listing", description="Test",
    price_cents=100, condition="used", moderation_state="approved",
)
Listing.objects.filter(pk=listing.pk).update(visibility="public", published_revision=revision)
RevisionPublication.objects.create(
    revision=revision, category=category, snapshot={}, content_hash="a"*64,
    confirmation_hash="b"*64,
)
ListingWithdrawal.objects.create(listing=listing, reason="test")
Favorite.objects.create(user_id=seller, listing_id=listing.pk)
original = f"drafts/{draft.pk}/{upload.pk}"
ListingImage.objects.create(
    revision=revision, original_ref=original, derivative_ref=original+".jpg",
    mime="image/jpeg", bytes=3, checksum="a"*64, position=0, validation_state="validated",
)
published = Outbox.objects.create(
    type="listing.published", aggregate_id=listing.pk, aggregate_version=1, payload={},
)
unrelated = Outbox.objects.create(
    type="identity.changed", aggregate_id=listing.pk, aggregate_version=1, payload={},
)
legacy = DemoListing.objects.first()
Listing.objects.create(
    legacy_source_id=legacy.pk, visibility="hidden", inventory_state="unavailable",
)
assert Command.count() == 14

class Store:
    def backup_uploads(self, keys):
        assert keys == [(original, original+".jpg")]
        yield f"kapo-originals/{original}", b"abc"
        yield f"kapo-derivatives/{original}.jpg", b"def"

path = Path(sys.argv[1]) / "catalog.zip"
with transaction.atomic():
    rows = catalog_rows()
    keys = media_keys()
    validate_keys(keys)
    write_backup(path, rows, keys, Store())
    delete_catalog_rows(rows)

assert Command.count() == 0 and not Listing.objects.exists()
assert Category.objects.count() == DemoCategory.objects.count() == 16
for model in (ListingImage, ListingRevision, Draft, DraftUpload, Favorite,
              ListingWithdrawal, RevisionPublication):
    assert not model.objects.exists(), model
assert list(Outbox.objects.values_list("pk", flat=True)) == [unrelated.pk]
restore = path.with_suffix(".jsonl")
with ZipFile(path) as archive:
    assert archive.read(f"media/kapo-originals/{original}") == b"abc"
    restore.write_bytes(archive.read("marketplace.jsonl"))
call_command("loaddata", str(restore), verbosity=0)
assert Listing.objects.get(pk=listing.pk).published_revision_id == revision.pk
assert Command.count() == 14 and DraftUpload.objects.get(pk=upload.pk).draft_id == draft.pk
assert Outbox.objects.filter(pk=published.pk).exists()
"""
    env = {
        **os.environ,
        "APP_ENV": "test",
        "PROVIDER_MODE": "fake",
        "MARKETPLACE_LOCAL_SQLITE": ":memory:",
        "DJANGO_SETTINGS_MODULE": "kapo.settings",
        "MARKETPLACE_SERVICE_SECRET": "isolated-catalog-cleanup-fixture-test-key",
        "PYTHONPATH": os.pathsep.join(
            str(ROOT / path) for path in ("backend/marketplace", "packages/service-support")
        ),
    }
    result = subprocess.run(
        [sys.executable, "-c", code, str(tmp_path)],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
