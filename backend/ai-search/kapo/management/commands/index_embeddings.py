"""Backfill Marketplace catalog embeddings with the configured local model."""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from kapo.embeddings import index_missing
from kapo.marketplace import inventory


class Command(BaseCommand):
    help = "Embed the current catalog on the local provider."

    def handle(self, *args, **options):
        if connection.vendor != "postgresql" or not settings.AI_SEARCH_EMBEDDING_MODEL:
            raise CommandError("Configure PostgreSQL and AI_SEARCH_EMBEDDING_MODEL first.")
        live, _ = inventory()
        previews, _ = inventory(previews=True)
        try:
            indexed = index_missing(previews | live)
        except TimeoutError as error:
            raise CommandError(
                "Embedding unavailable. Rerun to resume from cached vectors."
            ) from error
        self.stdout.write(f"Stored {indexed} catalog embeddings.")
