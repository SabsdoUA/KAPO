"""Verify scoped AI input, grounded proposals and visible pricing provenance."""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_listing_assistance_cannot_override_seller_or_invent_evidence():
    code = """
from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

from kapo.listing_assistant import Comparable, SellerDraft, assist_listing, price_options
from kapo_support.adapters import Outcome, ProviderResult
from kapo_support.http import ApiProblem

owner, draft_id, photo, hidden_photo = uuid4(), uuid4(), uuid4(), uuid4()
draft = SellerDraft(
    draft_id, owner, 3, uuid4(),
    {"material": {"type": "string", "required": True},
     "width": {"type": "integer", "required": True},
     "brand": {"type": "string", "required": False}},
    {"brand": "Seller's brand"},
    {photo: "scoped-derivative", hidden_photo: "other-derivative"},
)
ask = Comparable(uuid4(), "asking", 18000)
sales = [Comparable(uuid4(), "verified_sold", cents) for cents in (10000, 12000, 14000)]


def analyze(images, message, schema):
    assert images == ["scoped-derivative"]
    assert message == "Oak desk"
    assert set(schema) == {"material", "width", "brand"}
    return ProviderResult(Outcome.SUCCEEDED, datetime.now(UTC), value={
        "proposed_attributes": [
            {"attribute": "brand", "value": "Model brand", "confidence": "high",
             "evidence": {"photo_id": str(photo)}},
            {"attribute": "width", "value": 60, "confidence": "high",
             "evidence": {"photo_id": str(hidden_photo)}},
            {"attribute": "width", "value": 70, "confidence": "low",
             "evidence": {"photo_id": str(photo)}},
            {"attribute": "width", "value": 80, "confidence": "high",
             "evidence": {"quote": "Oak desk"}},
            {"attribute": "moderation_state", "value": "approved", "confidence": "high",
             "evidence": {"photo_id": str(photo)}},
            {"attribute": "material", "value": "Oak", "confidence": "high",
             "evidence": {"quote": "Oak"}},
        ]
    })


def request(**overrides):
    options = {
        "actor": owner, "draft_id": draft_id, "draft_version": 3, "message": "Oak desk",
        "photo_ids": [photo], "locale": "en", "load_draft": lambda *_: draft,
        "comparables_for": lambda _: [ask, *sales], "analyze": analyze,
    }
    return assist_listing(**(options | overrides))


def problem(status, **changes):
    try:
        request(**changes)
    except ApiProblem as error:
        assert error.status == status
    else:
        raise AssertionError("Untrusted request was accepted")


problem(404, actor=uuid4())
problem(404, load_draft=lambda *_: replace(draft, id=uuid4()))
problem(412, draft_version=2)
problem(422, photo_ids=[uuid4()])
response = request()
assert response.analysis_available and response.draft_version == 3
assert response.attributes == [
    {"attribute": "material", "value": "Oak", "confidence": "high",
     "evidence": {"quote": "Oak"}}
]
assert any("width" in question for question in response.questions)
assert response.pricing["confidence"] == "normal"
assert {row["kind"] for row in response.pricing["evidence"]} == {"asking", "verified_sold"}
assert [row["price"]["amount_cents"] for row in response.pricing["strategies"]] == [
    10800, 12000, 13200,
]
assert draft.attributes == {"brand": "Seller's brand"} and draft.version == 3


def offline(*_):
    raise ConnectionError("Synthetic provider is offline")


recovery = request(analyze=offline, comparables_for=lambda _: [ask, ask], locale="sk")
assert not recovery.analysis_available and not recovery.attributes
assert recovery.pricing["confidence"] == "low"
assert len(recovery.pricing["evidence"]) == 1
assert recovery.pricing["strategies"][0]["label"] == "Rýchly predaj"
assert price_options([], None, "en") is None
assert price_options([], 10000, "en")["evidence"] == []

import json
import django
from django.conf import settings
from django.core.management import call_command
from django.test import RequestFactory
from kapo.listing_api import listing_assistance
from kapo_support.auth import sign_context

key = "fixture-marketplace-ai-service-key"
settings.configure(
    SECRET_KEY="fixture-secret", MARKETPLACE_AI_KEY=key, AI_MODEL="fake",
    INSTALLED_APPS=["kapo"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
    DEFAULT_AUTO_FIELD="django.db.models.BigAutoField",
)
django.setup()
call_command("migrate", verbosity=0)
call_command("makemigrations", "kapo", check=True, dry_run=True, verbosity=0)
from kapo.pricing_evidence import (
    SourceConflict, comparables_for, record_asking_price, record_completed_sale
)

asking_id, sale_listing, sale_item = uuid4(), uuid4(), uuid4()
assert record_asking_price(
    asking_id, version=2, category_id=draft.category_id, amount_cents=17000, visible=True
)
assert not record_asking_price(
    asking_id, version=1, category_id=draft.category_id, amount_cents=16000, visible=True
)
try:
    record_asking_price(
        asking_id, version=2, category_id=draft.category_id, amount_cents=16000, visible=True
    )
except SourceConflict:
    pass
else:
    raise AssertionError("An asking source version changed its price")
assert record_completed_sale(
    sale_item, version=1, listing_id=sale_listing, category_id=draft.category_id,
    paid_item_cents=12500, completed=False,
)
assert [(row.kind, row.amount_cents) for row in comparables_for(draft)] == [("asking", 17000)]
assert record_completed_sale(
    sale_item, version=2, listing_id=sale_listing, category_id=draft.category_id,
    paid_item_cents=12500, completed=True,
)
assert {(row.kind, row.amount_cents) for row in comparables_for(draft)} == {
    ("asking", 17000), ("verified_sold", 12500),
}
factory = RequestFactory()
body = {
    "id": str(draft.id), "version": 3, "message": "material: dub", "photos": [],
    "category_id": str(draft.category_id), "rules": dict(draft.category_rules),
    "attributes": dict(draft.attributes), "price_cents": 10000, "locale": "sk",
}

def call(issuer, actor):
    token = sign_context(key=key, issuer=issuer, audience="ai-search", actor=actor)
    return listing_assistance(factory.post(
        "/", data=body, content_type="application/json", headers={"X-Kapo-Context": token},
    ))

assert call("gateway", owner).status_code == 401
assert call("marketplace", None).status_code == 403
reply = call("marketplace", owner)
assert reply.status_code == 200 and reply["Cache-Control"] == "no-store"
assert json.loads(reply.content)["attributes"][0]["value"] == "dub"
assert json.loads(reply.content)["pricing"]["strategies"][1]["price"]["amount_cents"] == 12500
"""
    paths = (ROOT / "backend/ai-search", ROOT / "packages/service-support")
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": os.pathsep.join(map(str, paths))},
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
