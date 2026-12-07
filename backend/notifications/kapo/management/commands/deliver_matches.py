"""Consume saved-search matches and deliver only eligible local mail jobs."""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from kapo_support.supply_worker import run_worker

from ...email import process_one
from ...mailpit import MailpitProvider
from ...matches import deliver_chat_one, delivery_context, saved_matches
from ...models import Kind


class Command(BaseCommand):
    help = "Process saved search notifications through local Kafka and Mailpit."

    def handle(self, *args, **options):
        if not settings.AI_SEARCH_NOTIFICATIONS_KEY or not settings.IDENTITY_NOTIFICATIONS_KEY:
            raise CommandError("Configure notification service keys first.")
        provider = MailpitProvider(host="mailpit", mode="local")
        run_worker(
            "kapo-local.notifications.matches",
            saved_matches,
            lambda: (
                deliver_chat_one()
                | process_one(provider, delivery_context, kinds=(Kind.SAVED_MATCH,))
            ),
        )
