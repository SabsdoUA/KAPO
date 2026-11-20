import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def api():
    return json.loads((ROOT / "packages/contracts/http/openapi.yaml").read_text())


def validate(api, schema, data):
    validator = Draft202012Validator(
        {"$ref": f"#/components/schemas/{schema}", "components": api["components"]},
        format_checker=FormatChecker(),
    )
    return validator.is_valid(data)


def test_money_and_confirmation(api):
    assert validate(api, "Money", {"currency": "EUR", "amount_cents": 0})
    for amount in (-1, 4.5, True):
        assert not validate(api, "Money", {"currency": "EUR", "amount_cents": amount})
    assert not validate(api, "Money", {"currency": "USD", "amount_cents": 9})
    command = {"explicit_payment_confirmation": True, "provider_token": "test-reference"}
    assert validate(api, "PaymentConfirmation", command)
    assert not validate(
        api, "PaymentConfirmation", dict(command, explicit_payment_confirmation=False)
    )
    assert not validate(api, "PaymentConfirmation", dict(command, amount_cents=1))
    assert not validate(api, "PaymentConfirmation", {"explicit_payment_confirmation": True})


def test_payment_replay_and_actor(api):
    op = api["paths"]["/checkout/attempts/{id}/payment"]["post"]
    assert op["security"] == [{"session": [], "csrf": []}]
    assert op["x-actor"] == "Buyer"
    assert {"200", "202", "409"} <= op["responses"].keys()
    assert {"$ref": "#/components/parameters/IdempotencyKey"} in op["parameters"]
    assert api["components"]["parameters"]["IdempotencyKey"]["required"]


def test_changed_quote_needs_replacement_and_new_confirmation(api):
    operation = api["paths"]["/checkout/attempts"]["post"]
    schema = operation["responses"]["409"]["content"]["application/json"]["schema"]
    validator = Draft202012Validator({**schema, "components": api["components"]})
    ident = "00000000-0000-4000-8000-000000000001"
    money = {"currency": "EUR", "amount_cents": 500}
    error = {
        "code": "QUOTE_CHANGED",
        "message": "Confirm the updated quote.",
        "correlation_id": ident,
        "retryable": False,
    }
    assert not validator.is_valid(error)
    quote = {
        "id": ident,
        "version": 2,
        "hash": "updated",
        "cart_version": 1,
        "expires_at": "2026-11-19T12:30:00Z",
        "items": [],
        "fulfillment_groups": [],
        "shipping_total": money,
        "fees": [],
        "total": money,
        "policy_version": "v1",
        "requires_confirmation": True,
    }
    changed = dict(
        error, unavailable_items=[{"listing_id": ident, "reason": "sold"}], proposed_quote=quote
    )
    validator.validate(changed)
    quote["requires_confirmation"] = False
    assert not validator.is_valid(changed)
    validator.validate(dict(error, code="IDEMPOTENCY_CONFLICT"))


def test_checkout_uuid_and_exclusive_provider_identity(api):
    assert not validate(api, "Id", "opaque-arbitrary-id")
    assert not validate(
        api,
        "PaymentConfirmation",
        {
            "explicit_payment_confirmation": True,
            "provider_token": "a",
            "provider_reference": "b",
        },
    )
