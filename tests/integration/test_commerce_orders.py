"""Single-item purchase requests against the labeled simulated carriers.

Commerce runs on a disposable SQLite database. Marketplace, Identity and Messaging are
replaced by in-process fakes that keep the same contracts: a reservation is one hold per
listing, replayed by its hold id. No carrier is contacted.
"""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

SETUP = """
import json
from uuid import UUID, uuid4

import django
from django.conf import settings
from django.core.management import call_command
from kapo_support.http import ApiProblem

settings.configure(
    SECRET_KEY="disposable-commerce-fixture",
    INSTALLED_APPS=["kapo", "kapo_support"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
    DEFAULT_AUTO_FIELD="django.db.models.BigAutoField",
    USE_TZ=True,
    COMMERCE_GATEWAY_KEY="fixture-gateway-commerce-key",
    MARKETPLACE_COMMERCE_KEY="m",
    MESSAGING_COMMERCE_KEY="g",
    COMMERCE_IDENTITY_KEY="",
    COMMERCE_CARRIER_SIMULATION=True,
    COMMERCE_RATE_CARD=None,
    GLS_POINT_SOURCE="test",
    PACKETA_API_KEY="",
    PACKETA_API_PASSWORD="",
    PACKETA_SK_HOME_CARRIER_ID="",
    GLS_USERNAME="",
    GLS_PASSWORD="",
    GLS_CLIENT_NUMBER="",
)
django.setup()
call_command("migrate", verbosity=0)
call_command("makemigrations", "kapo", check=True, dry_run=True, verbosity=0)

from kapo import clients, orders
from kapo.models import Notice, Order, Shipment, SimulatedFault, SimulatedParcel

seller, buyer, other_buyer, outsider = uuid4(), uuid4(), uuid4(), uuid4()
LISTINGS = {}
MESSAGES = {}


def listing(price=12000, options=("shipping", "pickup")):
    listing_id = str(uuid4())
    LISTINGS[listing_id] = {
        "listing_id": listing_id, "seller_id": str(seller), "revision_id": str(uuid4()),
        "version": 1, "title": "Lamp", "price_cents": price, "location": "Bratislava",
        "image_url": "", "fulfillment_options": list(options), "purchase_eligible": True,
        "availability": "available", "hold_id": None,
    }
    return UUID(listing_id)


def fake_marketplace(method, path, payload=None):
    parts = path.strip("/").split("/")
    row = LISTINGS.get(parts[4])
    if row is None:
        return 404, {"code": "LISTING_NOT_FOUND"}
    if method == "GET":
        return 200, dict(row)
    if parts[-1] == "reservations":
        if row["hold_id"] == payload["hold_id"]:
            return 200, dict(row)
        if row["hold_id"] or not row["purchase_eligible"]:
            return 409, {"code": "LISTING_UNAVAILABLE"}
        if payload["price_cents"] != row["price_cents"]:
            return 409, {"code": "TERMS_CHANGED"}
        row.update(hold_id=payload["hold_id"], availability="reserved", purchase_eligible=False)
        return 200, dict(row)
    if parts[-1] == "release":
        if row["hold_id"] == parts[-2]:
            row.update(hold_id=None, availability="available", purchase_eligible=True)
        return 200, dict(row)
    raise AssertionError(path)


def fake_message(payload):
    current = MESSAGES.get(payload["dedup_key"])
    if current is None or payload["card_revision"] > current["card_revision"]:
        MESSAGES[payload["dedup_key"]] = payload
    return True


clients.marketplace = fake_marketplace
clients.post_system_message = fake_message
clients.display_names = lambda *ids: {str(seller): "predajca", str(buyer): "kupujuci"}


def problem(status, operation):
    try:
        operation()
    except ApiProblem as error:
        assert error.status == status, (error.status, error.body)
        return error
    raise AssertionError(f"Expected {status}")


POINT = "9100101"
RECIPIENT = {"first_name": "Jana", "last_name": "Testova", "email": "jana@example.test"}


def request(listing_id, actor=buyer, key=None, carrier="packeta", service="pickup_point",
            recipient=RECIPIENT, point=POINT):
    quote = orders.quote(actor, listing_id, carrier, service)
    body = {
        "listing_id": str(listing_id),
        "quote_hash": quote["quote_hash"],
        "delivery": {"carrier": carrier, "service": service}
        | ({"point_id": point} if point else {}),
        "recipient": recipient,
    }
    return orders.create_order(actor, key or str(uuid4()), body), body


PARCEL = {"weight_g": 900, "length_cm": 30, "width_cm": 20, "height_cm": 10}
ACCEPT = {"decision": "accept", "parcel": PARCEL}
"""


