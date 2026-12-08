"""Listings in the "Darujem zadarmo" category are always priced at 0 EUR."""

from test_listing_lifecycle import run_probe

FREE = """
from uuid import UUID

from kapo.drafts import FREE_CATEGORY_ID

free, _ = Category.objects.get_or_create(
    pk=UUID(FREE_CATEGORY_ID),
    defaults={"labels": {"en": "Free to give away", "sk": "Darujem zadarmo"}},
)
zero = {"currency": "EUR", "amount_cents": 0}
price = {"currency": "EUR", "amount_cents": 2500}
"""


def test_free_category_drafts_keep_a_zero_price():
    run_probe(
        FREE
        + """
from kapo.drafts import create_draft, get_draft, publication_errors, save_draft
from kapo.models import Draft


def save(current, fields=None, confirmations=None):
    return save_draft(
        seller, current.pk, str(current.draft_version), fields=fields,
        confirmed_fields=confirmations,
    )


assert create_draft(seller, category_id=free.pk).proposed_content["price"] == zero

draft = save(create_draft(seller, category_id=category.pk), {"price": price})
assert draft.proposed_content["price"] == price
# Choosing the free category replaces the price the seller entered.
draft = save(draft, {"category_id": str(free.pk)})
assert get_draft(seller, draft.pk).proposed_content["price"] == zero
# An explicit nonzero price is refused, alone or together with the category.
error = problem(422, lambda: save(draft, {"price": price}))
assert "always free" in error.body["field_errors"]["price"][0]
other = save(create_draft(seller, category_id=category.pk), {"price": price})
problem(422, lambda: save(other, {"category_id": str(free.pk), "price": price}))
assert get_draft(seller, other.pk).proposed_content["price"] == price
draft = save(draft, {"price": zero}, ["price"])
assert "price" not in publication_errors(draft)
# Leaving the category drops the imposed 0 EUR unless the seller sends a price.
left = save(draft, {"category_id": str(category.pk)})
assert "price" not in left.proposed_content
again = save(left, {"category_id": str(free.pk)})
back = save(again, {"category_id": str(category.pk), "price": price})
assert back.proposed_content["price"] == price

# A draft saved before the rule existed cannot be published with its old price,
# and its next save brings the price to 0 EUR.
legacy = create_draft(seller, category_id=free.pk)
Draft.objects.filter(pk=legacy.pk).update(
    proposed_content=legacy.proposed_content | {"price": price}, confirmed_fields=["price"]
)
legacy = get_draft(seller, legacy.pk)
assert "always free" in publication_errors(legacy)["price"][0]
assert save(legacy, {"title": "Old chair"}).proposed_content["price"] == zero
"""
    )


def test_api_cannot_save_or_publish_a_nonzero_free_price():
    run_probe(
        FREE
        + """
import json
from unittest.mock import patch

from django.test import RequestFactory, override_settings
from kapo.api import listings as api
from kapo.models import Draft
from kapo_support.auth import sign_context

key = "fixture-gateway-marketplace-private-key"
factory = RequestFactory()


def call(view, method, *, body=None, version=None, op="fixture", **params):
    headers = {
        "Idempotency-Key": op,
        "X-Kapo-Context": sign_context(
            key=key, issuer="gateway", audience="marketplace", actor=seller
        ),
    }
    if version is not None:
        headers["If-Match"] = str(version)
    return view(factory.generic(
        method, "/", data=json.dumps(body) if body is not None else "",
        content_type="application/json", headers=headers,
    ), **params)


with override_settings(
    MARKETPLACE_GATEWAY_KEY=key, MARKETPLACE_SUPPLY_ENABLED=True,
    SECRET_KEY="fixture-secret-long-enough-for-api-cursors",
), patch.object(api, "_verify_publish"):
    created = call(api.draft_collection, "POST", body={"category": str(free.pk)})
    assert created.status_code == 201, created.content
    draft = json.loads(created.content)
    draft_id = UUID(draft["id"])
    assert draft["proposed_fields"]["price"] == zero
    refused = call(
        api.draft_resource, "PATCH", draft_id=draft_id, version=draft["version"],
        body={"fields": {"price": price}, "confirmed_fields": []},
    )
    assert refused.status_code == 422, refused.content
    assert "price" in json.loads(refused.content)["field_errors"]
    assert Draft.objects.get(pk=draft_id).proposed_content["price"] == zero

    # Even a draft forced to a nonzero price in storage cannot be submitted.
    stored = Draft.objects.get(pk=draft_id)
    Draft.objects.filter(pk=draft_id).update(
        proposed_content=stored.proposed_content | {"price": price}, confirmed_fields=["price"]
    )
    draft = json.loads(call(api.draft_resource, "GET", draft_id=draft_id).content)
    submitted = call(
        api.draft_submit, "POST", draft_id=draft_id, version=draft["version"],
        body={"confirmed_revision_hash": draft["confirmation_hash"], "explicit_confirmation": True},
    )
    assert submitted.status_code == 422, submitted.content
    assert "price" in json.loads(submitted.content)["field_errors"]
"""
    )
