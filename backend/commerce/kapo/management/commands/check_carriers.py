"""Check carrier settings against the carriers' APIs without creating any parcel.

Prints, per carrier: whether credentials are set, whether the API accepts them,
how many pickup locations the point source returns and which delivery services
checkout offers. For Packeta it also lists the Slovak home-delivery carrier IDs.
"""

from django.conf import settings
from django.core.management.base import BaseCommand

from kapo import points, rates
from kapo.carriers import CarrierRejected, CarrierUnavailable, adapter


def _packeta_home_carriers() -> list[str]:
    url = (
        f"{settings.PACKETA_POINTS_URL.rstrip('/')}/{settings.PACKETA_API_KEY}/carrier/json?lang=en"
    )
    data = points._download(url)
    rows = data.get("data", data) if isinstance(data, dict) else data
    found = []
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict) or str(row.get("country", "")).lower() != "sk":
            continue
        if str(row.get("pickupPoints", "")).lower() in {"true", "1"}:
            continue
        found.append(f"{row.get('id')} {row.get('name', '')}".strip())
    return found


class Command(BaseCommand):
    help = "Check Packeta and GLS settings without creating a parcel."

    def handle(self, *args, **options):
        failures = 0
        card = rates.rate_card()
        label = f"{card.version} ({'test' if card.test else 'live'})" if card else "none"
        self.stdout.write(f"Price list: {label}")
        if settings.COMMERCE_CARRIER_SIMULATION:
            self.stdout.write("Profile: SIMULATED carriers (test profile, no carrier is called)")
        configured = {
            "packeta": bool(settings.PACKETA_API_KEY and settings.PACKETA_API_PASSWORD),
            "gls": bool(
                settings.GLS_USERNAME and settings.GLS_PASSWORD and settings.GLS_CLIENT_NUMBER
            ),
        }
        for carrier in ("packeta", "gls"):
            self.stdout.write(f"\n{carrier.upper()}")
            if carrier == "gls":
                self.stdout.write(f"  API: {settings.GLS_API_URL}")
            if not configured[carrier] and not settings.COMMERCE_CARRIER_SIMULATION:
                self.stdout.write("  credentials: missing, no service is offered")
            else:
                try:
                    result = adapter(
                        carrier, simulated=settings.COMMERCE_CARRIER_SIMULATION
                    ).check_access()
                    self.stdout.write(f"  credentials: OK, {result}")
                except (CarrierRejected, CarrierUnavailable) as error:
                    failures += 1
                    self.stdout.write(f"  credentials: FAILED, {error}")
            try:
                rows = points.all_points(carrier)
                lockers = sum(1 for row in rows if row["kind"] == "locker")
                self.stdout.write(
                    f"  pickup locations: {len(rows) - lockers} points, {lockers} lockers"
                )
            except points.PointsUnavailable as error:
                self.stdout.write(f"  pickup locations: unavailable ({error})")
            if carrier == "packeta" and configured["packeta"]:
                home = settings.PACKETA_SK_HOME_CARRIER_ID or "missing"
                self.stdout.write(f"  PACKETA_SK_HOME_CARRIER_ID: {home}")
                try:
                    for row in _packeta_home_carriers():
                        self.stdout.write(f"    Slovak address carrier: {row}")
                except points.PointsUnavailable as error:
                    self.stdout.write(f"    carrier list unavailable ({error})")
                if not settings.PACKETA_ESHOP:
                    self.stdout.write("  PACKETA_ESHOP: missing (sender label from client section)")
        offers = rates.offered_services({"fulfillment_options": ["shipping"]})
        self.stdout.write("\nCheckout offers:")
        for offer in offers:
            self.stdout.write(
                f"  {offer['carrier']}.{offer['service']}: EUR {offer['price_cents'] / 100:.2f}"
            )
        if not offers:
            self.stdout.write("  nothing (credentials or prices missing)")
        if failures:
            raise SystemExit(1)
