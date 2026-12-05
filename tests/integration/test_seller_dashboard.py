"""Seller dashboard: owner-scoped statistics, status changes and permanent deletion.

Run with KAPO_TEST_SUPPLY=1, like the other supply probes.
"""

import os

import pytest
from test_listing_lifecycle import run_probe

pytestmark = pytest.mark.skipif(
    os.environ.get("KAPO_TEST_SUPPLY") != "1",
    reason="Enable with KAPO_TEST_SUPPLY=1 when validating the supply slice",
)

PUBLISHED = """
import json
from datetime import timedelta
from unittest.mock import patch

from django.test import RequestFactory, override_settings
from django.utils import timezone
from kapo.drafts import create_draft, get_draft, save_draft
from kapo.models import (
    DraftUpload, DraftUploadState, Favorite, Listing, ListingRevision, ListingView,
)
from kapo.publication import apply_moderation, confirmation_hash, submit_draft
from kapo_support.auth import sign_context

key = "fixture-gateway-marketplace-private-key"
factory = RequestFactory()
fields = {
    "title": "Oak table", "description": "Handmade oak table", "location": "Bratislava",
    "price": {"currency": "EUR", "amount_cents": 30000}, "condition": "used",
    "fulfillment_options": ["pickup"], "category_id": str(category.pk),
}


def publish(owner=None, title="Oak table"):
    owner = owner or seller
    draft = create_draft(owner, category_id=category.pk)
    DraftUpload.objects.create(
        draft=draft, mime="image/png", size=64, checksum="a" * 64,
        position=0, state=DraftUploadState.VALIDATED, upload_deadline=timezone.now(),
    )
    saved = save_draft(
        owner, draft.pk, str(draft.draft_version), fields=fields | {"title": title},
        confirmed_fields=[name for name in fields if name != "category_id"],
    )
    revision = submit_draft(
        owner, draft.pk, str(saved.draft_version),
        confirmed_revision_hash=confirmation_hash(saved), explicit_confirmation=True,
    )
    assert apply_moderation(uuid4(), revision.pk, outcome="approved", version=1)
    return Listing.objects.get(pk=draft.pk)


def headers(actor=seller, scope=None):
    return {"X-Kapo-Context": sign_context(
        key=key, issuer="gateway", audience="marketplace", actor=actor, client_scope=scope,
    )}
"""


def test_dashboard_reports_owner_listings_with_real_statistics():
    run_probe(
        PUBLISHED
        + """
from kapo.api.seller_dashboard import dashboard, listing_view

listing = publish()
create_draft(seller, category_id=category.pk)
publish(owner=uuid4(), title="Someone else")
buyer = uuid4()
Favorite.objects.create(user_id=buyer, listing_id=listing.pk)

with override_settings(MARKETPLACE_GATEWAY_KEY=key):
    def view(actor=None, scope=None):
        path = f"/api/v1/listings/{listing.pk}/views"
        request = factory.post(path, headers=headers(actor, scope))
        response = listing_view(request, listing_id=listing.pk)
        assert response.status_code == 204, response.content

    view(actor=buyer)
    view(actor=buyer)          # Same visitor, same day: counted once.
    view(scope="b" * 64)       # A guest identified by the gateway's hashed client scope.
    view(actor=seller)         # The seller's own visits are not counted.
    assert ListingView.objects.filter(listing=listing).count() == 2
    assert listing_view(factory.post("/x"), listing_id=listing.pk).status_code == 401
    assert listing_view(
        factory.get("/x", headers=headers(buyer)), listing_id=listing.pk
    ).status_code == 405

    response = dashboard(factory.get("/api/v1/me/listings/dashboard", headers=headers()))
    assert response.status_code == 200, response.content
    assert response["Cache-Control"] == "no-store"
    page = json.loads(response.content)
    assert len(page["days"]) == 30 and page["days"][-1] == timezone.localdate().isoformat()
    assert {item["state"] for item in page["items"]} == {"active", "draft"}
    active = next(item for item in page["items"] if item["state"] == "active")
    assert active["title"] == "Oak table" and active["price_cents"] == 30000
    assert active["views_total"] == 2 and active["views"][-1] == 2 and sum(active["views"]) == 2
    assert active["favorites_total"] == 1 and active["favorites"][-1] == 1
    assert active["published_at"] and active["image_url"].endswith("/preview")
    assert active["category_id"] == str(category.pk) and not active["unpublished_changes"]
    assert dashboard(factory.get("/x")).status_code == 401
"""
    )


