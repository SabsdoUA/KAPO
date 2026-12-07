"""Delivery services that can be offered, their prices and KAPO's fee rule.

A service is offered only when the item ships, the carrier can be called in this
profile and KAPO's price list gives it a price. Buyers pay the item price and the
delivery price. KAPO's 3% commission is charged to the seller on the item value,
excluding shipping, so the buyer fee is zero under the current rule.
"""

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings

FEE_POLICY_VERSION = "kapo-commission-3pct-v1"
COMMISSION_BPS = 300
BUYER_FEE_CENTS = 0
TEST_RATE_CARD = Path(__file__).with_name("test_rate_card.json")
# KAPO's own buyer prices; COMMERCE_RATE_CARD (JSON or a file path) replaces them.
DEFAULT_RATE_CARD = Path(__file__).with_name("rate_card.json")

SERVICES = (
    ("packeta", "pickup_point"),
    ("packeta", "locker"),
    ("packeta", "address"),
    ("gls", "pickup_point"),
    ("gls", "locker"),
    ("gls", "address"),
)

# Contact details each carrier documents as required for the service.
# Packeta: name, surname and email or phone; Z-BOX collection needs the SMS code phone;
# home delivery needs the address. GLS ParcelShop delivery (PSD) requires
# ContactName, ContactPhone and ContactEmail; courier delivery needs the address.
REQUIRED_FIELDS = {
    ("packeta", "pickup_point"): ("first_name", "last_name", "email"),
    ("packeta", "locker"): ("first_name", "last_name", "phone"),
    ("packeta", "address"): (
        "first_name",
        "last_name",
        "phone",
        "street",
        "house_number",
        "city",
        "postal_code",
    ),
    ("gls", "pickup_point"): ("first_name", "last_name", "phone", "email"),
    ("gls", "locker"): ("first_name", "last_name", "phone", "email"),
    ("gls", "address"): (
        "first_name",
        "last_name",
        "phone",
        "street",
        "house_number",
        "city",
        "postal_code",
    ),
}
FIELD_LIMITS = {
    "first_name": 40,
    "last_name": 40,
    "phone": 20,
    "email": 120,
    "street": 32,
    "house_number": 16,
    "city": 32,
    "postal_code": 6,
}


@dataclass(frozen=True)
class RateCard:
    version: str
    label: str
    max_weight_g: int
    max_dims_cm: tuple[int, int, int]
    prices: dict[str, int]
    test: bool


def rate_card() -> RateCard | None:
    raw = settings.COMMERCE_RATE_CARD
    test = False
    if raw is None and settings.COMMERCE_CARRIER_SIMULATION:
        raw = json.loads(TEST_RATE_CARD.read_text(encoding="utf8"))
        test = True
    elif raw is None:
        raw = json.loads(DEFAULT_RATE_CARD.read_text(encoding="utf8"))
    if not isinstance(raw, dict):
        return None
    dims = sorted((int(value) for value in raw["max_dims_cm"]), reverse=True)
    return RateCard(
        version=str(raw["version"]),
        label=str(raw.get("label", "")),
        max_weight_g=int(raw["max_weight_g"]),
        max_dims_cm=(dims[0], dims[1], dims[2]),
        prices={key: int(value) for key, value in raw["services"].items()},
        test=test or bool(raw.get("test")),
    )


def carrier_ready(carrier: str, service: str) -> bool:
    if settings.COMMERCE_CARRIER_SIMULATION:
        return True
    if carrier == "packeta":
        ready = bool(settings.PACKETA_API_KEY and settings.PACKETA_API_PASSWORD)
        return ready and (service != "address" or bool(settings.PACKETA_SK_HOME_CARRIER_ID))
    return bool(settings.GLS_USERNAME and settings.GLS_PASSWORD and settings.GLS_CLIENT_NUMBER)


