"""Test profile only: make the simulated carrier lose its next response after creation."""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from kapo.models import SimulatedFault


class Command(BaseCommand):
    help = "Arm a simulated carrier timeout (requires COMMERCE_CARRIER_SIMULATION=1)."

    def add_arguments(self, parser):
        parser.add_argument("--count", type=int, default=1)

    def handle(self, *args, **options):
        if not settings.COMMERCE_CARRIER_SIMULATION:
            raise CommandError("Carrier faults exist only in the simulated test profile.")
        fault, _ = SimulatedFault.objects.get_or_create(kind="timeout_after_create")
        fault.remaining = max(0, options["count"])
        fault.save(update_fields=["remaining"])
        self.stdout.write(f"Armed {fault.remaining} simulated timeout(s) after parcel creation.")
