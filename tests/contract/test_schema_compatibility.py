import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
from kapo_support.http import ApiProblem, idempotency_conflict

ROOT = Path(__file__).resolve().parents[2] / "packages/contracts"


def test_shared_response_envelope_matches_public_contract():
    api = json.loads((ROOT / "http/openapi.yaml").read_text(encoding="utf-8"))
    validator = Draft202012Validator(
        {"components": api["components"], "$ref": "#/components/schemas/Error"},
        format_checker=FormatChecker(),
    )
    for problem in (
        idempotency_conflict(),
        ApiProblem(412, "STALE_VERSION", "This resource changed.", current_version=4),
        ApiProblem(
            429, "GUEST_AI_LIMIT_REACHED", "Sign in to continue.", action={"type": "signin"}
        ),
    ):
        validator.validate(json.loads(problem.response().content))


def test_retained_v1_events_survive_additive_data_changes():
    schema = json.loads((ROOT / "events/catalog.schema.json").read_text(encoding="utf-8"))
    events = json.loads((ROOT / "fixtures/events-v1.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    for event in events:
        validator.validate(event)
        validator.validate({**event, "data": {**event["data"], "new_optional_value": "example"}})
        assert not validator.is_valid({**event, "schema_version": 2})