def test_status_changes_are_owner_scoped_versioned_and_reach_search():
    run_probe(
        PUBLISHED
        + """
import kapo.publication as publication
from kapo.api.seller_dashboard import listing_status
from kapo.publication import change_listing_status
from kapo.search_inventory import search_inventory
from kapo.supply_catalog import public_rows
from kapo_support.http import ApiProblem as Problem
from kapo_support.records import Outbox

restricted = set()
grants = []
identity_grant = publication.require_publish_grant


def grant(owner, listing_id):
    grants.append((owner, listing_id))
    if owner in restricted:
        raise Problem(403, "NOT_AUTHORIZED", "This action is unavailable to your account.")


publication.require_publish_grant = grant
listing = publish()
version = str(listing.version)
problem(404, lambda: change_listing_status(uuid4(), listing.pk, version, action="pause"))
problem(412, lambda: change_listing_status(seller, listing.pk, "0", action="pause"))
problem(422, lambda: change_listing_status(seller, listing.pk, version, action="x"))
problem(409, lambda: change_listing_status(seller, listing.pk, version, action="resume"))

paused = change_listing_status(seller, listing.pk, str(listing.version), action="pause")
assert paused.visibility == "private" and not public_rows().filter(pk=listing.pk).exists()
assert Outbox.objects.filter(type="listing.availability_changed").exists()

# Approved edits replace the content of a paused listing but keep it paused.
current = get_draft(seller, listing.pk)
edited = save_draft(seller, listing.pk, str(current.draft_version), fields={"title": "Oak desk"})
edited = save_draft(
    seller, listing.pk, str(edited.draft_version),
    confirmed_fields=[name for name in fields if name != "category_id"],
)
revision = submit_draft(
    seller, listing.pk, str(edited.draft_version),
    confirmed_revision_hash=confirmation_hash(edited), explicit_confirmation=True,
)
assert apply_moderation(uuid4(), revision.pk, outcome="approved", version=1)
listing.refresh_from_db()
assert listing.visibility == "private" and listing.published_revision_id == revision.pk

# A publishing restriction also blocks re-publishing, and an unreachable Identity fails closed.
restricted.add(seller)
current = str(listing.version)
problem(403, lambda: change_listing_status(seller, listing.pk, current, action="resume"))
restricted.clear()
publication.require_publish_grant = identity_grant
problem(503, lambda: change_listing_status(seller, listing.pk, current, action="resume"))
publication.require_publish_grant = grant
listing.refresh_from_db()
assert listing.visibility == "private" and not public_rows().filter(pk=listing.pk).exists()

resumed = change_listing_status(seller, listing.pk, str(listing.version), action="resume")
assert grants[-1] == (seller, listing.pk)
assert public_rows().filter(pk=listing.pk).exists()
sold = change_listing_status(seller, listing.pk, str(resumed.version), action="mark_sold")
assert sold.inventory_state == "sold" and sold.seller_marked_sold
assert not public_rows().filter(pk=listing.pk).exists()
problem(409, lambda: change_listing_status(seller, listing.pk, str(sold.version), action="pause"))

with override_settings(MARKETPLACE_AI_KEY=key, MARKETPLACE_SUPPLY_ENABLED=True):
    context = sign_context(key=key, issuer="ai-search", audience="marketplace")
    reply = search_inventory(factory.post(
        "/internal/v1/marketplace/search-inventory",
        data={"snapshot_ids": [str(listing.pk)]}, content_type="application/json",
        headers={"X-Kapo-Context": context},
    ))
    assert json.loads(reply.content)["items"][0]["eligible"] is False

with override_settings(MARKETPLACE_GATEWAY_KEY=key):
    def post(body, version, actor=seller):
        return listing_status(factory.post(
            f"/api/v1/me/listings/{listing.pk}/status", data=body,
            content_type="application/json",
            headers=headers(actor) | {"If-Match": str(version)},
        ), listing_id=listing.pk)

    assert post({"action": "mark_available"}, sold.version, actor=uuid4()).status_code == 404
    restricted.add(seller)
    assert post({"action": "mark_available"}, sold.version).status_code == 403
    restricted.clear()
    reply = post({"action": "mark_available"}, sold.version)
    assert reply.status_code == 200, reply.content
    assert json.loads(reply.content)["version"] == sold.version + 1
    assert post({"action": "mark_available"}, sold.version + 1).status_code == 409
    assert post({"action": 1}, sold.version + 1).status_code == 422
assert public_rows().filter(pk=listing.pk).exists()
"""
    )