def offered_services(snapshot: dict) -> list[dict]:
    """Services for this item and seller with a known price, cheapest first."""
    card = rate_card()
    if card is None or "shipping" not in snapshot.get("fulfillment_options", []):
        return []
    offers = []
    for carrier, service in SERVICES:
        price = card.prices.get(f"{carrier}.{service}")
        if price is None or price < 0 or not carrier_ready(carrier, service):
            continue
        offers.append(
            {
                "carrier": carrier,
                "service": service,
                "price_cents": price,
                "required_fields": list(REQUIRED_FIELDS[(carrier, service)]),
                "needs_point": service in {"pickup_point", "locker"},
            }
        )
    return sorted(offers, key=lambda item: (item["price_cents"], item["carrier"]))


def terms(snapshot: dict, offer: dict) -> dict:
    card = rate_card()
    item = int(snapshot["price_cents"])
    shipping = int(offer["price_cents"])
    return {
        "listing_id": snapshot["listing_id"],
        "revision_id": snapshot["revision_id"],
        "item_cents": item,
        "carrier": offer["carrier"],
        "service": offer["service"],
        "shipping_cents": shipping,
        "fee_cents": BUYER_FEE_CENTS,
        "total_cents": item + shipping + BUYER_FEE_CENTS,
        "currency": "EUR",
        "fee_policy_version": FEE_POLICY_VERSION,
        "rate_card_version": card.version if card else "",
    }


def quote_hash(values: dict) -> str:
    canonical = json.dumps(values, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def commission_cents(item_cents: int) -> int:
    # Integer cents, half-up: EUR 300.00 yields EUR 9.00.
    return (item_cents * COMMISSION_BPS + 5000) // 10000


def clean_recipient(carrier: str, service: str, data: object) -> tuple[dict, dict]:
    """Return the fields the service needs and per-field error codes."""
    if not isinstance(data, dict):
        data = {}
    required = REQUIRED_FIELDS[(carrier, service)]
    values, errors = {}, {}
    for name in required:
        value = data.get(name, "")
        value = value.strip() if isinstance(value, str) else ""
        if not value:
            errors[name] = "required"
        elif len(value) > FIELD_LIMITS[name]:
            errors[name] = "too_long"
        values[name] = value
    if values.get("email") and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", values["email"]):
        errors["email"] = "invalid_email"
    if values.get("phone"):
        digits = re.sub(r"[\s/-]", "", values["phone"])
        if not re.fullmatch(r"(?:\+421|00421|0)9\d{8}", digits):
            errors["phone"] = "invalid_phone"
        else:
            values["phone"] = "+421" + digits[-9:]
    if values.get("postal_code"):
        digits = values["postal_code"].replace(" ", "")
        if not re.fullmatch(r"[089]\d{4}", digits):
            errors["postal_code"] = "invalid_postal_code"
        else:
            values["postal_code"] = digits[:3] + " " + digits[3:]
    if values.get("house_number") and not re.fullmatch(
        r"\d+[A-Za-z]?(?:/\d+[A-Za-z]?)?", values["house_number"]
    ):
        errors["house_number"] = "invalid_house_number"
    return values, errors


def parcel_errors(parcel: object) -> tuple[dict, dict]:
    card = rate_card()
    if not isinstance(parcel, dict) or card is None:
        return {}, {"parcel": "required"}
    values, errors = {}, {}
    for name, low, high in (
        ("weight_g", 1, card.max_weight_g),
        ("length_cm", 1, 200),
        ("width_cm", 1, 200),
        ("height_cm", 1, 200),
    ):
        value = parcel.get(name)
        if type(value) is not int or value < low:
            errors[name] = "required"
        elif value > high:
            errors[name] = "too_large"
        values[name] = value
    if not errors:
        sides = sorted((values["length_cm"], values["width_cm"], values["height_cm"]), reverse=True)
        if any(side > limit for side, limit in zip(sides, card.max_dims_cm, strict=True)):
            errors["length_cm"] = "too_large"
    return values, errors
