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
    COMMERCE_FAKE_PAYMENTS=True,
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


def ship(order_id):
    # The seller created the parcel in Packeta and enters its number.
    orders.retry_shipment(seller, order_id, {"tracking_number": "Z 123 456 7890"})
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

# Packeta needs no parcel size in KAPO: the seller creates the parcel in Packeta.
accepted = orders.decide(seller, order.pk, {"decision": "accept"})
assert accepted.status == "accepted" and LISTINGS[str(item)]["hold_id"] == str(order.pk)
shipment = Shipment.objects.get(pk=order.pk)
assert shipment.registration == "not_started" and shipment.weight_g is None
assert shipment.handover == "not_ready" and SimulatedParcel.objects.count() == 0
assert orders.register_shipment(order.pk).registration == "not_started"
problem(409, lambda: orders.label(seller, order.pk))
problem(409, lambda: orders.report_handover(seller, order.pk))
view = orders.serialize(accepted, seller)
assert view["recipient"]["email"] == "jana@example.test"
assert view["shipment"]["instructions"] == "packeta_app"
assert not view["shipment"]["label_available"]
again = orders.decide(seller, order.pk, {"decision": "accept"})
assert again.status == "accepted" and Shipment.objects.count() == 1

# The seller returns with the Packeta number; until then the order just waits.
problem(403, lambda: orders.retry_shipment(buyer, order.pk, {"tracking_number": "Z1234567890"}))
missing = problem(422, lambda: orders.retry_shipment(seller, order.pk, {}))
assert missing.body["field_errors"] == {"tracking_number": ["required"]}
wrong = problem(422, lambda: orders.retry_shipment(seller, order.pk, {"tracking_number": "123"}))
assert wrong.body["field_errors"] == {"tracking_number": ["invalid_tracking_number"]}
ship(order.pk)
ship(order.pk)  # replay
orders.retry_shipment(seller, order.pk, {"tracking_number": "z1234567891"})  # typo fixed
shipment = Shipment.objects.get(pk=order.pk)
assert shipment.registration == "registered" and shipment.tracking_number == "Z1234567891"
assert shipment.handover == "awaiting_handover" and SimulatedParcel.objects.count() == 0
assert [row.action for row in shipment.history.order_by("number")] == ["confirm", "confirm"]
problem(409, lambda: orders.label(seller, order.pk))
problem(409, lambda: orders.decide(seller, order.pk, {"decision": "decline"}))
assert MESSAGES[f"order:{order.pk}:outcome"]["card"]["status"] == "accepted"
assert MESSAGES[f"order:{order.pk}:request"]["card"]["status"] == "accepted"
assert not Notice.objects.filter(delivered_at__isnull=True).exists()