def test_delete_removes_listing_content_and_leaves_a_search_tombstone():
    run_probe(
        PUBLISHED
        + """
import sys
import types
from kapo.api.seller_dashboard import listing_delete
from kapo.models import Draft, ListingImage, RevisionPublication
from kapo.search_inventory import DELETED_VERSION, search_inventory
from kapo_support.records import Outbox

listing = publish()
other = publish(owner=uuid4(), title="Other seller")
Favorite.objects.create(user_id=uuid4(), listing_id=listing.pk)
ListingView.objects.create(listing=listing, day=timezone.localdate(), viewer="a" * 64)
deleted = []

class Store:
    def delete_upload(self, original, derivative):
        deleted.append((original, derivative))

sys.modules["kapo.media_store"] = types.SimpleNamespace(configured_store=Store)
with override_settings(MARKETPLACE_GATEWAY_KEY=key):
    def delete(target, actor=seller):
        return listing_delete(
            factory.delete(f"/api/v1/me/listings/{target}", headers=headers(actor)),
            listing_id=target,
        )

    assert delete(other.pk).status_code == 404
    assert delete(listing.pk, actor=uuid4()).status_code == 404
    assert delete(listing.pk).status_code == 204
    assert delete(listing.pk).status_code == 404

assert not Listing.objects.filter(pk=listing.pk).exists()
assert not Draft.objects.filter(pk=listing.pk).exists()
assert not ListingRevision.objects.filter(listing_id=listing.pk).exists()
assert not RevisionPublication.objects.filter(revision__listing_id=listing.pk).exists()
assert not ListingImage.objects.filter(revision__listing_id=listing.pk).exists()
assert not Favorite.objects.filter(listing_id=listing.pk).exists()
assert not ListingView.objects.filter(listing_id=listing.pk).exists()
assert Listing.objects.filter(pk=other.pk).exists()
assert deleted and all(key.startswith(f"drafts/{listing.pk}/") for key, _ in deleted)
event = Outbox.objects.filter(
    type="listing.availability_changed", aggregate_id=listing.pk
).latest("pk")

with override_settings(MARKETPLACE_AI_KEY=key, MARKETPLACE_SUPPLY_ENABLED=True):
    context = sign_context(key=key, issuer="ai-search", audience="marketplace")
    reply = search_inventory(factory.post(
        "/internal/v1/marketplace/search-inventory",
        data={"snapshot_ids": [str(listing.pk)]}, content_type="application/json",
        headers={"X-Kapo-Context": context},
    ))
    assert json.loads(reply.content)["items"] == [
        {"listing_id": str(listing.pk), "source_version": DELETED_VERSION, "eligible": False}
    ]
"""
    )
