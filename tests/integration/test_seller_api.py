from test_listing_lifecycle import run_probe


def test_draft_page_batches_photos_and_latest_revisions():
    run_probe(
        """
import json
from uuid import UUID

from django.db import connection
from django.test import RequestFactory, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from kapo.api.listings import draft_collection, draft_resource
from kapo.drafts import create_draft
from kapo.models import DraftUpload, DraftUploadState, ListingRevision
from kapo_support.auth import sign_context

key = "fixture-gateway-marketplace-private-key"
factory = RequestFactory()
headers = {"X-Kapo-Context": sign_context(
    key=key, issuer="gateway", audience="marketplace", actor=seller,
)}
expected = {}
for _ in range(25):
    draft = create_draft(seller, category_id=category.pk)
    photos = []
    for position, state in enumerate((
        DraftUploadState.REJECTED, DraftUploadState.CLEANUP, DraftUploadState.VALIDATED,
    )):
        upload = DraftUpload.objects.create(
            draft=draft, position=position, state=state, mime="image/jpeg", size=1,
            checksum="a" * 64, upload_deadline=timezone.now(), validation_deadline=timezone.now(),
        )
        if state != DraftUploadState.CLEANUP:
            photos.append(str(upload.pk))
    for revision_number, state in enumerate(("approved", "pending"), start=1):
        latest = ListingRevision.objects.create(
            listing_id=draft.pk, revision_number=revision_number, title="Fixture",
            price_cents=100, condition="used", moderation_state=state,
        )
    expected[str(draft.pk)] = (photos, str(latest.pk))
create_draft(uuid4(), category_id=category.pk)

with override_settings(MARKETPLACE_GATEWAY_KEY=key, MARKETPLACE_SUPPLY_ENABLED=True):
    def page(params):
        request = factory.get("/api/v1/listing-drafts", params, headers=headers)
        with CaptureQueriesContext(connection) as queries:
            response = draft_collection(request)
        assert response.status_code == 200, response.content
        assert len(queries) <= 3, len(queries)
        return json.loads(response.content)

    first = page({"limit": 24})
    last = page({"limit": 24, "cursor": first["next_cursor"]})
    assert len(first["items"]) == 24 and len(last["items"]) == 1
    assert last["next_cursor"] is None
    items = first["items"] + last["items"]
    assert {item["id"] for item in items} == expected.keys()
    for item in items:
        photos, revision_id = expected[item["id"]]
        assert [photo["id"] for photo in item["photos"]] == photos
        assert item["moderation"]["revision_id"] == revision_id
        assert item["moderation"]["status"] == "pending"
        assert "photos" not in item["missing_required"]
    item = first["items"][0]
    request = factory.get("/api/v1/listing-drafts/" + item["id"], headers=headers)
    assert json.loads(draft_resource(request, draft_id=UUID(item["id"])).content) == item
"""
    )


def test_draft_upload_submission_and_public_catalog_at_http_boundary():
    run_probe(
        """
import json
from unittest.mock import patch

from django.db import connection
from django.test import RequestFactory, override_settings
from django.test.utils import CaptureQueriesContext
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
    with CaptureQueriesContext(connection) as queries:
        saved = data(call(favorites, "GET"))["items"]
    assert len(saved) == 1 and saved[0]["listing"]["id"] == str(draft_id)
    assert len(queries) == 3, len(queries)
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


def test_listing_assistance_uses_unsaved_edits_without_saving_them():
    run_probe(
        """
import json
from unittest.mock import patch
from uuid import UUID

from django.test import RequestFactory, override_settings
from kapo.api import listings as api
from kapo.drafts import create_draft
from kapo.models import Draft
from kapo_support.auth import sign_context

key = "fixture-gateway-marketplace-private-key"
factory = RequestFactory()
headers = {"X-Kapo-Context": sign_context(
    key=key, issuer="gateway", audience="marketplace", actor=seller,
)}
sent = []


def fake_ai(*args, payload, **kwargs):
    sent.append(payload)
    return {"analysis_available": True, "attributes": [], "questions": [], "pricing": None}


def ask(body, **params):
    request = factory.post(
        "/", data=json.dumps(body), content_type="application/json", headers=headers
    )
    return api.draft_assist(request, **params)


edits = {"category_id": str(category.pk), "price": {"currency": "EUR", "amount_cents": 4200}}
with override_settings(MARKETPLACE_GATEWAY_KEY=key, MARKETPLACE_SUPPLY_ENABLED=True), patch.object(
    api, "signed_json", side_effect=fake_ai
):
    # A form that was never saved gets suggestions and still has no draft.
    reply = ask({"message": "Oak chair", "photo_ids": [], "draft_version": 0, "fields": edits})
    assert reply.status_code == 200, reply.content
    assert "assistant" in json.loads(reply.content)
    assert Draft.objects.count() == 0
    assert sent[-1]["category_id"] == str(category.pk)
    assert sent[-1]["price_cents"] == 4200
    assert "listing_id" not in sent[-1]
    UUID(sent[-1]["id"])
    unsaved_photo = {"message": "Oak chair", "photo_ids": [str(seller)], "draft_version": 0}
    assert ask(unsaved_photo).status_code == 422
    invalid = {"message": "Oak chair", "photo_ids": [], "draft_version": 0,
               "fields": {"price": "free"}}
    assert ask(invalid).status_code == 422

    # Unsaved edits of a stored draft are used for the suggestion only.
    draft = create_draft(seller)
    body = {"message": "Oak chair", "photo_ids": [], "draft_version": 0, "fields": edits}
    reply = ask(body, draft_id=draft.pk)
    assert reply.status_code == 200, reply.content
    assert sent[-1]["id"] == str(draft.pk)
    assert sent[-1]["price_cents"] == 4200
    draft.refresh_from_db()
    assert draft.draft_version == 0
    assert draft.proposed_content == {}
"""
    )
