from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError

from ...alpha_import import import_verified_accounts


class Command(BaseCommand):
    help = "Import verified Google accounts and private profiles from an Alpha SQLite archive."

    def add_arguments(self, parser):
        parser.add_argument("source", type=Path)

    def handle(self, source, **options):
        try:
            count = import_verified_accounts(source)
        except ValueError as error:
            raise CommandError(str(error)) from None
        except IntegrityError:
            raise CommandError(
                "Alpha import conflicts with an existing account or profile."
            ) from None
        self.stdout.write(f"Verified Alpha account mappings created: {count}")
