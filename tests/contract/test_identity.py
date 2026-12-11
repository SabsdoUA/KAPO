"""Identity boundary contracts before service and browser integration."""

import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker

HTTP = Path(__file__).resolve().parents[2] / "packages/contracts/http"
PUBLIC = json.loads((HTTP / "openapi.yaml").read_text(encoding="utf-8"))
INTERNAL = json.loads((HTTP / "internal.openapi.yaml").read_text(encoding="utf-8"))
ID = "930257f3-1ffe-4c71-a64b-7c850300db91"


def operation(path, method, document=PUBLIC):
    return document["paths"][path][method]


def validator(schema, document=PUBLIC):
    return Draft202012Validator(
        {**schema, "components": document["components"]}, format_checker=FormatChecker()
    )


def command(op, doc=PUBLIC):
    return validator(op["requestBody"]["content"]["application/json"]["schema"], doc)


def reply(op, status, doc=PUBLIC):
    return validator(op["responses"][str(status)]["content"]["application/json"]["schema"], doc)


@pytest.mark.parametrize(
    "path,method,security,status",
    [
        ("/auth/register", "post", {"csrf": []}, 202),
        ("/auth/verify-email", "post", {"csrf": []}, 200),
        ("/auth/login", "post", {"csrf": []}, 200),
        ("/auth/logout", "post", {"session": [], "csrf": []}, 204),
        ("/auth/recovery", "post", {"csrf": []}, 202),
        ("/auth/verify-email/resend", "post", {"csrf": []}, 202),
        ("/auth/reset-password", "post", {"csrf": []}, 200),
        ("/auth/google/start", "get", {}, 302),
        ("/auth/google/callback", "get", {}, 200),
        ("/me", "get", {"session": []}, 200),
        ("/me/profile", "get", {"session": []}, 200),
        ("/me/profile", "patch", {"session": [], "csrf": []}, 200),
        ("/me/profile/avatar", "get", {"session": []}, 200),
        ("/me/profile/avatar", "head", {"session": []}, 200),
        ("/me/profile/avatar", "put", {"session": [], "csrf": []}, 200),
        ("/me/profile/avatar", "delete", {"session": [], "csrf": []}, 200),
        ("/me/preferences", "patch", {"session": [], "csrf": []}, 200),
        ("/me/recommendation-history", "delete", {"session": [], "csrf": []}, 202),
        ("/profiles/{user_id}", "get", {}, 200),
        ("/me/profile-verification", "post", {"session": [], "csrf": []}, 201),
    ],
)
def test_identity_route_surface(path, method, security, status):
    op = operation(path, method)
    assert op["security"] == [security]
    assert str(status) in op["responses"]


@pytest.mark.parametrize("path", ["/auth/register", "/auth/recovery", "/auth/verify-email/resend"])
def test_accepted_notice_has_only_a_generic_message_contract(path):
    op = operation(path, "post")
    schema = reply(op, 202)
    schema.validate({"message": "If the request can be completed, we will send an email."})
    assert set(PUBLIC["components"]["schemas"]["Notice"]["properties"]) == {"message"}
    assert command(op).schema["additionalProperties"] is False


def test_challenge_and_google_require_their_proof():
    verify = command(operation("/auth/verify-email", "post"))
    verify.validate({"token": "fixture-token"})
    assert not verify.is_valid({"email": "buyer@kapo.invalid", "token": "fixture-token"})
    reset = command(operation("/auth/reset-password", "post"))
    assert not reset.is_valid({"new_password": "long test password"})
    start = operation("/auth/google/start", "get")
    return_path = next(p for p in start["parameters"] if p["name"] == "return_path")
    assert not validator(return_path["schema"]).is_valid("//elsewhere.invalid")
    callback = operation("/auth/google/callback", "get")
    assert {p["name"] for p in callback["parameters"] if p["required"]} == {"code", "state"}


def test_preferences_require_version_and_explicit_boolean_changes():
    prefs = operation("/me/preferences", "patch")
    assert {"$ref": "#/components/parameters/IfMatch"} in prefs["parameters"]
    assert {"412", "428"} <= prefs["responses"].keys()
    proposal = command(prefs)
    for value in (False, True):
        proposal.validate({"conversation_opt_in": value})
    assert not proposal.is_valid({"conversation_opt_in": "true"})
    assert not proposal.is_valid({})
    assert not proposal.is_valid({"user_id": ID, "conversation_opt_in": True})


def test_public_profile_and_verification_hide_private_authority():
    public = PUBLIC["components"]["schemas"]["PublicProfile"]
    assert not {"email", "evidence_refs", "restrictions"} & public["properties"].keys()
    verification = command(operation("/me/profile-verification", "post"))
    assert not verification.is_valid(
        {"kind": "identity", "evidence_refs": ["opaque"], "status": "verified"}
    )


def test_internal_authority_has_a_versioned_deny_response_and_is_not_public():
    op = operation("/identity/authorize", "post", INTERNAL)
    assert op["security"] == [{"service": [], "actorContext": []}]
    assert "/identity/authorize" not in PUBLIC["paths"]
    assert "503" in op["responses"]
    verdict = reply(op, 200, INTERNAL)
    verdict.validate({"allowed": False, "consent_version": 4, "restrictions": []})
    assert not verdict.is_valid({"allowed": True, "restrictions": []})
