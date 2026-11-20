import copy
import json
import re
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker

CONTRACTS = Path(__file__).resolve().parents[2] / "packages/contracts"
EXAMPLES = json.loads((CONTRACTS / "fixtures/events-v1.json").read_text())


@pytest.fixture(scope="module")
def validator():
    schema = json.loads((CONTRACTS / "events/catalog.schema.json").read_text())
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker())


@pytest.mark.parametrize("event", EXAMPLES, ids=lambda event: event["type"])
def test_event_and_required_fields(validator, event):
    validator.validate(event)
    for field in event["data"]:
        candidate = copy.deepcopy(event)
        del candidate["data"][field]
        if field == "provider_ref":
            validator.validate(candidate)
        else:
            assert not validator.is_valid(candidate), field
    assert not validator.is_valid(dict(event, producer="other-owner"))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("type", "not.registered"),
        ("schema_version", 2),
        ("event_id", "invalid"),
        ("aggregate_version", -1),
        ("occurred_at", "2026-11-19T12:00:00+02:00"),
    ],
)
def test_invalid_envelope(validator, field, value):
    assert not validator.is_valid(dict(EXAMPLES[0], **{field: value}))


def test_refund_amount_and_additive_fields(validator):
    event = copy.deepcopy(next(e for e in EXAMPLES if e["type"] == "refund.updated"))
    event["data"]["future_field"] = True
    validator.validate(event)
    for invalid in (-1, 1.5, "123", True):
        event["data"]["amount_cents"] = invalid
        assert not validator.is_valid(event)


def test_all_documented_events_have_a_schema_and_example(validator):
    design = (
        CONTRACTS.parents[1]
        / "spec-kit/specs/001-kapo-marketplace/contracts/events-and-adapters.md"
    ).read_text(encoding="utf-8")
    names = set(re.findall(r"^\| (\w+\.\w+) /", design, re.MULTILINE))
    assert names == {entry["title"] for entry in validator.schema["oneOf"]}
    assert names == {event["type"] for event in EXAMPLES}
    assert len(names) == len(EXAMPLES) == len(validator.schema["oneOf"])


def test_incompatible_source_version_and_invalid_delivery_state(validator):
    match = copy.deepcopy(next(e for e in EXAMPLES if e["type"] == "saved_search.matched"))
    del match["data"]["source_searches"][0]["version"]
    assert not validator.is_valid(match)
    notice = copy.deepcopy(
        next(e for e in EXAMPLES if e["type"] == "notification.delivery_changed")
    )
    notice["data"]["state"] = "sent_or_maybe_delivered"
    assert not validator.is_valid(notice)


@pytest.mark.parametrize(
    ("direction", "valid", "invalid"),
    [
        (
            "Client",
            {
                "type": "subscribe",
                "conversation_id": EXAMPLES[0]["aggregate_id"],
                "after_sequence": 0,
            },
            {"type": "subscribe", "after_sequence": 0},
        ),
        (
            "Server",
            {"type": "message.available", "message_id": EXAMPLES[0]["event_id"], "sequence": 3},
            {"type": "message.available", "sequence": 3},
        ),
        ("Server", {"type": "resync_required"}, {"type": "subscribe"}),
        ("Client", {"type": "pong"}, {"type": "message.available"}),
    ],
)
def test_message_frame_direction_and_fields(validator, direction, valid, invalid):
    schema = {"$defs": validator.schema["$defs"], "$ref": f"#/$defs/Message{direction}Frame"}
    frame = Draft202012Validator(schema, format_checker=FormatChecker())
    frame.validate(valid)
    assert not frame.is_valid(invalid)


def test_provider_payment_contract_requires_stable_id_and_normalized_outcome(validator):
    defs = validator.schema["$defs"]
    payment = Draft202012Validator({"$defs": defs, "$ref": "#/$defs/CreatePayment"})
    operation = {
        "operation_id": EXAMPLES[0]["event_id"],
        "amount": 30000,
        "currency": "EUR",
        "allocation_refs": [EXAMPLES[0]["aggregate_id"]],
        "return_context": {},
    }
    valid = {
        "request": operation,
        "response": {
            "status": "unknown",
            "observed_at": "2026-11-19T12:30:00Z",
            "safe_error_code": "PROVIDER_TIMEOUT",
        },
    }
    payment.validate(valid)
    assert not payment.is_valid(dict(valid, request=dict(operation, amount=1.5)))
    assert not payment.is_valid(dict(valid, request=dict(operation, currency="USD")))
    assert not payment.is_valid(dict(valid, request=dict(operation, card_number="1234")))
    assert not payment.is_valid(dict(valid, response={"status": "unknown"}))
    del operation["operation_id"]
    assert not payment.is_valid(valid)


@pytest.mark.parametrize(
    ("contract", "payload", "success", "invalid"),
    [
        (
            "InterpretSearch",
            {"message": "Do 300 eur", "prior_criteria": {}, "locale": "sk"},
            {"clarification": "Aká kategória?"},
            {"clarification": "Aká kategória?", "proposal_patch": {}},
        ),
        (
            "TrackShipment",
            {"shipment_ref": "fixture-shipment"},
            {"normalized_status": "ready_for_collection", "observations": [], "evidence_ref": "1"},
            {"normalized_status": "probably_received", "observations": [], "evidence_ref": "1"},
        ),
        (
            "SubmitEmail",
            {
                "message_id": "fixture-1",
                "notification_id": EXAMPLES[0]["event_id"],
                "locale": "en",
                "recipient": "fixture@example.invalid",
                "template": "verify",
                "payload": {},
            },
            {"submission_state": "accepted", "provider_receipt": "receipt"},
            {"submission_state": "delivered", "provider_receipt": "receipt"},
        ),
    ],
)
def test_adapter_success_and_ambiguity(validator, contract, payload, success, invalid):
    schema = {"$defs": validator.schema["$defs"], "$ref": f"#/$defs/{contract}"}
    adapter = Draft202012Validator(schema, format_checker=FormatChecker())
    request = dict(payload, operation_id=EXAMPLES[0]["event_id"])
    base = {"observed_at": EXAMPLES[0]["occurred_at"], "status": "succeeded"}
    adapter.validate({"request": request, "response": dict(base, **success)})
    assert not adapter.is_valid({"request": request, "response": dict(base, **invalid)})
    adapter.validate({"request": request, "response": dict(base, status="unknown")})