def run_probe(scenario: str) -> None:
    paths = (ROOT / "backend/commerce", ROOT / "packages/service-support")
    result = subprocess.run(
        [sys.executable, "-c", SETUP + scenario],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": os.pathsep.join(map(str, paths))},
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert result.returncode == 0, result.stderr


def test_checkout_offers_priced_services_and_revalidates_terms():
    run_probe(
        """
item = listing()
options = orders.checkout_options(buyer, item)
assert options["purchase_possible"] and options["simulated_carriers"]
offered = {(row["carrier"], row["service"]) for row in options["services"]}
assert {("packeta", "pickup_point"), ("gls", "address")} <= offered
assert all(row["price_cents"] >= 0 for row in options["services"])
assert orders.checkout_options(seller, item)["unavailable_reason"] == "OWN_LISTING"
pickup_only = listing(options=("pickup",))
assert orders.checkout_options(buyer, pickup_only)["unavailable_reason"] == "NO_SHIPPING"

quote = orders.quote(buyer, item, "packeta", "pickup_point")
assert quote["total_cents"] == 12000 + quote["shipping_cents"] and quote["fee_cents"] == 0
body = {
    "listing_id": str(item), "quote_hash": quote["quote_hash"],
    "delivery": {"carrier": "packeta", "service": "pickup_point", "point_id": POINT},
    "recipient": RECIPIENT,
}
LISTINGS[str(item)]["price_cents"] = 13000
changed = problem(409, lambda: orders.create_order(buyer, "k-changed", body))
assert changed.body["code"] == "TERMS_CHANGED"
assert changed.body["action"]["quote"]["total_cents"] == 13000 + quote["shipping_cents"]
assert not Order.objects.exists()

invalid = problem(422, lambda: request(item, recipient={"first_name": "J"}, point="nope"))
assert set(invalid.body["field_errors"]) >= {"last_name", "email", "point_id"}
invalid = problem(422, lambda: request(item, service="locker", point="9100199",
                                         recipient={**RECIPIENT, "phone": "12"}))
assert invalid.body["field_errors"]["phone"] == ["invalid_phone"]
problem(409, lambda: request(item, actor=seller))
"""
    )


def test_request_is_idempotent_and_seller_accepts_with_packeta_point():
    run_probe(
        """
item = listing()
(order, created), body = request(item, key="double-click")
assert created and order.status == "awaiting_seller" and order.point_name
replay, again = orders.create_order(buyer, "double-click", body)
assert replay.pk == order.pk and not again
problem(409, lambda: orders.create_order(buyer, "double-click", body | {"quote_hash": "x"}))
duplicate = problem(409, lambda: request(item))
assert duplicate.body["code"] == "REQUEST_ALREADY_SENT"
assert Order.objects.count() == 1
assert {key.split(":")[-1] for key in MESSAGES} == {"request", "sent"}

seller_view = orders.serialize(order, seller)
assert "recipient" not in seller_view and seller_view["seller_amounts"]["commission_cents"] == 360
problem(404, lambda: orders.decide(outsider, order.pk, {"decision": "accept"}))
problem(403, lambda: orders.decide(buyer, order.pk, {"decision": "accept"}))
problem(422, lambda: orders.decide(seller, order.pk, {"decision": "accept", "parcel": {}}))
too_big = PARCEL | {"weight_g": 9000}
problem(422, lambda: orders.decide(seller, order.pk, {"decision": "accept", "parcel": too_big}))

accepted = orders.decide(seller, order.pk, {"decision": "accept", "parcel": PARCEL})
assert accepted.status == "accepted" and LISTINGS[str(item)]["hold_id"] == str(order.pk)
shipment = Shipment.objects.get(pk=order.pk)
assert shipment.registration == "registered" and shipment.tracking_number.startswith("Z")
assert shipment.drop_off_code and bytes(shipment.label_pdf).startswith(b"%PDF")
assert b"KAPO TEST LABEL" in bytes(shipment.label_pdf)
assert shipment.handover == "awaiting_handover"
again = orders.decide(seller, order.pk, {"decision": "accept", "parcel": PARCEL})
assert again.status == "accepted" and SimulatedParcel.objects.count() == 1
problem(409, lambda: orders.decide(seller, order.pk, {"decision": "decline"}))
assert MESSAGES[f"order:{order.pk}:outcome"]["card"]["status"] == "accepted"
assert MESSAGES[f"order:{order.pk}:request"]["card"]["status"] == "accepted"
assert not Notice.objects.filter(delivered_at__isnull=True).exists()

buyer_view = orders.serialize(accepted, buyer)
assert buyer_view["shipment"]["tracking_number"] and "drop_off_code" not in buyer_view["shipment"]
seller_view = orders.serialize(accepted, seller)
expected = {"first_name": "Jana", "last_name": "Testova", "city": "Bratislava"}
assert seller_view["recipient"] == expected
problem(404, lambda: orders.report_handover(outsider, order.pk))
problem(403, lambda: orders.report_handover(buyer, order.pk))
orders.report_handover(seller, order.pk)
orders.refresh_tracking(buyer, order.pk)
assert Shipment.objects.get(pk=order.pk).handover == "carrier_confirmed"
"""
    )


def test_one_buyer_wins_and_decline_creates_no_shipment():
    run_probe(
        """
item = listing()
(first, _), _ = request(item)
(second, _), _ = request(item, actor=other_buyer)
orders.decide(seller, first.pk, {"decision": "accept", "parcel": PARCEL})
second.refresh_from_db()
assert second.status == "unavailable" and second.status_reason == "sold_to_another_buyer"
lost = problem(409, lambda: orders.decide(seller, second.pk, ACCEPT))
assert lost.body["code"] == "ALREADY_DECIDED"
assert Shipment.objects.count() == 1 and LISTINGS[str(item)]["hold_id"] == str(first.pk)

# A competing acceptance that reaches Marketplace after the hold is refused there.
racing = listing()
(left, _), _ = request(racing)
(right, _), _ = request(racing, actor=other_buyer)
LISTINGS[str(racing)].update(hold_id=str(uuid4()), purchase_eligible=False)
refused = problem(409, lambda: orders.decide(seller, right.pk, ACCEPT))
assert refused.body["code"] == "ITEM_NOT_AVAILABLE"
right.refresh_from_db()
assert right.status == "unavailable" and not Shipment.objects.filter(pk=right.pk).exists()

spare = listing()
(declined, _), _ = request(spare)
result = orders.decide(seller, declined.pk, {"decision": "decline"})
assert result.status == "declined" and orders.decide(seller, declined.pk, {"decision": "decline"})
assert not Shipment.objects.filter(pk=declined.pk).exists()
assert LISTINGS[str(spare)]["hold_id"] is None and LISTINGS[str(spare)]["purchase_eligible"]
assert MESSAGES[f"order:{declined.pk}:outcome"]["card"]["status"] == "declined"
assert orders.checkout_options(other_buyer, spare)["purchase_possible"]
"""
    )


def test_gls_address_delivery_and_retry_after_timeout_creates_one_parcel():
    run_probe(
        """
item = listing()
address = {
    "first_name": "Peter", "last_name": "Testovaci", "phone": "0901 234 567",
    "street": "Hlavna", "house_number": "12/4", "city": "Kosice", "postal_code": "04001",
}
(order, _), _ = request(item, carrier="gls", service="address", recipient=address, point=None)
assert order.recipient["phone"] == "+421901234567" and order.recipient["postal_code"] == "040 01"
missing = problem(422, lambda: orders.decide(seller, order.pk, ACCEPT))
assert "sender.street" in missing.body["field_errors"]
sender = {"name": "Predajca", "phone": "0902000000", "street": "Mostova", "house_number": "3",
          "city": "Bratislava", "postal_code": "81102"}
SimulatedFault.objects.create(kind="timeout_after_create", remaining=1)
orders.decide(seller, order.pk, {"decision": "accept", "parcel": PARCEL, "sender": sender})
shipment = Shipment.objects.get(pk=order.pk)
assert shipment.registration == "unknown" and not shipment.tracking_number
problem(409, lambda: orders.label(seller, order.pk))
problem(403, lambda: orders.retry_shipment(buyer, order.pk))
orders.retry_shipment(seller, order.pk)
shipment.refresh_from_db()
assert shipment.registration == "registered" and shipment.tracking_number
assert SimulatedParcel.objects.filter(reference=order.number).count() == 1
assert [row.action + ":" + row.outcome for row in shipment.history.order_by("number")] == [
    "create:unknown", "lookup:registered",
]
assert orders.label(seller, order.pk).startswith(b"%PDF")
problem(404, lambda: orders.label(outsider, order.pk))
"""
    )


def test_seller_cancels_before_handover_and_the_item_returns_to_sale():
    run_probe(
        """
item = listing()
(order, _), _ = request(item)
orders.decide(seller, order.pk, ACCEPT)
assert Shipment.objects.get(pk=order.pk).registration == "registered"
problem(403, lambda: orders.cancel_order(buyer, order.pk))
problem(404, lambda: orders.cancel_order(outsider, order.pk))
cancelled = orders.cancel_order(seller, order.pk)
assert cancelled.status == "cancelled" and cancelled.status_reason == "seller_cancelled"
assert orders.cancel_order(seller, order.pk).status == "cancelled"  # replay
shipment = Shipment.objects.get(pk=order.pk)
assert shipment.registration == "cancelled" and not shipment.label_pdf
assert [row.action + ":" + row.outcome for row in shipment.history.order_by("number")] == [
    "create:registered", "cancel:cancelled",
]
assert LISTINGS[str(item)]["hold_id"] is None and not cancelled.hold_release_pending
assert MESSAGES[f"order:{order.pk}:cancelled"]["card"]["status"] == "cancelled"
assert MESSAGES[f"order:{order.pk}:outcome"]["card"]["status"] == "accepted"
problem(409, lambda: orders.label(seller, order.pk))
problem(409, lambda: orders.retry_shipment(seller, order.pk))
assert orders.register_shipment(order.pk).registration == "cancelled"
assert orders.checkout_options(other_buyer, item)["purchase_possible"]

# After the seller reports the handover the order can no longer be cancelled.
shipped = listing()
(kept, _), _ = request(shipped)
orders.decide(seller, kept.pk, ACCEPT)
orders.report_handover(seller, kept.pk)
refused = problem(409, lambda: orders.cancel_order(seller, kept.pk))
assert refused.body["code"] == "ALREADY_HANDED_OVER"

# A hold Marketplace could not release yet is released by a later pass.
later = listing()
(pending, _), _ = request(later)
orders.decide(seller, pending.pk, ACCEPT)
real_marketplace = clients.marketplace
def down(*args, **kwargs):
    raise clients.Unavailable()
clients.marketplace = down
assert orders.cancel_order(seller, pending.pk).hold_release_pending
clients.marketplace = real_marketplace
assert orders.release_cancelled_holds() == 1 and LISTINGS[str(later)]["hold_id"] is None
"""
    )
