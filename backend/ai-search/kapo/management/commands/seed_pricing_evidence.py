"""Set up labeled synthetic price comparisons for the local Supply profile."""

import os
from uuid import NAMESPACE_URL, uuid5

from django.core.management.base import BaseCommand, CommandError

from ...pricing_evidence import record_asking_price, record_completed_sale


class Command(BaseCommand):
    help = "Load synthetic asking and completed-sale comparisons in local fake mode."

    def handle(self, *args, **options):
        if os.environ.get("APP_ENV") != "local" or os.environ.get("AI_MODEL") != "fake":
            raise CommandError("Pricing fixtures require the local fake-provider profile.")
        category = uuid5(NAMESPACE_URL, "https://kapo.invalid/fixtures/supply/category")
        for number, amount in enumerate((3400, 3900, 4400)):
            prefix = f"https://kapo.invalid/fixtures/supply/price/sale-{number}"
            record_completed_sale(
                uuid5(NAMESPACE_URL, f"{prefix}/transaction"),
                version=1,
                listing_id=uuid5(NAMESPACE_URL, prefix),
                category_id=category,
                paid_item_cents=amount,
                completed=True,
            )
        for number, amount in enumerate((4300, 4900)):
            record_asking_price(
                uuid5(NAMESPACE_URL, f"https://kapo.invalid/fixtures/supply/price/asking-{number}"),
                version=1,
                category_id=category,
                amount_cents=amount,
                visible=True,
            )
