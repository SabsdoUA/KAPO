"""Seller and moderator commands preserve revision and authorization boundaries."""

import pytest
from test_identity import INTERNAL, PUBLIC, command, operation, reply

DRAFTS = "/listing-drafts"
DRAFT = f"{DRAFTS}/{{id}}"
IMAGES = f"{DRAFT}/images"
COMPLETE = f"{IMAGES}/{{image_id}}/complete"
ASSIST = f"{DRAFT}/assist"
UNSAVED_ASSIST = f"{DRAFTS}/assist"
SUBMIT = f"{DRAFT}/submit"
WITHDRAW = "/listings/{id}/withdraw"
DECIDE = "/ops/moderation/cases/{id}/decisions"
APPLY = "/moderation/decisions/apply"
REVISION = "930257f3-1ffe-4c71-a64b-7c850300db91"
OPERATION = "a456e6a0-74b4-4b4b-bdaa-3b393780167f"


@pytest.mark.parametrize(
    "path,method,status,headers",
    [
        (DRAFTS, "get", "200", ()),
        (DRAFTS, "post", "201", ("IdempotencyKey",)),
        (DRAFT, "get", "200", ()),
        (DRAFT, "patch", "200", ("IfMatch",)),
        (IMAGES, "post", "201", ("IdempotencyKey",)),
        (COMPLETE, "post", "202", ("IdempotencyKey",)),
        (ASSIST, "post", "200", ()),
        (UNSAVED_ASSIST, "post", "200", ()),
        (SUBMIT, "post", "201", ("IfMatch", "IdempotencyKey")),
        (WITHDRAW, "post", "200", ("IfMatch", "IdempotencyKey")),
        (DECIDE, "post", "201", ("IfMatch", "IdempotencyKey")),
    ],
)
def test_listing_contract_requires_authorized_commands(path, method, status, headers):
    op = operation(path, method)
    security = {"session": []}
    if method != "get":
        security["csrf"] = []
    assert op["security"] == [security]
    assert {status, "401", "403"} <= op["responses"].keys()
    assert {p["$ref"].split("/")[-1] for p in op["parameters"] if "$ref" in p} == set(headers)
    if "IfMatch" in headers:
        assert {"412", "428"} <= op["responses"].keys()


def test_draft_and_assistance_cannot_set_publication_or_authority():
    create = command(operation(DRAFTS, "post"))
    create.validate({"description": "Seller's draft"})
    assert not create.is_valid({"seller_id": REVISION})
    edit = command(operation(DRAFT, "patch"))
    edit.validate({"fields": {"title": "Seller's edit"}, "confirmed_fields": ["title"]})
    assert not edit.is_valid({"fields": {"moderation_state": "approved"}})
    assist = operation(ASSIST, "post")
    request = command(assist)
    proposal = {"message": "Describe this item", "photo_ids": [REVISION], "draft_version": 0}
    request.validate(proposal)
    assert not request.is_valid({**proposal, "publish": True})
    assert not request.is_valid(
        {key: value for key, value in proposal.items() if key != "draft_version"}
    )
    assert reply(assist, 200).schema["$ref"].endswith("/Draft")
    # Unsaved form values can inform a suggestion; they cannot carry authority.
    request.validate({**proposal, "fields": {"title": "Unsaved edit"}})
    assert not request.is_valid({**proposal, "fields": {"moderation_state": "approved"}})
    unsaved = command(operation(UNSAVED_ASSIST, "post"))
    unsaved.validate({**proposal, "photo_ids": [], "fields": {"title": "Unsaved form"}})
    assert not unsaved.is_valid({**proposal, "publish": True})


def test_upload_grants_require_metadata_and_completion_preserves_pending_state():
    upload = operation(IMAGES, "post")
    metadata = {"mime": "image/png", "bytes": 2048, "checksum": "a" * 64}
    request = command(upload)
    request.validate(metadata)
    assert not request.is_valid({**metadata, "bytes": -1})
    assert not request.is_valid({**metadata, "remote_url": "https://example.invalid/photo"})
    assert not request.is_valid({"mime": "image/png", "bytes": 2048})
    reply(upload, 201).validate(
        {"image_id": REVISION, "upload_url": "/upload/one", "expires_at": "2026-11-21T14:00:00Z"}
    )
    photo = reply(operation(COMPLETE, "post"), 202)
    photo.validate({"id": REVISION, "state": "pending"})
    assert not photo.is_valid({"id": REVISION, "state": "uploaded"})


def test_submission_requires_explicit_confirmation_and_withdrawal_can_remain_pending():
    submit = operation(SUBMIT, "post")
    request = command(submit)
    confirmation = {"confirmed_revision_hash": "a" * 64, "explicit_confirmation": True}
    request.validate(confirmation)
    assert not request.is_valid({"explicit_confirmation": True})
    assert not request.is_valid({**confirmation, "explicit_confirmation": False})
    assert {"409", "422"} <= submit["responses"].keys()
    reply(submit, 201).validate(
        {"id": OPERATION, "revision_id": REVISION, "status": "pending", "version": 0}
    )
    withdraw = operation(WITHDRAW, "post")
    command(withdraw).validate({"reason": "Seller requested withdrawal"})
    assert "202" in withdraw["responses"]


def test_moderation_decides_only_an_exact_revision_and_applies_as_a_service():
    moderation = command(operation(DECIDE, "post"))
    decision = {
        "revision_id": REVISION,
        "outcome": "review_required",
        "reason": "Human review needed",
        "rule_version": 1,
    }
    moderation.validate(decision)
    assert not moderation.is_valid({**decision, "revision_id": "latest"})
    assert not moderation.is_valid({**decision, "outcome": "published"})
    assert not moderation.is_valid(
        {key: value for key, value in decision.items() if key != "revision_id"}
    )

    assert APPLY not in PUBLIC["paths"]
    apply = operation(APPLY, "post", INTERNAL)
    assert apply["security"] == [{"service": []}]
    assert {"401", "403", "409"} <= apply["responses"].keys()
    assert {"$ref": "#/components/parameters/IdempotencyKey"} in apply["parameters"]
    request = command(apply, INTERNAL)
    event = {"decision_id": OPERATION, "revision_id": REVISION, "outcome": "approved", "version": 1}
    request.validate(event)
    assert not request.is_valid({**event, "revision_id": "latest"})
    assert not request.is_valid({**event, "version": -1})
