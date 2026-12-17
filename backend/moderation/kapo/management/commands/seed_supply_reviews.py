"""Record review outcomes for the reserved local supply fixtures."""

import os
from time import monotonic, sleep
from uuid import NAMESPACE_URL, uuid5

from django.core.management.base import BaseCommand, CommandError

from ...decisions import decide_as_staff
from ...models.cases import ModerationCase, Status


class Command(BaseCommand):
    help = "Approve and reject the reserved Marketplace fixtures."

    def handle(self, *args, **options):
        if os.environ.get("APP_ENV") != "local" or os.environ.get("PROVIDER_MODE") != "fake":
            raise CommandError("Moderation fixtures require the local fake-provider profile.")
        staff = uuid5(NAMESPACE_URL, "https://kapo.invalid/fixtures/identity/moderator")
        seller = uuid5(NAMESPACE_URL, "https://kapo.invalid/fixtures/identity/seller-one")
        deadline = monotonic() + 45
        for label, outcome in (
            ("approved", "approved"),
            ("rejected", "rejected"),
            ("demo", "approved"),
        ):
            listing = uuid5(NAMESPACE_URL, f"https://kapo.invalid/fixtures/supply/{label}")
            while monotonic() < deadline:
                case = (
                    ModerationCase.objects.filter(listing_id=listing, seller_id=seller)
                    .order_by("created_at")
                    .first()
                )
                if case is not None:
                    break
                sleep(1)
            else:
                raise CommandError("The fixture submission has not reached Moderation.")
            if case.status in {Status.PENDING, Status.REVIEW_REQUIRED}:
                decide_as_staff(
                    case.pk,
                    revision_id=case.revision_id,
                    staff_actor=staff,
                    if_match=str(case.version),
                    idempotency_key=f"seed-{label}",
                    rule_version=case.rule_version,
                    outcome=outcome,
                    reason="Synthetic local review fixture.",
                )
