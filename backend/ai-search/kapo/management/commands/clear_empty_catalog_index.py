"""Discard the local catalog projection after Marketplace confirms it is empty."""

import os

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from ...marketplace import inventory
from ...models import ListingProjection, MatchCandidate, SearchSession


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("--check", action="store_true")

    def handle(self, *args, **options):
        target = connection.settings_dict
        if os.getenv("APP_ENV") != "local" or (
            connection.vendor,
            target["HOST"],
            target["NAME"],
            target["USER"],
        ) != ("postgresql", "postgres", "ai_search_db", "ai_search"):
            raise CommandError("This operation requires the local Docker Alpha AI/Search owner.")
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_database(), current_user, current_schema()")
            if cursor.fetchone() != ("ai_search_db", "ai_search", "public"):
                raise CommandError("Connected AI/Search database did not match local Alpha.")

        if options["check"]:
            self.stdout.write("Alpha AI/Search owner verified.")
            return

        with transaction.atomic():
            if inventory()[0] or inventory(previews=True)[0]:
                raise CommandError("Marketplace still has searchable listings.")
            count = ListingProjection.objects.count()
            ListingProjection.objects.all().delete()
            MatchCandidate.objects.all().delete()
            SearchSession.objects.filter(active_listing_id__isnull=False).update(
                active_listing_id=None
            )
        self.stdout.write(f"Cleared {count} catalog projections and their embeddings.")
