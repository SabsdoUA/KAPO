"""Exercise supply use cases against the Marketplace owner database.

Run with KAPO_TEST_SUPPLY=1 when exercising the supply slice. No Commerce or
moderation consumer is started, so submission must stay pending autonomously.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.skipif(
    os.environ.get("KAPO_TEST_SUPPLY") != "1",
    reason="Enable with KAPO_TEST_SUPPLY=1 when validating the supply slice",
)

SETUP = """
from uuid import uuid4

import django
from django.conf import settings
from django.core.management import call_command
from kapo_support.http import ApiProblem

settings.configure(
    SECRET_KEY="disposable-listing-lifecycle-fixture",
    INSTALLED_APPS=["kapo", "kapo_support"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
    DEFAULT_AUTO_FIELD="django.db.models.BigAutoField",
    USE_TZ=True,
)
django.setup()
call_command("migrate", verbosity=0)

from kapo.models import Category

seller = uuid4()
category = Category.objects.create(labels={"en": "Furniture", "sk": "Nábytok"})


def problem(status, operation):
    try:
        operation()
    except ApiProblem as error:
        assert error.status == status, error.body
        return error
    raise AssertionError(f"Expected {status}")
"""


def run_probe(scenario: str) -> None:
    paths = (ROOT / "backend/marketplace", ROOT / "packages/service-support")
    result = subprocess.run(
        [sys.executable, "-c", SETUP + scenario],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": os.pathsep.join(map(str, paths))},
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=45,
    )
    assert result.returncode == 0, result.stderr


def test_invalid_upload_metadata_is_rejected_before_storage():
    run_probe(
        """
from kapo.media import validate_upload_metadata

valid = {"mime": "image/png", "size": 16, "checksum": "a" * 64}
validate_upload_metadata(**valid)
for invalid in (
    {"mime": "image/svg+xml"}, {"size": 0}, {"size": 10 * 1024 * 1024 + 1},
    {"checksum": "not-a-sha256"},
):
    problem(422, lambda: validate_upload_metadata(**(valid | invalid)))
"""
    )


def test_stale_autosave_preserves_committed_content():
    run_probe(
        """
from kapo.drafts import create_draft, get_draft, save_draft

draft = create_draft(seller, category_id=category.pk)
start = str(draft.draft_version)
saved = save_draft(seller, draft.pk, start, fields={"title": "First tab"})
assert saved.draft_version > draft.draft_version
conflict = problem(
    412, lambda: save_draft(seller, draft.pk, start, fields={"title": "Stale second tab"})
)
assert conflict.body["current_version"] == saved.draft_version
assert get_draft(seller, draft.pk).proposed_content["title"] == "First tab"
problem(404, lambda: get_draft(uuid4(), draft.pk))
"""
    )


def test_incomplete_submission_does_not_create_a_pending_revision():
    run_probe(
        """
from kapo.drafts import create_draft
from kapo.publication import confirmation_hash, submit_draft
from kapo.models import Listing
from kapo_support.records import Outbox

draft = create_draft(seller, category_id=category.pk)
error = problem(422, lambda: submit_draft(
    seller, draft.pk, str(draft.draft_version),
    confirmed_revision_hash=confirmation_hash(draft), explicit_confirmation=True,
))
assert error.body["field_errors"]
assert Listing.objects.get(pk=draft.listing_id).pending_revision_id is None
assert not Outbox.objects.exists()
"""
    )


def test_pending_revision_blocks_purchase_and_keeps_previous_approved_content():
    run_probe(
        """
import json
from django.test import RequestFactory, override_settings
from django.utils import timezone
from kapo.api.listings import apply_moderation_decision
from kapo.drafts import create_draft, get_draft, save_draft
from kapo.models import DraftUpload, DraftUploadState, InventoryState, Listing, RevisionPublication
from kapo.publication import apply_moderation, confirmation_hash, listing_state, submit_draft
from kapo.publication import withdraw_listing
from kapo_support.records import Outbox
from kapo_support.auth import sign_context

draft = create_draft(seller, category_id=category.pk)
DraftUpload.objects.create(
    draft=draft, mime="image/png", size=64, checksum="a" * 64,
    position=0, state=DraftUploadState.VALIDATED, upload_deadline=timezone.now(),
)
fields = {
    "title": "Oak table", "description": "Handmade oak table", "location": "Bratislava",
    "price": {"currency": "EUR", "amount_cents": 30000}, "condition": "used",
    "fulfillment_options": ["pickup"],
}
initial = save_draft(
    seller, draft.pk, str(draft.draft_version), fields=fields, confirmed_fields=list(fields),
)
def submit(current, **options):
    kwargs = dict(confirmed_revision_hash=confirmation_hash(current), explicit_confirmation=True)
    return submit_draft(seller, draft.pk, str(current.draft_version), **(kwargs | options))

problem(409, lambda: submit(initial, confirmed_revision_hash="0" * 64))
submitted = submit(initial, idempotency_key="fixture-initial-submit")
assert submit(initial, idempotency_key="fixture-initial-submit").pk == submitted.pk
assert submitted.images.get().validation_state == "validated"
assert "sha256" in RevisionPublication.objects.get(revision=submitted).snapshot["photos"][0]
assert Outbox.objects.filter(type="listing.submitted").count() == 1
assert listing_state(draft.listing_id).published_revision_id is None
assert not listing_state(draft.listing_id).purchase_eligible
assert apply_moderation(uuid4(), submitted.pk, outcome="review_required", version=1)
assert not apply_moderation(uuid4(), submitted.pk, outcome="approved", version=1)
key = "fixture-key-for-moderation-to-marketplace"
body = {
    "decision_id": str(uuid4()), "revision_id": str(submitted.pk),
    "outcome": "approved", "version": 2,
}
factory = RequestFactory()

def deliver(data=body, issuer=None):
    headers = {"Idempotency-Key": "fixture-approval"}
    if issuer:
        headers["X-Kapo-Context"] = sign_context(key=key, issuer=issuer, audience="marketplace")
    return apply_moderation_decision(factory.post(
        "/internal/v1/moderation/decisions/apply",
        data=data, content_type="application/json", headers=headers,
    ))

with override_settings(MARKETPLACE_MODERATION_KEY=key):
    assert deliver().status_code == 401
    assert deliver(issuer="gateway").status_code == 401
    approval = deliver(issuer="moderation")
    assert approval.status_code == 200 and approval["Cache-Control"] == "no-store"
    assert json.loads(approval.content) == {
        "applied": True, "revision_id": str(submitted.pk), "version": 2,
    }
    assert deliver(issuer="moderation").content == approval.content
    assert deliver(body | {"outcome": "rejected"}, issuer="moderation").status_code == 409
approved = listing_state(draft.listing_id)
assert approved.published_revision_id == submitted.pk and approved.purchase_eligible

current = get_draft(seller, draft.pk)
edited = save_draft(
    seller, draft.pk, str(current.draft_version), fields={"title": "Updated oak table"},
    confirmed_fields=list(fields),
)
pending = submit_draft(
    seller, draft.pk, str(edited.draft_version),
    confirmed_revision_hash=confirmation_hash(edited), explicit_confirmation=True,
)
assert pending.pk != submitted.pk
assert pending.title == "Updated oak table"
submitted.refresh_from_db()
assert submitted.title == "Oak table"
awaiting = listing_state(draft.listing_id)
assert awaiting.published_revision_id == submitted.pk
assert awaiting.review_pending and not awaiting.purchase_eligible
assert not apply_moderation(uuid4(), submitted.pk, outcome="rejected", version=3)
apply_moderation(uuid4(), pending.pk, outcome="rejected", version=1)
restored = listing_state(draft.listing_id)
assert restored.published_revision_id == submitted.pk
assert not restored.review_pending and restored.purchase_eligible
assert not listing_state(draft.listing_id, seller_allowed=False).purchase_eligible

from datetime import timedelta
from kapo.publication import expire_moderation

stalled = submit(edited, idempotency_key="fixture-stalled")
RevisionPublication.objects.filter(revision=stalled).update(
    submitted_at=timezone.now() - timedelta(minutes=6)
)
assert expire_moderation() and not expire_moderation()
stalled.refresh_from_db()
assert stalled.moderation_state == "unavailable"
assert not apply_moderation(uuid4(), stalled.pk, outcome="approved", version=1)
assert listing_state(draft.pk).published_revision_id == submitted.pk
retry = submit(edited, idempotency_key="fixture-retry")
assert retry.pk != stalled.pk and retry.listing_id == stalled.listing_id
assert retry.images.get().checksum == stalled.images.get().checksum
assert apply_moderation(uuid4(), retry.pk, outcome="unavailable", version=1)
assert get_draft(seller, draft.pk).proposed_content["title"] == "Updated oak table"

hold = uuid4()
Listing.objects.filter(pk=draft.pk).update(
    inventory_state=InventoryState.PAYMENT_HOLD, active_hold_id=hold
)
problem(409, lambda: submit(edited))
listing = Listing.objects.get(pk=draft.pk)
withdrawal = withdraw_listing(
    seller, listing.pk, str(listing.version), reason="Fixture withdrawal",
    idempotency_key="fixture-withdraw",
)
assert withdraw_listing(
    seller, listing.pk, str(listing.version), reason="Fixture withdrawal",
    idempotency_key="fixture-withdraw",
).pk == withdrawal.pk
assert withdrawal.completed_at is None and withdrawal.payment_hold_id == hold
listing.refresh_from_db()
assert listing.active_hold_id == hold and listing.inventory_state == InventoryState.PAYMENT_HOLD
assert listing_state(listing.pk).published_revision_id is None
"""
    )


def test_prohibited_revision_stays_unpublished_and_identical_resubmission_is_refused():
    run_probe(
        """
from django.utils import timezone
from kapo.drafts import create_draft, get_draft, save_draft
from kapo.models import DraftUpload, DraftUploadState, Listing, Visibility
from kapo.publication import apply_moderation, confirmation_hash, listing_state, submit_draft
from kapo_support.records import Outbox

draft = create_draft(seller, category_id=category.pk)
DraftUpload.objects.create(
    draft=draft, mime="image/png", size=64, checksum="b" * 64,
    position=0, state=DraftUploadState.VALIDATED, upload_deadline=timezone.now(),
)
fields = {
    "title": "cannabis", "description": "kvalitny omamny konope je fakt super",
    "location": "Bratislava", "price": {"currency": "EUR", "amount_cents": 2000},
    "condition": "new", "fulfillment_options": ["pickup"],
}
saved = save_draft(
    seller, draft.pk, str(draft.draft_version), fields=fields, confirmed_fields=list(fields),
)

def submit(current, key):
    return submit_draft(
        seller, draft.pk, str(current.draft_version),
        confirmed_revision_hash=confirmation_hash(current), explicit_confirmation=True,
        idempotency_key=key,
    )

first = submit(saved, "prohibited-1")
assert apply_moderation(uuid4(), first.pk, outcome="prohibited", version=1)
first.refresh_from_db()
listing = Listing.objects.get(pk=draft.pk)
assert first.moderation_state == "prohibited"
assert listing.visibility == Visibility.PRIVATE and listing.published_revision_id is None
assert listing.pending_revision_id is None
assert not listing_state(draft.pk).purchase_eligible
assert not Outbox.objects.filter(type="listing.published").exists()
# A late approval for the prohibited revision cannot publish it.
assert not apply_moderation(uuid4(), first.pk, outcome="approved", version=2)
assert Listing.objects.get(pk=draft.pk).published_revision_id is None

# Publishing the same content again is refused on the server without a new review.
submitted = Outbox.objects.filter(type="listing.submitted").count()
error = problem(409, lambda: submit(get_draft(seller, draft.pk), "prohibited-2"))
assert error.body["code"] == "LISTING_PROHIBITED"
assert Outbox.objects.filter(type="listing.submitted").count() == submitted
assert Listing.objects.get(pk=draft.pk).pending_revision_id is None

# Changed content is a new revision and goes through moderation again.
current = get_draft(seller, draft.pk)
changed = save_draft(
    seller, draft.pk, str(current.draft_version),
    fields={"title": "c a n n a b i s", "description": "omamny"},
    confirmed_fields=list(fields),
)
second = submit(changed, "prohibited-3")
assert second.pk != first.pk and second.moderation_state == "pending"
assert apply_moderation(uuid4(), second.pk, outcome="prohibited", version=1)
assert Listing.objects.get(pk=draft.pk).published_revision_id is None
"""
    )
