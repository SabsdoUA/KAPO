import json

from django.core.management.base import BaseCommand

from ...models import AlphaAccountLink


class Command(BaseCommand):
    help = "Export verified Identity actor links for the Marketplace Alpha migration."

    def handle(self, *args, **options):
        links = AlphaAccountLink.objects.order_by("local_account_id").values_list(
            "local_account_id", "user_id"
        )
        self.stdout.write(json.dumps([[legacy, str(user)] for legacy, user in links]))
