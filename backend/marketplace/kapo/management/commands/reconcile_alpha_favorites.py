import json
import sys
from uuid import UUID

from django.core.management.base import BaseCommand, CommandError

from ...favorite_reconciliation import reconcile_favorites
from ...models import Favorite


def verified_actor_links(value):
    if not isinstance(value, list):
        raise ValueError("Expected a list of Identity links.")
    legacy_ids = set()
    users = set()
    links = []
    for link in value:
        if not isinstance(link, list) or len(link) != 2:
            raise ValueError("Expected an Alpha ID and a durable actor UUID.")
        legacy, user = link
        if type(legacy) is not int or not 0 < legacy <= 2**63 - 1 or not isinstance(user, str):
            raise ValueError("Invalid Alpha actor link.")
        actor = UUID(user)
        if legacy in legacy_ids or actor in users:
            raise ValueError("Duplicate Alpha actor link.")
        legacy_ids.add(legacy)
        users.add(actor)
        links.append((legacy, actor))
    return links


class Command(BaseCommand):
    help = "Reconcile Marketplace favorites using the Identity actor links supplied on stdin."

    def handle(self, *args, **options):
        try:
            links = verified_actor_links(json.load(sys.stdin))
        except ValueError as error:
            raise CommandError("Invalid Identity link export.") from error
        count = sum(reconcile_favorites(legacy, actor) for legacy, actor in links)
        pending = Favorite.objects.filter(legacy_user_id__isnull=False).count()
        self.stdout.write(
            f"Reconciled {count} favorites. {pending} favorites await Identity links."
        )