buyer_view = orders.serialize(accepted, buyer)
assert buyer_view["shipment"]["tracking_number"] and "drop_off_code" not in buyer_view["shipment"]
seller_view = orders.serialize(accepted, seller)
assert seller_view["recipient"] == RECIPIENT
problem(404, lambda: orders.report_handover(outsider, order.pk))
problem(403, lambda: orders.report_handover(buyer, order.pk))
orders.report_handover(seller, order.pk)
other = {"tracking_number": "Z9999999999"}
late = problem(409, lambda: orders.retry_shipment(seller, order.pk, other))
assert late.body["code"] == "ALREADY_HANDED_OVER"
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
for parcel in ({}, PARCEL | {"weight_g": 9000}):
    problem(422, lambda: orders.decide(seller, order.pk, {"decision": "accept", "parcel": parcel}))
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
ship(order.pk)
problem(403, lambda: orders.cancel_order(buyer, order.pk))
problem(404, lambda: orders.cancel_order(outsider, order.pk))
cancelled = orders.cancel_order(seller, order.pk)
assert cancelled.status == "cancelled" and cancelled.status_reason == "seller_cancelled"
assert orders.cancel_order(seller, order.pk).status == "cancelled"  # replay
shipment = Shipment.objects.get(pk=order.pk)
assert shipment.registration == "cancelled" and not shipment.label_pdf
# The seller's own Packeta parcel is not withdrawn by KAPO; only the confirmation is logged.
assert [row.action + ":" + row.outcome for row in shipment.history.order_by("number")] == [
    "confirm:registered",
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
ship(kept.pk)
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


def test_cart_groups_sellers_and_any_change_needs_a_new_confirmation():
    run_probe(
        """
from kapo import cart

second_seller = uuid4()
lamp, chair, vase = listing(12000), listing(5000), listing(3000)
LISTINGS[str(vase)]["seller_id"] = str(second_seller)

empty = cart.cart_quote(buyer)
assert not empty["ready"] and empty["quote_hash"] is None and empty["items"] == []
for item in (lamp, chair, vase):
    cart.add_item(buyer, item)
cart.add_item(buyer, lamp)  # adding twice keeps one line
quote = cart.cart_quote(buyer)
assert [row["seller_id"] for row in quote["items"]] == [str(seller)] * 2 + [str(second_seller)]
assert quote["items"][0]["seller_name"] == "predajca"
assert not quote["ready"] and quote["quote_hash"] is None  # delivery not chosen yet

problem(409, lambda: cart.add_item(seller, lamp))  # own listing
problem(409, lambda: cart.choose_delivery(buyer, lamp, "packeta", "teleport"))
problem(404, lambda: cart.choose_delivery(outsider, lamp, "packeta", "pickup_point"))
for item in (lamp, chair, vase):
    cart.choose_delivery(buyer, item, "packeta", "pickup_point")
ready = cart.cart_quote(buyer)
assert ready["ready"] and ready["quote_hash"]
totals = ready["totals"]
assert totals["item_cents"] == 20000
assert totals["total_cents"] == sum(row["terms"]["total_cents"] for row in ready["items"])
assert totals["total_cents"] == totals["item_cents"] + totals["shipping_cents"]
assert cart.cart_quote(buyer)["quote_hash"] == ready["quote_hash"]  # stable on reread
assert cart.cart_quote(other_buyer)["items"] == []  # buyers never see each other

# A price change, a sold item or a removed listing each give new totals and a new hash.
LISTINGS[str(chair)]["price_cents"] = 5500
repriced = cart.cart_quote(buyer)
assert repriced["quote_hash"] != ready["quote_hash"]
assert repriced["totals"]["item_cents"] == 20500
LISTINGS[str(vase)].update(purchase_eligible=False, availability="sold")
sold = cart.cart_quote(buyer)
assert sold["unavailable"] == [{"listing_id": str(vase), "reason": "SOLD", "title": "Lamp"}]
assert len(sold["items"]) == 2 and sold["totals"]["item_cents"] == 17500
assert sold["ready"] and sold["quote_hash"] != repriced["quote_hash"]
del LISTINGS[str(chair)]
removed = cart.cart_quote(buyer)
assert {row["reason"] for row in removed["unavailable"]} == {"SOLD", "REMOVED"}

# Removing an item bumps the version even when the totals come back the same.
before = cart.cart_quote(buyer)
cart.remove_item(buyer, vase)
after = cart.cart_quote(buyer)
assert after["version"] == before["version"] + 1 and after["quote_hash"] != before["quote_hash"]
cart.remove_item(buyer, vase)  # replay changes nothing
assert cart.cart_quote(buyer)["version"] == after["version"]
"""
    )


def test_paid_checkout_holds_charges_once_and_refunds_a_declined_order():
    run_probe(
        """
from kapo import cart, checkout, payments
from kapo.models import CheckoutAttempt, FakePayment

def prepared(*items, actor=buyer):
    for item in items:
        cart.add_item(actor, item)
        cart.choose_delivery(actor, item, "packeta", "pickup_point")
    quote = cart.cart_quote(actor)
    return {
        "quote_hash": quote["quote_hash"],
        "deliveries": {str(item): {"point_id": POINT} for item in items},
        "recipient": RECIPIENT,
    }, quote

lamp, chair = listing(12000), listing(5000)
body, quote = prepared(lamp, chair)

# Stale consent: a price change after the quote starts no payment and holds nothing.
LISTINGS[str(chair)]["price_cents"] = 5100
stale = problem(409, lambda: checkout.start(buyer, "k-stale", body))
assert stale.body["code"] == "TERMS_CHANGED"
assert not FakePayment.objects.exists() and LISTINGS[str(lamp)]["hold_id"] is None
body["quote_hash"] = stale.body["action"]["quote"]["quote_hash"]

missing = dict(body, deliveries={})
assert problem(422, lambda: checkout.start(buyer, "k-missing", missing)).body["field_errors"]

attempt, created = checkout.start(buyer, "k-1", body)
assert created and attempt.status == "paid"
assert attempt.total_cents == quote["totals"]["total_cents"] + 100  # the repriced chair
assert FakePayment.objects.get().amount_cents == attempt.total_cents
again, created_again = checkout.start(buyer, "k-1", body)
assert again.pk == attempt.pk and not created_again and FakePayment.objects.count() == 1
problem(409, lambda: checkout.start(buyer, "k-1", dict(body, recipient={})))
paid = list(attempt.orders.order_by("item_cents"))
assert [o.item_cents for o in paid] == [5100, 12000]
assert all(LISTINGS[str(o.listing_id)]["hold_id"] == str(o.pk) for o in paid)
assert cart.cart_quote(buyer)["items"] == []
problem(404, lambda: checkout.get(other_buyer, attempt.pk))
assert checkout.serialize(attempt)["simulated_payment"]
assert orders.serialize(paid[0], buyer)["payment"]["paid"]

# Accepting a paid order reuses its hold; declining one releases it and refunds in full.
accepted = orders.decide(seller, paid[1].pk, ACCEPT)
assert accepted.status == "accepted" and LISTINGS[str(lamp)]["hold_id"] == str(paid[1].pk)
declined = orders.decide(seller, paid[0].pk, {"decision": "decline"})
declined.refresh_from_db()
assert declined.status == "declined" and declined.refunded_at and not declined.refund_pending
assert LISTINGS[str(chair)]["hold_id"] is None
assert FakePayment.objects.get().refunded_cents == declined.total_cents
assert orders.refund_ended_orders() == 0  # nothing left; a replay refunds nothing more

# A declined card releases every hold; another buyer can then pay.
vase = listing(3000)
body, _ = prepared(vase, actor=other_buyer)
from kapo.models import SimulatedFault
SimulatedFault.objects.create(kind="payment_declined")
failed, _ = checkout.start(other_buyer, "k-2", body)
assert failed.status == "failed" and failed.failure == "PAYMENT_CARD_DECLINED"
assert LISTINGS[str(vase)]["hold_id"] is None and not failed.orders.exists()

# A lost provider answer keeps the hold; reconciliation finds the payment and finishes once.
body, _ = prepared(vase, actor=other_buyer)
SimulatedFault.objects.create(kind="payment_unknown")
unknown, _ = checkout.start(other_buyer, "k-3", body)
assert unknown.status == "unknown" and LISTINGS[str(vase)]["hold_id"] is not None
assert not unknown.orders.exists()
assert checkout.reconcile() == 1
unknown.refresh_from_db()
assert unknown.status == "paid" and unknown.orders.count() == 1
assert checkout.reconcile() == 0

# An item sold meanwhile fails the reservation and holds nothing else.
pot, held = listing(2000), listing(2500)
body, _ = prepared(pot, held)
LISTINGS[str(held)].update(hold_id="someone-else")
blocked, _ = checkout.start(buyer, "k-4", body)
assert blocked.status == "failed" and blocked.failure == "ITEM_UNAVAILABLE"
assert LISTINGS[str(pot)]["hold_id"] is None and FakePayment.objects.count() == 2
"""
    )


def test_inspection_dispute_and_seller_transfer_of_paid_orders():
    run_probe(
        """
from datetime import timedelta
from django.utils import timezone
from kapo import cart, checkout, inspection
from kapo.models import FakePayment, FakeTransfer

staff = uuid4()
def grant(*, actor, **kwargs):
    if actor != staff:
        raise ApiProblem(403, "NOT_AUTHORIZED", "No grant.")
inspection.require_identity_grant = grant

def paid_order(price):
    item = listing(price)
    cart.add_item(buyer, item)
    cart.choose_delivery(buyer, item, "packeta", "pickup_point")
    quote = cart.cart_quote(buyer)
    body = {"quote_hash": quote["quote_hash"], "recipient": RECIPIENT,
            "deliveries": {str(item): {"point_id": POINT}}}
    attempt, _ = checkout.start(buyer, str(uuid4()), body)
    order = attempt.orders.get()
    orders.decide(seller, order.pk, ACCEPT)
    ship(order.pk)
    return order

# Receipt needs the parcel to have left the seller; it starts the window once.
kept = paid_order(10000)
early = problem(409, lambda: inspection.confirm_receipt(buyer, kept.pk))
assert early.body["code"] == "NOT_SHIPPED"
orders.report_handover(seller, kept.pk)
problem(403, lambda: inspection.confirm_receipt(seller, kept.pk))
problem(404, lambda: inspection.confirm_receipt(outsider, kept.pk))
first = inspection.confirm_receipt(buyer, kept.pk)
assert first.inspection_ends_at - first.delivered_at == timedelta(hours=24)
assert inspection.confirm_receipt(buyer, kept.pk).inspection_ends_at == first.inspection_ends_at
assert inspection.release_payouts() == 0  # window still running

# Early acceptance transfers the seller share once: item minus the 3% commission.
inspection.accept(buyer, kept.pk)
kept.refresh_from_db()
assert kept.paid_out_at and FakeTransfer.objects.get().amount_cents == 9700
assert inspection.release_payouts() == 0 and FakeTransfer.objects.count() == 1
assert orders.serialize(kept, buyer)["protection"]["buyer_accepted_at"]
problem(409, lambda: inspection.open_dispute(buyer, kept.pk, {"reason": "damaged",
                                                               "details": "Arrived broken."}))

# A dispute before the deadline blocks the transfer even after the window ends.
disputed = paid_order(8000)
orders.report_handover(seller, disputed.pk)
problem(409, lambda: inspection.open_dispute(buyer, disputed.pk,
                                             {"reason": "damaged", "details": "Too early."}))
inspection.confirm_receipt(buyer, disputed.pk)
problem(422, lambda: inspection.open_dispute(buyer, disputed.pk, {"reason": "damaged"}))
inspection.open_dispute(buyer, disputed.pk, {"reason": "damaged", "details": "The lid is cracked."})
inspection.open_dispute(buyer, disputed.pk, {"reason": "other", "details": "Replayed later."})
problem(409, lambda: inspection.accept(buyer, disputed.pk))
ended = timezone.now() - timedelta(minutes=1)
Order.objects.filter(pk=disputed.pk).update(inspection_ends_at=ended)
assert inspection.release_payouts() == 0
assert [row["reason"] for row in inspection.open_disputes(staff)] == ["damaged"]
problem(403, lambda: inspection.open_disputes(buyer))
problem(403, lambda: inspection.resolve_dispute(seller, disputed.pk,
                                                {"outcome": "released", "note": "x"}))
refunded = inspection.resolve_dispute(staff, disputed.pk,
                                      {"outcome": "refunded", "note": "Photos show damage."})
assert refunded.refunded_at and not refunded.refund_pending
payment = FakePayment.objects.get(reference=refunded.checkout_attempt.payment_ref)
assert payment.refunded_cents == refunded.total_cents
assert inspection.release_payouts() == 0 and FakeTransfer.objects.count() == 1
assert inspection.open_disputes(staff) == []

# Without acceptance or dispute the transfer waits for the window to end.
waited = paid_order(5000)
orders.report_handover(seller, waited.pk)
inspection.confirm_receipt(buyer, waited.pk)
assert inspection.release_payouts() == 0
Order.objects.filter(pk=waited.pk).update(inspection_ends_at=timezone.now())
assert inspection.release_payouts() == 1 and FakeTransfer.objects.count() == 2
"""
    )


def test_buyer_reviews_completed_orders_once_and_builds_seller_reputation():
    run_probe(
        """
from datetime import timedelta
from django.utils import timezone
from kapo import inspection, reviews
from kapo.models import Review

def accepted(price=5000, actor=buyer):
    (order, _), _ = request(listing(price), actor=actor)
    orders.decide(seller, order.pk, ACCEPT)
    ship(order.pk)
    return Order.objects.get(pk=order.pk)

def completed(price=5000, actor=buyer):
    order = accepted(price, actor)
    orders.report_handover(seller, order.pk)
    return inspection.confirm_receipt(actor, order.pk)

empty = reviews.page(seller)
assert empty["items"] == [] and empty["next_cursor"] is None
assert empty["reputation"] == {"review_count": 0, "average_rating": None, "completed_sales": 0}

# Not yet received: neither a sale nor reviewable; receipt needs the parcel to leave.
waiting = accepted()
problem(409, lambda: inspection.confirm_receipt(buyer, waiting.pk))
ok = {"rating": 5, "text": "Ok"}
blocked = problem(409, lambda: reviews.create_review(buyer, waiting.pk, ok))
assert blocked.body["code"] == "ORDER_NOT_COMPLETED"
assert not orders.serialize(waiting, buyer)["completed"]

# A historical completed order counts before anyone reviews it; cancelled ones never do.
old = completed()
cancelled = accepted()
orders.cancel_order(seller, cancelled.pk)
refunded = completed()
Order.objects.filter(pk=refunded.pk).update(refunded_at=timezone.now())
assert reviews.reputation(seller)["completed_sales"] == 1
assert orders.serialize(old, buyer)["completed"] and orders.serialize(old, buyer)["review"] is None

problem(404, lambda: reviews.create_review(outsider, old.pk, {"rating": 4, "text": "x"}))
problem(403, lambda: reviews.create_review(seller, old.pk, {"rating": 4, "text": "x"}))
bad = problem(422, lambda: reviews.create_review(buyer, old.pk, {"rating": 6, "text": " "}))
assert set(bad.body["field_errors"]) == {"rating", "text"}
problem(422, lambda: reviews.create_review(buyer, old.pk, {"rating": True, "text": "x"}))

review, created = reviews.create_review(buyer, old.pk, {"rating": 4, "text": " Fast and kind. "})
assert created and review.text == "Fast and kind."
again, created = reviews.create_review(buyer, old.pk, {"rating": 4, "text": "Fast and kind."})
assert again.pk == review.pk and not created
changed = problem(409, lambda: reviews.create_review(buyer, old.pk, {"rating": 1, "text": "No"}))
assert changed.body["code"] == "ALREADY_REVIEWED"

# A concurrent first submission that passed the existence check still stores one
# review: the unique order refuses the second insert, which then replays the first.
racing = completed(actor=other_buyer)
original = Review.objects.filter
class Unseen:
    def first(self):
        return None
Review.objects.filter = lambda **kw: Unseen() if set(kw) == {"order"} else original(**kw)
first, made = reviews.create_review(other_buyer, racing.pk, {"rating": 2, "text": "Slow."})
second, made_again = reviews.create_review(other_buyer, racing.pk, {"rating": 2, "text": "Slow."})
Review.objects.filter = original
assert made and not made_again and first.pk == second.pk
assert Review.objects.filter(order=racing).count() == 1

third = completed()
reviews.create_review(buyer, third.pk, {"rating": 5, "text": "Great."})
summary = reviews.reputation(seller)
assert summary == {"review_count": 3, "average_rating": 3.67, "completed_sales": 3}

# Newest first, paged by cursor; authors use their public names.
Review.objects.filter(order=old).update(created_at=timezone.now() - timedelta(days=2))
first_page = reviews.page(seller, limit=2)
assert [row["text"] for row in first_page["items"]] == ["Great.", "Slow."]
assert first_page["items"][0]["author_name"] == "kupujuci"
assert first_page["profile_name"] == "predajca" and first_page["reputation"] == summary
rest = reviews.page(seller, first_page["next_cursor"], limit=2)
assert [row["text"] for row in rest["items"]] == ["Fast and kind."] and rest["next_cursor"] is None
problem(422, lambda: reviews.page(seller, "nonsense"))
assert orders.serialize(third, buyer)["review"]["rating"] == 5

# In-person pickup without an online order: reviewable once per chat in which both
# wrote, for a listing that offers pickup and was not bought online.
from uuid import uuid4 as new_id
pickup_listing, ship_only = listing(options=("pickup",)), listing(options=("shipping",))
chats = {"pickup": str(new_id()), "ship": str(new_id()), "bought": str(new_id())}
CANDIDATES = [
    {"conversation_id": chats["pickup"], "listing_id": str(pickup_listing),
     "listing_title": "Lamp", "buyer_name": "kupujuci"},
    {"conversation_id": chats["ship"], "listing_id": str(ship_only),
     "listing_title": "Lamp", "buyer_name": "kupujuci"},
    {"conversation_id": chats["bought"], "listing_id": str(third.listing_id),
     "listing_title": "Lamp", "buyer_name": "kupujuci"},
]
clients.pickup_candidates = lambda b, s: CANDIDATES if (b, s) == (buyer, seller) else []
options = reviews.review_options(buyer, seller)
assert options["orders"] == []
assert [row["conversation_id"] for row in options["pickups"]] == [chats["pickup"]]
assert reviews.review_options(seller, seller)["pickups"] == []
assert reviews.review_options(outsider, seller) == {"orders": [], "pickups": []}
pickup = {"conversation_id": chats["pickup"], "rating": 5, "text": "Met at the station."}
assert problem(422, lambda: reviews.create_pickup_review(buyer, seller, pickup)).body[
    "code"] == "PICKUP_NOT_CONFIRMED"
confirmed = {**pickup, "picked_up_in_person": True}
for chat in ("ship", "bought"):
    assert problem(409, lambda: reviews.create_pickup_review(
        buyer, seller, {**confirmed, "conversation_id": chats[chat]})).body[
        "code"] == "PICKUP_NOT_ELIGIBLE"
assert problem(409, lambda: reviews.create_pickup_review(outsider, seller, confirmed)).body[
    "code"] == "PICKUP_NOT_ELIGIBLE"
made, created = reviews.create_pickup_review(buyer, seller, confirmed)
assert created and made.order is None and made.buyer_id == buyer
replay, created = reviews.create_pickup_review(buyer, seller, confirmed)
assert replay.pk == made.pk and not created
assert problem(409, lambda: reviews.create_pickup_review(
    buyer, seller, {**confirmed, "rating": 1})).body["code"] == "ALREADY_REVIEWED"
assert reviews.review_options(buyer, seller)["pickups"] == []
shown = reviews.page(seller)
assert shown["items"][0]["source"] == "pickup" and shown["items"][0]["author_name"] == "kupujuci"
assert shown["items"][0]["transaction_item_id"] is None
assert shown["reputation"]["review_count"] == 4
"""
    )
