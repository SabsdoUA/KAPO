"""Run the local Marketplace supply event and photo worker."""

import os

from django.core.management.base import BaseCommand, CommandError
from kapo_support.supply_worker import run_worker

from ...media import clean_one_orphan, validate_one
from ...media_store import configured_store
from ...publication import expire_moderation
from ...supply_events import moderation_decisions


def local_scan(data: bytes) -> bool:
    """Recognize supported raster signatures before full structural validation."""
    return data.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")) or (
        data.startswith(b"RIFF") and data[8:12] == b"WEBP"
    )


class Command(BaseCommand):
    help = "Process local Marketplace supply events and image validation."

    def handle(self, *args, **options):
        if os.environ.get("APP_ENV") != "local" or os.environ.get("PROVIDER_MODE") != "fake":
            raise CommandError("Supply workers require the local fake-provider profile.")
        store = configured_store()
        run_worker(
            "kapo-local.marketplace.supply",
            moderation_decisions,
            lambda: (
                expire_moderation() or validate_one(store, local_scan) or clean_one_orphan(store)
            ),
        )
