from test_listing_lifecycle import run_probe


def test_draft_upload_submission_and_public_catalog_at_http_boundary():
    run_probe(
        """
import json
from unittest.mock import patch

from django.test import RequestFactory, override_settings
from kapo.api import listings as api
from kapo.favorites import favorites
from kapo.models import DraftUpload, DraftUploadState, Favorite, ListingImage
from kapo.supply_events import moderation_decisions
from kapo.urls import categories, detail, listings
from kapo_support.auth import sign_context

key = "fixture-gateway-marketplace-private-key"
factory = RequestFactory()
outsider = uuid4()


def call(view, method, *, body=None, actor=seller, version=None, op="fixture", **params):
    headers = {"Idempotency-Key": op}
    if actor is not None:
        headers["X-Kapo-Context"] = sign_context(
            key=key, issuer="gateway", audience="marketplace", actor=actor
        )
    if version is not None:
        headers["If-Match"] = str(version)
    return view(factory.generic(
        method, "/", data=json.dumps(body) if body is not None else "",
        content_type="application/json", headers=headers,
    ), **params)


def data(response, status=200):
    assert response.status_code == status, response.content
    return json.loads(response.content)


class Store:
    def sign_upload(self, key, **metadata):
        return "https://fixtures.invalid/upload/" + key

    def read_derivative(self, key):
        return b"fixture jpeg"


with override_settings(
    MARKETPLACE_GATEWAY_KEY=key, MARKETPLACE_SUPPLY_ENABLED=True,
    SECRET_KEY="fixture-secret-long-enough-for-api-cursors",
), patch.object(api, "_store", return_value=Store()), patch.object(api, "_verify_publish"):
    start = {"category": str(category.pk), "description": "Wood table"}
    assert call(api.draft_collection, "GET", actor=None).status_code == 401
    draft = data(call(api.draft_collection, "POST", body=start), 201)
    assert data(call(api.draft_collection, "POST", body=start))["id"] == draft["id"]
    different = call(api.draft_collection, "POST", body=start | {"description": "Other"})
    assert different.status_code == 409
    from uuid import UUID
    draft_id = UUID(draft["id"])
    assert call(api.draft_resource, "GET", draft_id=draft_id, actor=outsider).status_code == 404
    fields = {
        "title": "Fixture Table", "location": "Bratislava", "condition": "used",
        "price": {"currency": "EUR", "amount_cents": 24000}, "fulfillment_options": ["pickup"],
    }
    draft = data(call(
        api.draft_resource, "PATCH", draft_id=draft_id, version=0,
        body={"fields": fields, "confirmed_fields": ["price"]},
    ))
    metadata = {"mime": "image/png", "bytes": 10, "checksum": "a" * 64}
    grant = data(call(api.upload_grant, "POST", draft_id=draft_id, body=metadata), 201)
    image_id = UUID(grant["image_id"])
    replay = data(call(api.upload_grant, "POST", draft_id=draft_id, body=metadata))
    assert replay["image_id"] == grant["image_id"]
    complete = call(api.upload_complete, "POST", draft_id=draft_id, image_id=image_id)
    assert complete.status_code == 202
    assert call(api.upload_preview, "GET", draft_id=draft_id, image_id=image_id).status_code == 404
    DraftUpload.objects.filter(pk=image_id).update(state=DraftUploadState.VALIDATED)
    photo = call(api.upload_preview, "GET", draft_id=draft_id, image_id=image_id)
    assert photo.content == b"fixture jpeg"
    denied = call(api.upload_preview, "GET", draft_id=draft_id, image_id=image_id, actor=outsider)
    assert denied.status_code == 404
    draft = data(call(api.draft_resource, "GET", draft_id=draft_id))
    submission = data(call(
        api.draft_submit, "POST", draft_id=draft_id, version=draft["version"],
        body={"confirmed_revision_hash": draft["confirmation_hash"], "explicit_confirmation": True},
    ), 202)
    revision = UUID(submission["resource_id"])
    picture = ListingImage.objects.get(revision_id=revision)
    assert detail(factory.get("/"), draft_id).status_code == 404
    assert api.published_photo(factory.get("/"), draft_id, picture.pk).status_code == 404
    assert call(favorites, "GET", actor=None).status_code == 401
    assert call(favorites, "PUT", listing_id=draft_id).status_code == 404
    decision, case = uuid4(), uuid4()
    event = {
        "event_id": str(decision), "type": "moderation.decided", "producer": "Moderation",
        "schema_version": 1, "aggregate_id": str(case), "aggregate_version": 1,
        "data": {"case_id": str(case), "decision_id": str(decision), "revision_id": str(revision),
                 "outcome": "approved"},
    }
    commits = []
    consumer = moderation_decisions(lambda *_: None)
    for _ in range(2):
        consumer.handle(json.dumps(event).encode(), source=("fixture", 0, 1),
                        commit=lambda: commits.append(True))
    assert len(commits) == 2
    assert data(detail(factory.get("/"), draft_id))["title"] == "Fixture Table"
    assert data(listings(factory.get("/?sort=newest")))["items"][0]["id"] == str(draft_id)
    assert data(categories(factory.get("/")))["items"][0]["id"] == str(category.pk)
    assert api.published_photo(factory.get("/"), draft_id, picture.pk).content == b"fixture jpeg"
    assert data(call(favorites, "PUT", listing_id=draft_id))["listing"]["title"] == "Fixture Table"
    assert call(favorites, "PUT", listing_id=draft_id).status_code == 200
    assert Favorite.objects.filter(user_id=seller, listing_id=draft_id).count() == 1
    assert data(call(favorites, "GET", actor=outsider))["items"] == []
    assert call(favorites, "DELETE", listing_id=draft_id, actor=outsider).status_code == 204
    assert len(data(call(favorites, "GET"))["items"]) == 1
    listing = data(call(api.own_listings, "GET"))["items"][0]
    assert listing["state"] == "published"
    data(call(
        api.listing_withdraw, "POST", listing_id=draft_id, version=listing["version"],
        body={"reason": "Test withdrawal"},
    ))
    assert detail(factory.get("/"), draft_id).status_code == 404
    assert api.published_photo(factory.get("/"), draft_id, picture.pk).status_code == 404
    assert data(call(favorites, "GET"))["items"][0]["listing"] is None
    assert call(favorites, "DELETE", listing_id=draft_id).status_code == 204
    assert data(call(favorites, "GET"))["items"] == []
"""
    )


def test_favorites_require_signed_identity_context():
    run_probe(
        """
from django.test import RequestFactory, override_settings
from kapo.favorites import favorites
factory = RequestFactory()
with override_settings(MARKETPLACE_GATEWAY_KEY="fixture-gateway-marketplace-private-key"):
    request = factory.get("/")
    request.META["kapo.account"] = 3
    assert favorites(request).status_code == 401
    request = factory.delete("/")
    request.META["kapo.account"] = 3
    assert favorites(request, listing_id=uuid4()).status_code == 401
"""
    )
