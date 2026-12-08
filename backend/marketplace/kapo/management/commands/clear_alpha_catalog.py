"""Back up and permanently clear the local Marketplace-owned Alpha catalog."""

import json
import os
import re
from copy import copy
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZIP_DEFLATED, ZipFile

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.core.serializers import serialize
from django.db import connection, transaction
from django.db.models import Q
from django.utils import timezone
from kapo_support.records import IdempotencyRecord, Outbox

from ... import media
from ...category_cache import invalidate_categories
from ...models import (
    AlphaPhoto,
    AlphaPublication,
    DemoListing,
    Draft,
    DraftUpload,
    Favorite,
    Listing,
    ListingImage,
    ListingRevision,
    ListingWithdrawal,
    RevisionPublication,
    Visibility,
)

PHOTO_KEY = re.compile(r"drafts/[a-f0-9-]{36}/[a-f0-9-]{36}")


def catalog_rows():
    listings = Listing.objects.all()
    demos = DemoListing.objects.all()
    revisions = ListingRevision.objects.all()
    related_id = (
        Q(aggregate_id__in=listings.values("pk"))
        | Q(aggregate_id__in=demos.values("pk"))
        | Q(aggregate_id__in=revisions.values("pk"))
    )
    return (
        demos,
        AlphaPublication.objects.all(),
        AlphaPhoto.objects.all(),
        listings,
        revisions,
        RevisionPublication.objects.all(),
        ListingImage.objects.all(),
        Draft.objects.all(),
        DraftUpload.objects.all(),
        ListingWithdrawal.objects.all(),
        Favorite.objects.all(),
        IdempotencyRecord.objects.filter(
            Q(route__startswith="listing.") | Q(route__startswith="draft."),
        ),
        Outbox.objects.filter(related_id, type__startswith="listing."),
    )


def media_keys():
    keys = {
        (media.original_key(upload), media.derivative_key(upload))
        for upload in DraftUpload.objects.iterator()
    }
    keys.update(ListingImage.objects.values_list("original_ref", "derivative_ref"))
    return sorted(keys)


def write_backup(path, rows, keys, store):
    with path.open("xb") as file:
        with ZipFile(file, "w", ZIP_DEFLATED) as archive:
            with archive.open("marketplace.jsonl", "w") as fixture:
                for queryset in rows:
                    for row in queryset.order_by("pk").iterator():
                        if isinstance(row, Listing) and (
                            row.published_revision_id or row.pending_revision_id
                        ):
                            row = copy(row)
                            row.visibility = Visibility.PRIVATE
                            row.published_revision_id = row.pending_revision_id = None
                        fixture.write(serialize("jsonl", [row]).encode())
                # Restore the pointers only after their revisions have been inserted.
                for listing in (
                    Listing.objects.filter(
                        Q(published_revision__isnull=False) | Q(pending_revision__isnull=False)
                    )
                    .order_by("pk")
                    .iterator()
                ):
                    fixture.write(serialize("jsonl", [listing]).encode())
            archive.writestr("media-keys.json", json.dumps(keys))
            if keys:
                for name, data in store.backup_uploads(keys):
                    archive.writestr(f"media/{name}", data)
        file.flush()
        os.fsync(file.fileno())
    with ZipFile(path) as archive:
        if archive.testzip() is not None:
            raise CommandError("Catalog backup failed integrity verification.")


def validate_keys(keys):
    for original, derivative in keys:
        if not PHOTO_KEY.fullmatch(original) or derivative not in {"", f"{original}.jpg"}:
            raise CommandError("Unexpected object key in the Marketplace catalog backup.")


def delete_catalog_rows(rows):
    # Detach protected revision pointers before deleting revisions and their listings.
    Listing.objects.filter(legacy_source_id__isnull=True).update(
        visibility=Visibility.PRIVATE, pending_revision=None, published_revision=None
    )
    for queryset in reversed(rows):
        queryset.delete()


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        action = parser.add_mutually_exclusive_group(required=True)
        action.add_argument("--check", action="store_true")
        action.add_argument("--backup", type=Path)
        action.add_argument("--resume-media", type=Path)

    def handle(self, *args, **options):
        target = connection.settings_dict
        if (
            os.getenv("APP_ENV") != "local"
            or os.getenv("PROVIDER_MODE") != "fake"
            or (connection.vendor, target["HOST"], target["NAME"], target["USER"])
            != ("postgresql", "postgres", "marketplace_db", "marketplace")
        ):
            raise CommandError("This operation requires the local Docker Alpha Marketplace owner.")
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_database(), current_user, current_schema()")
            if cursor.fetchone() != ("marketplace_db", "marketplace", "public"):
                raise CommandError("Connected Marketplace database did not match local Alpha.")
        if os.getenv("S3_ENDPOINT") != "http://object-storage:8333":
            raise CommandError("Marketplace object storage did not match local Alpha.")
        cache_url = settings.MARKETPLACE_REDIS_URL
        if cache_url and urlsplit(cache_url).hostname != "redis":
            raise CommandError("Marketplace cache did not match local Alpha.")

        if options["check"]:
            self.stdout.write(f"Alpha Marketplace verified. Catalog listings: {self.count()}.")
            return

        from ...media_store import configured_store

        path = options["backup"] or options["resume_media"]
        keys = []
        if options["backup"]:
            with transaction.atomic():
                # The local runner pauses writers. Also lock the catalog during its snapshot.
                with connection.cursor() as cursor:
                    cursor.execute("SET LOCAL lock_timeout = '5s'")
                    tables = ", ".join(
                        connection.ops.quote_name(queryset.model._meta.db_table)
                        for queryset in catalog_rows()
                    )
                    cursor.execute(f"LOCK TABLE {tables} IN SHARE ROW EXCLUSIVE MODE")
                last_grant = (
                    DraftUpload.objects.filter(upload_deadline__gt=timezone.now())
                    .order_by("-upload_deadline")
                    .values_list("upload_deadline", flat=True)
                    .first()
                )
                if last_grant:
                    raise CommandError(
                        f"An existing photo upload URL can still write to storage. "
                        f"Retry after {last_grant.isoformat()}."
                    )
                rows = catalog_rows()
                count = self.count()
                keys = media_keys()
                validate_keys(keys)
                store = configured_store() if keys else None
                write_backup(path, rows, keys, store)
                self.stdout.write(f"Verified backup: {path}")
                delete_catalog_rows(rows)
            self.stdout.write(f"Deleted {count} catalog listings.")
        else:
            if self.count() or Listing.objects.exists():
                raise CommandError("Media retry requires an empty Marketplace catalog.")
            with ZipFile(path) as archive:
                if archive.testzip() is not None:
                    raise CommandError("Catalog backup failed integrity verification.")
                keys = json.loads(archive.read("media-keys.json"))

        if keys:
            validate_keys(keys)
            store = configured_store()
            try:
                for original, derivative in keys:
                    store.delete_upload(original, derivative)
            except media.StorageUnavailable as error:
                raise CommandError(
                    f"Media cleanup interrupted. Retry with --resume-media {path}."
                ) from error
        invalidate_categories()

    @staticmethod
    def count():
        demos = DemoListing.objects.all()
        return (
            Listing.objects.exclude(legacy_source_id__in=demos.values("pk")).count() + demos.count()
        )
