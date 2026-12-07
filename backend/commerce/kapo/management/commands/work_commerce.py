"""Deliver queued Messaging notices and reconcile shipments with an unknown outcome."""

import time
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import OperationalError, close_old_connections
from django.utils import timezone

from kapo import orders
from kapo.models import Registration, Shipment


def run_once() -> int:
    work = orders.deliver_notices()
    stale = timezone.now() - timedelta(seconds=30)
    pending = Shipment.objects.filter(
        registration__in=[Registration.UNKNOWN, Registration.NOT_STARTED, Registration.SUBMITTING],
        updated_at__lte=stale,
        order__status="accepted",
    )
    # Packeta cannot be searched by reference, so an unknown Packeta outcome waits for an
    # explicit seller retry instead of an automatic one.
    pending = pending.exclude(
        carrier="packeta", simulated=False, registration=Registration.UNKNOWN
    ).values_list("pk", flat=True)[:10]
    for order_id in pending:
        Shipment.objects.filter(pk=order_id).update(updated_at=timezone.now())
        orders.register_shipment(order_id)
        work += 1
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
