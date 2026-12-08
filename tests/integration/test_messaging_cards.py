"""Order cards in Messaging: redelivery is idempotent and history is participant-only."""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

SCENARIO = """
import json
from uuid import uuid4

import django
from django.conf import settings
from django.core.management import call_command

settings.configure(
    SECRET_KEY="disposable-messaging-fixture",
    INSTALLED_APPS=["kapo", "kapo_support"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
    DEFAULT_AUTO_FIELD="django.db.models.BigAutoField",
    USE_TZ=True,
    MESSAGING_GATEWAY_KEY="fixture-gateway-messaging-signing-key-0001",
    MESSAGING_COMMERCE_KEY="fixture-commerce-messaging-signing-key-0001",
)
django.setup()
call_command("migrate", verbosity=0)
call_command("makemigrations", "kapo", check=True, dry_run=True, verbosity=0)

from django.test import RequestFactory
from kapo_support.auth import sign_context

from kapo import api
from kapo.models import Message

factory = RequestFactory()
seller, buyer, outsider, listing = uuid4(), uuid4(), uuid4(), uuid4()


def system(payload, key="fixture-commerce-messaging-signing-key-0001", actor=None):
    token = sign_context(key=key, issuer="commerce", audience="messaging", actor=actor)
    request = factory.post(
        "/", data=json.dumps(payload), content_type="application/json",
        headers={"X-Kapo-Context": token},
    )
    return api.system_message(request)


def as_user(actor, view, *args, method="get", body=None):
    token = sign_context(key="fixture-gateway-messaging-signing-key-0001", issuer="gateway",
                         audience="messaging", actor=actor)
    request = getattr(factory, method)(
        "/", data=json.dumps(body) if body is not None else None,
        content_type="application/json", headers={"X-Kapo-Context": token},
    )
    response = view(request, *args)
    return response.status_code, json.loads(response.content)


def card(kind, audience, revision, status, slot):
    return {
        "dedup_key": f"order:1:{slot}", "listing_id": str(listing), "listing_title": "Lamp",
        "buyer_id": str(buyer), "seller_id": str(seller), "buyer_name": "kupujuci",
        "seller_name": "predajca", "kind": kind, "audience": audience,
        "card": {"order_id": "1", "status": status}, "card_revision": revision,
    }


assert system(card("order_request", "seller", 1, "awaiting_seller", "request")).status_code == 201
assert system(card("order_request", "seller", 1, "awaiting_seller", "request")).status_code == 200
assert system(card("order_sent", "buyer", 1, "awaiting_seller", "sent")).status_code == 201
assert Message.objects.count() == 2
assert system(card("order_request", "seller", 2, "accepted", "request")).status_code == 200
assert system(card("order_request", "seller", 1, "awaiting_seller", "request")).status_code == 200
assert Message.objects.get(dedup_key="order:1:request").card["status"] == "accepted"
assert system(card("order_outcome", "buyer", 2, "accepted", "outcome")).status_code == 201
assert system(card("order_outcome", "buyer", 2, "accepted", "outcome")).status_code == 200
assert Message.objects.count() == 3
forged = system(card("order_request", "seller", 3, "x", "request"), key="w" * 40)
assert forged.status_code in {401, 403}
assert system(card("order_request", "seller", 3, "x", "request"), actor=buyer).status_code == 403

status, listed = as_user(seller, api.conversations)
assert status == 200 and len(listed["items"]) == 1
conversation = listed["items"][0]["id"]
assert listed["items"][0]["counterpart_name"] == "kupujuci"
status, seller_view = as_user(seller, api.messages, conversation)
assert [m["kind"] for m in seller_view["items"]] == ["order_request"]
status, buyer_view = as_user(buyer, api.messages, conversation)
assert [m["kind"] for m in buyer_view["items"]] == ["order_sent", "order_outcome"]
assert buyer_view["conversation"]["unread_count"] == 2
status, _ = as_user(outsider, api.messages, conversation)
assert status == 404
assert as_user(outsider, api.conversations)[1]["items"] == []
last = buyer_view["items"][-1]["sequence"]
assert as_user(buyer, api.read, conversation, method="put",
               body={"last_read_sequence": last})[0] == 200
assert as_user(buyer, api.read, conversation, method="put",
               body={"last_read_sequence": 0})[1]["last_read_sequence"] == last
assert as_user(buyer, api.conversations)[1]["unread_total"] == 0
"""


def test_order_cards_are_deduplicated_and_participant_scoped():
    paths = (ROOT / "backend/messaging", ROOT / "packages/service-support")
    result = subprocess.run(
        [sys.executable, "-c", SCENARIO],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": os.pathsep.join(map(str, paths))},
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
