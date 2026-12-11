"""Deliver queued Messaging notices and reconcile shipments with an unknown outcome."""

import time
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import OperationalError, close_old_connections
from django.utils import timezone

from kapo import checkout, inspection, orders
from kapo.models import Handover, Registration, Shipment

TRACK_EVERY = timedelta(minutes=30)


def run_once() -> int:
    work = orders.deliver_notices()
    stale = timezone.now() - timedelta(seconds=30)
    pending = Shipment.objects.filter(
        registration__in=[Registration.UNKNOWN, Registration.NOT_STARTED, Registration.SUBMITTING],
        updated_at__lte=stale,
        order__status="accepted",
    )
    # Packeta parcels are created by the seller in Packeta and confirmed by its number.
    pending = pending.exclude(carrier="packeta").values_list("pk", flat=True)[:10]
    for order_id in pending:
        Shipment.objects.filter(pk=order_id).update(updated_at=timezone.now())
        orders.register_shipment(order_id)
        work += 1
    work += orders.release_cancelled_holds()
    work += orders.refund_ended_orders()
    work += inspection.release_payouts()
    work += checkout.reconcile()
    # Parcels awaiting carrier confirmation are read every half hour, so both sides see
    # the handover without pressing refresh.
    due = (
        Shipment.objects.filter(
            registration=Registration.REGISTERED,
            simulated=False,
            order__status="accepted",
            handover__in=[Handover.AWAITING, Handover.SELLER_REPORTED],
        )
        .exclude(carrier="packeta")  # Tracked on Packeta's public page.
        .exclude(last_tracked_at__gt=timezone.now() - TRACK_EVERY)
        .order_by("last_tracked_at")[:5]
    )
    for shipment in due:
        orders.track_shipment(shipment)
    return work


class Command(BaseCommand):
    help = "Deliver order messages and reconcile carrier registrations."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")

    def handle(self, *args, **options):
        while True:
            close_old_connections()
            try:
                work = run_once()
            except OperationalError:
                work = 0
            if options["once"]:
                return
            time.sleep(1 if work else 5)
