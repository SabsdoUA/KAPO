"""Direct chat and the KAPO system chat: idempotent sends, delivery and read states,
validated attachments, participant-only access and replay-safe system messages."""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

SCENARIO = r"""
import json
from io import BytesIO
from uuid import uuid4

import django
from django.conf import settings
from django.core.management import call_command

GATEWAY = "fixture-gateway-messaging-signing-key-0001"
NOTIFY = "fixture-notifications-messaging-key-00001"
settings.configure(
    SECRET_KEY="disposable-messaging-fixture",
    INSTALLED_APPS=["kapo", "kapo_support"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
    DEFAULT_AUTO_FIELD="django.db.models.BigAutoField",
    USE_TZ=True,
    MESSAGING_GATEWAY_KEY=GATEWAY,
    MESSAGING_COMMERCE_KEY="fixture-commerce-messaging-signing-key-0001",
    MESSAGING_NOTIFICATIONS_KEY=NOTIFY,
    MARKETPLACE_MESSAGING_KEY="unused",
    MESSAGING_IDENTITY_KEY="unused",
)
django.setup()
call_command("migrate", verbosity=0)
call_command("makemigrations", "kapo", check=True, dry_run=True, verbosity=0)

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory
from kapo_support.auth import sign_context
from PIL import Image

from kapo import api, clients
from kapo.models import Attachment, Message

factory = RequestFactory()
seller, buyer, outsider, listing = uuid4(), uuid4(), uuid4(), uuid4()
availability = {"value": "available"}
clients.listing_snapshot = lambda listing_id: {
    "seller_id": str(seller), "title": "Lamp", "image_url": "/media/lamp.jpg",
    "price_cents": 2500, "availability": availability["value"],
}
clients.display_names = lambda *ids: {str(seller): "predajca", str(buyer): "kupujuci"}
checked = []


def moderate(text):
    checked.append(text)
    if "kokain" in text:
        return {"outcome": "rejected", "violations": ["drugs"]}
    if "down" in text:
        raise clients.ApiProblem(503, "MODERATION_UNAVAILABLE", "Not checked.", retryable=True)
    return {"outcome": "allowed", "violations": []}


clients.moderate_message = moderate


def call(actor, view, *args, method="get", body=None, query=None, files=None):
    token = sign_context(key=GATEWAY, issuer="gateway", audience="messaging", actor=actor)
    if files is not None:
        request = factory.post("/", data=files, headers={"X-Kapo-Context": token})
    else:
        request = getattr(factory, method)(
            "/" + ("?" + query if query else ""),
            data=json.dumps(body) if body is not None else None,
            content_type="application/json", headers={"X-Kapo-Context": token},
        )
    response = view(request, *args)
    if response["Content-Type"].startswith("application/json"):
        return response.status_code, json.loads(response.content)
    return response.status_code, response


def notify(payload, key=NOTIFY):
    token = sign_context(key=key, issuer="notifications", audience="messaging")
    request = factory.post("/", data=json.dumps(payload), content_type="application/json",
                           headers={"X-Kapo-Context": token})
    return api.system_inbox(request).status_code


# Sellers cannot open a chat about their own listing.
assert call(seller, api.conversations, method="post", body={"listing_id": str(listing)})[1][
    "code"] == "OWN_LISTING"
status, opened = call(buyer, api.conversations, method="post", body={"listing_id": str(listing)})
assert status == 201 and opened["listing_price_cents"] == 2500, opened
chat = opened["id"]
assert call(buyer, api.conversations, method="post",
            body={"listing_id": str(listing)})[0] == 200
assert call(buyer, api.check_assistance, chat, method="post")[0] == 200
assert call(outsider, api.check_assistance, chat, method="post")[0] == 404
# The seller sees nothing until the buyer writes.
assert call(seller, api.conversations)[1]["items"] == []

status, sent = call(buyer, api.messages, chat, method="post",
                    body={"client_id": "client-0001", "text": "  Is it available?  ",
                          "listing_id": str(listing), "buyer_id": str(buyer),
                          "explicit_confirmation": True})
assert status == 201 and sent["text"] == "Is it available?" and sent["mine"], sent
# A retried send with the same key stores one message.
status, again = call(buyer, api.messages, chat, method="post",
                     body={"client_id": "client-0001", "text": "Is it available?"})
assert status == 200 and again["id"] == sent["id"]
assert Message.objects.filter(conversation_id=chat).count() == 1
assert call(buyer, api.messages, chat, method="post", body={"client_id": "client-0002"})[1][
    "code"] == "EMPTY_MESSAGE"
assert call(buyer, api.messages, chat, method="post",
            body={"client_id": "client-0003", "sticker": "not-a-sticker"})[0] == 422

confirmed = {"buyer_id": str(buyer), "listing_id": str(listing), "client_id": "client-0001",
             "text": "Is it available?", "explicit_confirmation": True}
assert call(buyer, api.messages, chat, method="post", body=confirmed)[0] == 200
for patch, expected in [
    ({"buyer_id": str(uuid4())}, 403), ({"listing_id": str(uuid4())}, 403),
    ({"explicit_confirmation": False}, 422),
    ({"text": "different"}, 409),
]:
    assert call(buyer, api.messages, chat, method="post", body=confirmed | patch)[0] == expected
assert call(seller, api.messages, chat, method="post", body=confirmed)[0] == 403
availability["value"] = "sold"
assert call(buyer, api.messages, chat, method="post",
            body=confirmed | {"client_id": "client-sold"})[0] == 409
availability["value"] = "available"
# Sent, then delivered when the seller's client fetches, then read.
status, view = call(buyer, api.messages, chat)
assert view["items"][-1]["status"] == "sent"
status, inbox = call(seller, api.conversations)
assert inbox["items"][0]["unread_count"] == 1 and inbox["unread_total"] == 1
assert call(buyer, api.messages, chat)[1]["items"][-1]["status"] == "delivered"
assert call(seller, api.read, chat, method="put", body={"last_read_sequence": 1})[0] == 200
assert call(buyer, api.messages, chat)[1]["items"][-1]["status"] == "read"
assert call(seller, api.conversations)[1]["unread_total"] == 0

# Moderation: a rejected message stays with its sender, marked rejected; a failed check
# stores nothing and reports a distinct, retryable status. Stickers are not checked.
checked.clear()
status, blocked = call(buyer, api.messages, chat, method="post",
                       body={"client_id": "client-0005", "text": "mam kokain"})
assert status == 201 and blocked["status"] == "rejected", blocked
assert blocked["violations"] == ["drugs"]
assert "mam kokain" not in [m["text"] for m in call(seller, api.messages, chat)[1]["items"]]
assert call(seller, api.conversations)[1]["items"][0]["last_message"]["text"] != "mam kokain"
assert call(buyer, api.messages, chat)[1]["items"][-1]["status"] == "rejected"
# A retried rejected send is answered from storage, not checked again.
assert call(buyer, api.messages, chat, method="post",
            body={"client_id": "client-0005", "text": "mam kokain"})[1]["id"] == blocked["id"]
assert checked == ["mam kokain"]
status, failed = call(buyer, api.messages, chat, method="post",
                      body={"client_id": "client-0006", "text": "moderation down"})
assert status == 503 and failed["code"] == "MODERATION_UNAVAILABLE", failed
assert not Message.objects.filter(dedup_key__endswith=":client-0006").exists()
call(seller, api.read, chat, method="put", body={"last_read_sequence": 99})
assert call(buyer, api.messages, chat)[1]["items"][-1]["status"] == "rejected"

# Outsiders learn nothing.
assert call(outsider, api.messages, chat)[0] == 404
assert call(outsider, api.messages, chat, method="post",
            body={"client_id": "client-0009", "text": "hi"})[0] == 404

# Photos are re-encoded without metadata; previews exist; fakes are rejected.
buffer = BytesIO()
image = Image.new("RGB", (3000, 1000), (200, 100, 50))
exif = Image.Exif()
exif[0x010F] = "SecretCam"
image.save(buffer, format="JPEG", exif=exif)
photo = SimpleUploadedFile("../../holiday.JPG", buffer.getvalue(), content_type="image/png")
status, uploaded = call(seller, api.upload, chat, files={"file": photo})
assert status == 201 and uploaded["kind"] == "image", uploaded
assert uploaded["name"] == "holiday.jpg" and uploaded["width"] == 2048
stored = Attachment.objects.get(pk=uploaded["id"])
assert b"SecretCam" not in bytes(stored.data) and stored.preview
fake = SimpleUploadedFile("note.pdf", b"MZ\x90\x00 not a pdf", content_type="application/pdf")
assert call(seller, api.upload, chat, files={"file": fake})[1]["code"] == "UNSUPPORTED_FILE"
pdf = SimpleUploadedFile("offer.pdf", b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n")
status, document = call(seller, api.upload, chat, files={"file": pdf})
assert status == 201 and document["kind"] == "file"
assert document["content_type"] == "application/pdf"
# Before sending, only the uploader can fetch the file.
assert call(buyer, api.attachment, chat, uploaded["id"])[0] == 404
status, sent = call(seller, api.messages, chat, method="post",
                    body={"client_id": "seller-0001", "text": "Photos",
                          "attachment_ids": [uploaded["id"], document["id"]]})
assert status == 201 and [a["kind"] for a in sent["attachments"]] == ["image", "file"]
assert call(seller, api.messages, chat, method="post",
            body={"client_id": "seller-0002", "attachment_ids": [uploaded["id"]]})[1][
    "code"] == "ATTACHMENT_UNAVAILABLE"
status, download = call(buyer, api.attachment, chat, document["id"])
assert status == 200 and download["Content-Disposition"].startswith("attachment")
assert download["X-Content-Type-Options"] == "nosniff"
status, preview = call(buyer, api.attachment, chat, uploaded["id"], query="variant=preview")
assert status == 200 and preview["Content-Type"] == "image/jpeg"
assert call(outsider, api.attachment, chat, uploaded["id"])[0] == 404

status, sticker = call(buyer, api.messages, chat, method="post",
                       body={"client_id": "client-0004", "sticker": "thanks"})
assert status == 201 and sticker["sticker"] == "thanks" and sticker["kind"] == "sticker"

# History pages backwards and polls forwards.
for number in range(5):
    call(buyer, api.messages, chat, method="post",
         body={"client_id": f"bulk-{number:04d}", "text": f"m{number}"})
status, page = call(seller, api.messages, chat, query="limit=3")
assert [m["text"] for m in page["items"]] == ["m2", "m3", "m4"] and page["has_more"]
first = page["items"][0]["sequence"]
status, older = call(seller, api.messages, chat, query=f"before={first}&limit=50")
assert older["items"][-1]["sequence"] == first - 1 and older["has_more"] is False
status, newer = call(seller, api.messages, chat, query=f"after={first}")
assert [m["text"] for m in newer["items"]] == ["m3", "m4"]

# Unavailable listings cannot start new chats, but existing ones continue.
availability["value"] = "unavailable"
assert call(outsider, api.conversations, method="post",
            body={"listing_id": str(listing)})[1]["code"] == "LISTING_UNAVAILABLE"
assert call(buyer, api.conversations, method="post",
            body={"listing_id": str(listing)})[0] == 200

# The KAPO chat is pinned, written only by Notifications and deduplicated.
assert call(buyer, api.conversations)[1]["system"]["unread_count"] == 0
match = {"dedup_key": f"saved_match:{buyer}:{listing}", "user_id": str(buyer),
         "kind": "saved_match", "card": {"listing_id": str(listing), "listing_version": 3}}
assert notify(match) == 201
assert notify(match) == 200
assert notify(match, key="w" * 41) in {401, 403}
assert notify({**match, "user_id": str(seller)}) == 409
status, listed = call(buyer, api.conversations)
assert listed["system"]["unread_count"] == 1 and listed["system"]["pinned"]
assert listed["unread_total"] == listed["system"]["unread_count"] + sum(
    item["unread_count"] for item in listed["items"])
status, system = call(buyer, api.system_messages)
assert [m["kind"] for m in system["items"]] == ["saved_match"]
assert call(seller, api.system_messages)[1]["items"] == []
assert call(buyer, api.system_read, method="put", body={"last_read_sequence": 99})[1][
    "last_read_sequence"] == 1
assert call(buyer, api.conversations)[1]["system"]["unread_count"] == 0

# Per-account pin, mute and block settings.
other_listing = uuid4()
clients.listing_snapshot = lambda listing_id: {
    "seller_id": str(seller), "title": "Chair", "image_url": "", "price_cents": 100,
    "availability": "available",
}
second = call(buyer, api.conversations, method="post",
              body={"listing_id": str(other_listing)})[1]["id"]
offer = confirmed | {"client_id": "second-0001", "listing_id": str(other_listing),
                     "text": "Could I collect for €40 on Friday?"}
assert call(buyer, api.messages, second, method="post", body=offer)[0] == 201
assert call(buyer, api.messages, second, method="post", body=offer)[0] == 200
assert [m["text"] for m in call(seller, api.messages, second)[1]["items"]] == [offer["text"]]
assert [row["id"] for row in call(buyer, api.conversations)[1]["items"]][0] == second
prefs = lambda actor, body, chat=chat: call(actor, api.preferences, chat, method="put", body=body)
assert prefs(buyer, {})[0] == 422 and prefs(buyer, {"pinned": "yes"})[0] == 422
assert prefs(outsider, {"pinned": True})[0] == 404
status, pinned = prefs(buyer, {"pinned": True})
assert status == 200 and pinned["pinned"] and pinned["counterpart_id"] == str(seller)
listed = call(buyer, api.conversations)[1]
assert [row["id"] for row in listed["items"]] == [chat, second]
# Settings belong to one account: the seller's list is untouched.
assert not [row for row in call(seller, api.conversations)[1]["items"] if row["pinned"]]
assert not prefs(buyer, {"pinned": False})[1]["pinned"]
assert [row["id"] for row in call(buyer, api.conversations)[1]["items"]][0] == second

# Muted: messages still arrive and count in the chat, but not in the account total.
assert prefs(seller, {"muted": True})[1]["muted"]
call(buyer, api.messages, chat, method="post", body={"client_id": "muted-0001", "text": "Ping"})
inbox = call(seller, api.conversations)[1]
row = next(item for item in inbox["items"] if item["id"] == chat)
assert row["muted"] and row["unread_count"] > 0
assert inbox["unread_total"] == sum(i["unread_count"] for i in inbox["items"] if not i["muted"])
assert call(seller, api.messages, chat)[1]["items"][-1]["text"] == "Ping"
assert not prefs(seller, {"muted": False})[1]["muted"]

# Blocked: neither side can send; history stays; unblocking restores sending.
before = Message.objects.filter(conversation_id=chat).count()
assert prefs(seller, {"blocked": True})[1]["blocked"]
assert not call(buyer, api.conversations)[1]["items"][0]["blocked"]
for actor, key in ((buyer, "blocked-0001"), (seller, "blocked-0002")):
    status, body = call(actor, api.messages, chat, method="post",
                        body={"client_id": key, "text": "Hello?"})
    assert status == 403 and body["code"] == "USER_BLOCKED", body
assert call(buyer, api.check_assistance, chat, method="post")[0] == 403
# The block covers every chat between the two accounts.
assert call(buyer, api.messages, second, method="post",
            body={"client_id": "blocked-0003", "text": "Hi"})[0] == 403
assert Message.objects.filter(conversation_id=chat).count() == before
assert len(call(buyer, api.messages, chat)[1]["items"]) > 0
assert not prefs(seller, {"blocked": False})[1]["blocked"]
assert call(buyer, api.messages, chat, method="post",
            body={"client_id": "blocked-0001", "text": "Hello?"})[0] == 201

# Commerce learns which chats show both people writing (a pickup could be arranged).
def candidates(body, key="fixture-commerce-messaging-signing-key-0001"):
    token = sign_context(key=key, issuer="commerce", audience="messaging")
    request = factory.post("/", data=json.dumps(body), content_type="application/json",
                           headers={"X-Kapo-Context": token})
    response = api.pickup_candidates(request)
    return response.status_code, json.loads(response.content)

status, found = candidates({"buyer_id": str(buyer), "seller_id": str(seller)})
assert status == 200 and [row["conversation_id"] for row in found["items"]] == [chat], found
assert candidates({"buyer_id": str(buyer), "seller_id": str(seller)}, key="w" * 41)[0] in {401, 403}
assert call(seller, api.messages, second, method="post",
            body={"client_id": "reply-0001", "text": "Friday works."})[0] == 201
assert call(buyer, api.messages, second)[1]["items"][-1]["text"] == "Friday works."
assert "Friday works." not in [m["text"] for m in call(buyer, api.messages, chat)[1]["items"]]
# Only persisted, seller-visible greetings count, scoped by buyer and listing.
from datetime import timedelta
from unittest.mock import patch

def context(item, actor=buyer):
    status, page = call(actor, api.conversations, query=f"listing_id={item}")
    assert status == 200
    return page["items"]

assert not context(other_listing, outsider)
assert context(other_listing)[0]["recent_messages"][0] == {"mine": False, "text": "Friday works."}
intro = offer | {"client_id": "hello-0001", "automatic_greeting": True,
                 "text": "Dobrý deň, je možný osobný odber?"}
assert not context(other_listing)[0]["recent_greeting"]
for key, text, status in [("failed-001", "Hello, down", 503), ("rejected-001", "Hi, kokain", 201)]:
    result = call(buyer, api.messages, second, method="post",
                  body=intro | {"client_id": key, "text": text})
    assert result[0] == status, result
assert not context(other_listing)[0]["recent_greeting"]
status, greeting = call(buyer, api.messages, second, method="post", body=intro)
assert status == 201, greeting
assert call(buyer, api.messages, second, method="post", body=intro)[0] == 200
assert context(other_listing)[0]["recent_greeting"]
assert context(listing)[0]["recent_greeting"]  # The earlier manual Hello? in this chat.
stale = intro | {"client_id": "hello-0002"}
status, conflict = call(buyer, api.messages, second, method="post", body=stale)
assert status == 409 and conflict["code"] == "GREETING_ALREADY_SENT"
when = Message.objects.get(pk=greeting["id"]).created_at
with patch.object(api.timezone, "now", return_value=when + timedelta(hours=24, microseconds=-1)):
    assert context(other_listing)[0]["recent_greeting"]
with patch.object(api.timezone, "now", return_value=when + timedelta(hours=24)):
    assert not context(other_listing)[0]["recent_greeting"]
    assert call(buyer, api.messages, second, method="post", body=stale)[0] == 201
    assert context(other_listing)[0]["recent_greeting"]
    manual = intro | {"client_id": "hello-manual", "automatic_greeting": False}
    assert call(buyer, api.messages, second, method="post", body=manual)[0] == 201
"""


def test_direct_and_system_chat():
    paths = (ROOT / "backend/messaging", ROOT / "packages/service-support")
    result = subprocess.run(
        [sys.executable, "-c", SCENARIO],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": os.pathsep.join(map(str, paths))},
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
