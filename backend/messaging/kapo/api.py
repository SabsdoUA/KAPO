"""Direct listing conversations, the official KAPO system chat, and system cards.

Buyers start a conversation from a listing; both participants exchange text, photos,
documents and stickers. Commerce posts order cards, and Notifications posts the
messages of each account's pinned KAPO chat. Every write is keyed by a stable
deduplication key, so a retried send or a redelivered notice is stored once.
Unrelated accounts cannot learn that a conversation or an attachment exists.
"""

import re
from datetime import timedelta
from urllib.parse import quote
from uuid import UUID

from django.conf import settings
from django.db import IntegrityError, OperationalError, transaction
from django.db.models import Exists, F, OuterRef, Prefetch, Q, Subquery
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from kapo_support.http import ApiProblem
from kapo_support.private_api import caller, json_body

from . import attachments as uploads
from . import clients
from .models import (
    Attachment,
    Audience,
    Block,
    ChatPreference,
    Conversation,
    Message,
    MessageKind,
    ReadCursor,
    SystemInbox,
    SystemMessage,
    SystemMessageKind,
)

SYSTEM_KINDS = {MessageKind.ORDER_REQUEST, MessageKind.ORDER_SENT, MessageKind.ORDER_OUTCOME}
STICKERS = {
    "hello",
    "thanks",
    "deal",
    "question",
    "love",
    "wait",
    "party",
    "box",
    "sad",
    "laugh",
    "cool",
    "sleep",
}
TEXT_LIMIT = 4000
ATTACHMENTS_PER_MESSAGE = 10
PENDING_UPLOADS = 20
SEND_RATE = 30  # messages a minute for one sender
CLIENT_ID = re.compile(r"[A-Za-z0-9_-]{8,64}")
SYSTEM_ID = "system"


def _handle(view):
    @csrf_exempt
    def wrapped(request, *args, **kwargs):
        try:
            response = view(request, *args, **kwargs)
        except ApiProblem as error:
            response = error.response()
        except OperationalError:
            response = ApiProblem(
                503, "MESSAGING_UNAVAILABLE", "Messages are unavailable.", retryable=True
            ).response()
        if "Cache-Control" not in response:
            response["Cache-Control"] = "no-store"
        return response

    return wrapped


def _actor(request):
    context = caller(
        request, key=settings.MESSAGING_GATEWAY_KEY, issuer="gateway", audience="messaging"
    )
    if context.actor is None:
        raise ApiProblem(401, "AUTHENTICATION_REQUIRED", "Sign in to view messages.")
    return context.actor


def _method(request, *allowed):
    if request.method not in allowed:
        raise ApiProblem(405, "METHOD_NOT_ALLOWED", "This method is not supported.")


def _role(conversation, actor):
    if conversation.buyer_id == actor:
        return Audience.BUYER
    if conversation.seller_id == actor:
        return Audience.SELLER
    return None


def _visible(actor_role):
    return Q(audience=Audience.BOTH) | Q(audience=actor_role)


def _attachment(row, conversation_id):
    base = f"/api/v1/conversations/{conversation_id}/attachments/{row.id}"
    return {
        "id": str(row.id),
        "kind": row.kind,
        "name": row.name,
        "content_type": row.content_type.partition(";")[0],
        "size": row.size,
        "width": row.width,
        "height": row.height,
        "url": base,
        "preview_url": base + "?variant=preview" if row.kind == "image" else None,
    }


def _status(row, actor, counterpart):
    if row.sender_id != actor:
        return None
    if row.moderation.get("outcome") == "rejected":
        return "rejected"
    if counterpart is not None and counterpart.last_read_sequence >= row.sequence:
        return "read"
    if counterpart is not None and counterpart.last_delivered_sequence >= row.sequence:
        return "delivered"
    return "sent"


def _message(row, actor=None, counterpart=None):
    files = getattr(row, "prefetched_files", None)
    return {
        "id": str(row.id),
        "sequence": row.sequence,
        "kind": row.kind,
        "system": row.sender_id is None,
        "mine": actor is not None and row.sender_id == actor,
        "status": _status(row, actor, counterpart),
        "violations": row.moderation.get("violations", []),
        "text": row.text,
        "sticker": row.card.get("sticker") if row.kind == MessageKind.STICKER else None,
        "card": row.card if row.kind in SYSTEM_KINDS else {},
        "card_revision": row.card_revision,
        "attachments": [_attachment(item, row.conversation_id) for item in files or ()],
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


def _with_files(queryset):
    return queryset.prefetch_related(
        Prefetch(
            "attachments",
            queryset=Attachment.objects.defer("data", "preview").order_by("position"),
            to_attr="prefetched_files",
        )
    )


def _cursor(conversation, user_id):
    return ReadCursor.objects.filter(conversation=conversation, user_id=user_id).first()


def _counterpart(conversation, actor):
    return conversation.seller_id if conversation.buyer_id == actor else conversation.buyer_id


def _blocked(a, b):
    """True while either account blocks the other."""
    return Block.objects.filter(
        Q(blocker_id=a, blocked_id=b) | Q(blocker_id=b, blocked_id=a)
    ).exists()


def _summary(conversation, actor, cursor=None, preference=None):
    role = _role(conversation, actor)
    visible = conversation.messages.filter(_visible(role))
    cursor = cursor or _cursor(conversation, actor)
    read = cursor.last_read_sequence if cursor else 0
    last = _with_files(visible.order_by("-sequence")).first()
    counterpart_id = _counterpart(conversation, actor)
    counterpart = _cursor(conversation, counterpart_id)
    if preference is None:
        preference = (
            ChatPreference.objects.filter(conversation=conversation, user_id=actor).first()
            or ChatPreference()
        )
    return {
        "id": str(conversation.id),
        "kind": "direct",
        "counterpart_id": str(counterpart_id),
        "pinned": preference.pinned_at is not None,
        "muted": preference.muted,
        "blocked": Block.objects.filter(blocker_id=actor, blocked_id=counterpart_id).exists(),
        "listing_id": str(conversation.listing_id),
        "listing_title": conversation.listing_title,
        "listing_image_url": conversation.listing_image_url,
        "listing_price_cents": conversation.listing_price_cents,
        "role": role,
        "counterpart_name": conversation.seller_name
        if role == Audience.BUYER
        else conversation.buyer_name,
        "unread_count": visible.filter(sequence__gt=read).exclude(sender_id=actor).count(),
        "last_message": _message(last, actor, counterpart) if last else None,
        "updated_at": conversation.updated_at,
    }


def _system_message(row):
    return {
        "id": str(row.id),
        "sequence": row.sequence,
        "kind": row.kind,
        "system": True,
        "mine": False,
        "status": None,
        "violations": [],
        "text": row.text,
        "sticker": None,
        "card": row.card,
        "card_revision": 0,
        "attachments": [],
        "created_at": row.created_at,
        "updated_at": row.created_at,
    }


def _system_summary(actor):
    inbox = SystemInbox.objects.filter(pk=actor).first()
    last = inbox.messages.order_by("-sequence").first() if inbox else None
    return {
        "id": SYSTEM_ID,
        "kind": "system",
        "pinned": True,
        "listing_id": None,
        "listing_title": "KAPO",
        "listing_image_url": "",
        "listing_price_cents": None,
        "role": None,
        "counterpart_name": "KAPO",
        "unread_count": inbox.last_sequence - inbox.last_read_sequence if inbox else 0,
        "last_message": _system_message(last) if last else None,
        "updated_at": inbox.updated_at if inbox else None,
    }


def _mark_delivered(conversation, actor, cursor=None):
    """The account's client has fetched everything up to the latest message."""
    cursor = cursor or _cursor(conversation, actor)
    if cursor is None:
        try:
            with transaction.atomic():
                return ReadCursor.objects.create(
                    conversation=conversation,
                    user_id=actor,
                    last_delivered_sequence=conversation.last_sequence,
                )
        except IntegrityError:
            cursor = _cursor(conversation, actor)
    if cursor.last_delivered_sequence < conversation.last_sequence:
        ReadCursor.objects.filter(
            pk=cursor.pk, last_delivered_sequence__lt=conversation.last_sequence
        ).update(last_delivered_sequence=conversation.last_sequence)
        cursor.last_delivered_sequence = conversation.last_sequence
    return cursor


GREETING = re.compile(
    r"^(?:hello|hi|hey|greetings|good (?:morning|afternoon|evening)|dobr[yý] (?:de[nň]|ve[cč]er)"
    r"|dobr[eé] r[aá]no|ahoj(?:te)?|zdrav[ií]m|čau|привіт|добрий день|здравствуйте|привет)\b",
    re.IGNORECASE,
)


def _recent_greeting(conversation, now):
    # Include manual greetings and messages sent before the assistant existed.
    texts = (
        conversation.messages.filter(
            sender_id=conversation.buyer_id,
            audience=Audience.BOTH,
            kind=MessageKind.TEXT,
            created_at__gt=now - timedelta(hours=24),
        )
        .order_by("-created_at")
        .values_list("text", flat=True)
    )
    return any(GREETING.match(text.lstrip()) for text in texts.iterator())


def _listing_context(actor, value):
    try:
        listing = UUID(value)
    except ValueError:
        raise ApiProblem(422, "INVALID_FIELDS", "Choose a listing.") from None
    items = []
    for chat in Conversation.objects.filter(buyer_id=actor, listing_id=listing):
        if _blocked(actor, chat.seller_id):
            raise ApiProblem(403, "USER_BLOCKED", "Messages between these accounts are blocked.")
        recent = (
            chat.messages.filter(audience=Audience.BOTH, kind=MessageKind.TEXT)
            .exclude(text="")
            .order_by("-sequence")
            .values_list("sender_id", "text")[:6]
        )
        items.append(
            {
                "id": str(chat.pk),
                "listing_id": str(listing),
                "buyer_id": str(actor),
                "seller_id": str(chat.seller_id),
                "created_at": chat.created_at,
                "recent_greeting": _recent_greeting(chat, timezone.now()),
                "recent_messages": [
                    {"mine": sender == actor, "text": text} for sender, text in recent
                ],
            }
        )
    return JsonResponse({"items": items, "next_cursor": None})


@_handle
def conversations(request):
    actor = _actor(request)
    _method(request, "GET", "POST")
    if request.method == "POST":
        return _start(request, actor)
    if "listing_id" in request.GET:
        return _listing_context(actor, request.GET["listing_id"])
    # Pinned chats first (most recently pinned on top), then the latest activity.
    pinned_at = ChatPreference.objects.filter(conversation=OuterRef("pk"), user_id=actor)
    rows = list(
        Conversation.objects.filter(Q(buyer_id=actor) | Q(seller_id=actor))
        .annotate(pinned_at=Subquery(pinned_at.values("pinned_at")[:1]))
        .order_by(F("pinned_at").desc(nulls_last=True), "-updated_at", "-id")[:100]
    )
    cursors = {
        row.conversation_id: row
        for row in ReadCursor.objects.filter(conversation__in=rows, user_id=actor)
    }
    preferences = {
        row.conversation_id: row
        for row in ChatPreference.objects.filter(conversation__in=rows, user_id=actor)
    }
    items = []
    for row in rows:
        cursor = _mark_delivered(row, actor, cursors.get(row.pk))
        summary = _summary(row, actor, cursor, preferences.get(row.pk, ChatPreference()))
        # A seller sees a conversation once the buyer has written something.
        if summary["last_message"] is None and row.buyer_id != actor:
            continue
        items.append(summary)
    system = _system_summary(actor)
    return JsonResponse(
        {
            "system": system,
            "items": items,
            # A muted chat keeps its own unread count but leaves the account's total.
            "unread_total": system["unread_count"]
            + sum(item["unread_count"] for item in items if not item["muted"]),
        }
    )


def _start(request, actor):
    body = json_body(request, required={"listing_id"})
    try:
        listing_id = UUID(str(body["listing_id"]))
    except ValueError:
        raise ApiProblem(422, "INVALID_FIELDS", "Provide a listing.") from None
    existing = Conversation.objects.filter(listing_id=listing_id, buyer_id=actor).first()
    snapshot = clients.listing_snapshot(listing_id)
    seller = UUID(snapshot["seller_id"])
    if seller == actor:
        raise ApiProblem(409, "OWN_LISTING", "You cannot message yourself about your listing.")
    if existing is None and snapshot.get("availability") == "unavailable":
        raise ApiProblem(409, "LISTING_UNAVAILABLE", "This listing is no longer available.")
    names = clients.display_names(actor, seller)
    participants = {"listing_id": listing_id, "buyer_id": actor, "seller_id": seller}
    created = False
    try:
        with transaction.atomic():
            Conversation.objects.create(**participants)
            created = True
    except IntegrityError:
        pass
    with transaction.atomic():
        conversation = Conversation.objects.select_for_update().get(**participants)
        conversation.listing_title = str(snapshot.get("title") or "")[:180]
        image = str(snapshot.get("image_url") or "")
        conversation.listing_image_url = image[:500] if image.startswith("/") else ""
        price = snapshot.get("price_cents")
        conversation.listing_price_cents = price if type(price) is int and price >= 0 else None
        conversation.buyer_name = names.get(str(actor), conversation.buyer_name)[:40]
        conversation.seller_name = names.get(str(seller), conversation.seller_name)[:40]
        conversation.save()
    return JsonResponse(_summary(conversation, actor), status=201 if created else 200)


def _participant(conversation_id, actor, *, lock=False):
    rows = Conversation.objects.select_for_update() if lock else Conversation.objects
    conversation = rows.filter(pk=conversation_id).first()
    if conversation is None or _role(conversation, actor) is None:
        # Unrelated accounts learn nothing about the conversation.
        raise ApiProblem(404, "CONVERSATION_NOT_FOUND", "This conversation is unavailable.")
    return conversation


def _page(request):
    def number(name):
        raw = request.GET.get(name)
        if raw is None:
            return None
        if not raw.isdigit() or len(raw) > 18:
            raise ApiProblem(422, "INVALID_FIELDS", f"Check {name}.")
        return int(raw)

    limit = number("limit") or 50
    return number("before"), number("after"), max(1, min(limit, 100))


def _slice(queryset, request):
    before, after, limit = _page(request)
    if after is not None:
        rows = list(queryset.filter(sequence__gt=after).order_by("sequence")[:200])
        return rows, None
    if before is not None:
        queryset = queryset.filter(sequence__lt=before)
    rows = list(queryset.order_by("-sequence")[: limit + 1])
    has_more = len(rows) > limit
    return list(reversed(rows[:limit])), has_more


@_handle
def check_assistance(request, conversation_id):
    actor = _actor(request)
    _method(request, "POST")
    conversation = _participant(conversation_id, actor)
    if _blocked(actor, _counterpart(conversation, actor)):
        raise ApiProblem(403, "USER_BLOCKED", "Messages between these accounts are blocked.")
    return JsonResponse({})


@_handle
def messages(request, conversation_id):
    actor = _actor(request)
    _method(request, "GET", "POST")
    if request.method == "POST":
        return _send(request, actor, conversation_id)
    conversation = _participant(conversation_id, actor)
    role = _role(conversation, actor)
    cursor = _mark_delivered(conversation, actor)
    counterpart = _cursor(
        conversation,
        conversation.seller_id if role == Audience.BUYER else conversation.buyer_id,
    )
    rows, has_more = _slice(_with_files(conversation.messages.filter(_visible(role))), request)
    return JsonResponse(
        {
            "conversation": _summary(conversation, actor, cursor),
            "items": [_message(row, actor, counterpart) for row in rows],
            "has_more": has_more,
            "read_sequence": cursor.last_read_sequence,
            "counterpart_read_sequence": counterpart.last_read_sequence if counterpart else 0,
        }
    )


def _send(request, actor, conversation_id):
    body = json_body(
        request,
        required={"client_id"},
        optional={
            "text",
            "sticker",
            "attachment_ids",
            "listing_id",
            "buyer_id",
            "explicit_confirmation",
            "automatic_greeting",
        },
    )
    assisted = bool(
        {"listing_id", "buyer_id", "explicit_confirmation", "automatic_greeting"} & body.keys()
    )
    if assisted and (
        body.get("explicit_confirmation") is not True
        or not isinstance(body.get("automatic_greeting", False), bool)
        or set(body) - {"automatic_greeting"}
        != {"listing_id", "buyer_id", "client_id", "text", "explicit_confirmation"}
    ):
        raise ApiProblem(422, "INVALID_FIELDS", "Confirm the listing message.")
    client_id = body["client_id"]
    if not isinstance(client_id, str) or not CLIENT_ID.fullmatch(client_id):
        raise ApiProblem(422, "INVALID_FIELDS", "Provide a message key.")
    text = body.get("text", "")
    sticker = body.get("sticker")
    files = body.get("attachment_ids", [])
    if (
        not isinstance(text, str)
        or len(text) > TEXT_LIMIT
        or not isinstance(files, list)
        or len(files) > ATTACHMENTS_PER_MESSAGE
        or (sticker is not None and (sticker not in STICKERS or text.strip() or files))
    ):
        raise ApiProblem(422, "INVALID_FIELDS", "Check the message.")
    text = text.strip()
    if not text and not files and sticker is None:
        raise ApiProblem(422, "EMPTY_MESSAGE", "Write a message or attach a file.")
    try:
        wanted = [UUID(str(value)) for value in files]
    except ValueError:
        raise ApiProblem(422, "INVALID_FIELDS", "Check the attachments.") from None
    if len(set(wanted)) != len(wanted):
        raise ApiProblem(422, "INVALID_FIELDS", "Check the attachments.")
    dedup_key = f"user:{actor}:{client_id}"
    conversation = _participant(conversation_id, actor)
    role = _role(conversation, actor)
    if _blocked(actor, _counterpart(conversation, actor)):
        # Refused before moderation; checked again under the lock below.
        raise ApiProblem(403, "USER_BLOCKED", "Messages between these accounts are blocked.")
    verdict = {"outcome": "allowed"}
    stored = Message.objects.filter(dedup_key=dedup_key).exists()
    if assisted:
        if str(actor) != body["buyer_id"]:
            raise ApiProblem(403, "AUTHENTICATION_REQUIRED", "Check the signed-in account.")
        if role != Audience.BUYER or str(conversation.listing_id) != body["listing_id"]:
            raise ApiProblem(403, "CONVERSATION_NOT_FOUND", "Check the listing conversation.")
        if not stored:
            snapshot = clients.listing_snapshot(conversation.listing_id)
            if snapshot.get("availability") != "available" or snapshot.get("seller_id") != str(
                conversation.seller_id
            ):
                raise ApiProblem(409, "LISTING_UNAVAILABLE", "This listing is unavailable.")
    recent = Message.objects.filter(
        sender_id=actor, created_at__gte=timezone.now() - timedelta(minutes=1)
    ).count()
    if not stored and recent >= SEND_RATE:
        raise ApiProblem(
            429, "RATE_LIMITED", "You are sending messages too quickly.", retryable=True
        )
    if text and not stored:
        # Checked before the conversation is locked: the model may take seconds. A
        # failure raises MODERATION_UNAVAILABLE and nothing is stored or delivered.
        verdict = clients.moderate_message(text)
    rejected = verdict["outcome"] == "rejected"
    with transaction.atomic():
        conversation = _participant(conversation_id, actor, lock=True)
        existing = Message.objects.filter(dedup_key=dedup_key).first()
        if existing is not None:
            if existing.conversation_id != conversation.pk or (assisted and existing.text != text):
                raise ApiProblem(409, "IDEMPOTENCY_CONFLICT", "This key belongs elsewhere.")
            row = _with_files(Message.objects.filter(pk=existing.pk)).get()
            return JsonResponse(_message(row, actor, None), status=200)
        # A second tab may have sent a greeting since this draft was reviewed.
        # Never silently change text the buyer confirmed.
        now = timezone.now()
        if (
            body.get("automatic_greeting")
            and GREETING.match(text)
            and _recent_greeting(conversation, now)
        ):
            raise ApiProblem(409, "GREETING_ALREADY_SENT", "Review the updated message.")
        pending = {
            row.pk: row
            for row in Attachment.objects.select_for_update()
            .defer("data", "preview")
            .filter(
                pk__in=wanted, conversation=conversation, uploader_id=actor, message__isnull=True
            )
        }
        if len(pending) != len(wanted):
            raise ApiProblem(422, "ATTACHMENT_UNAVAILABLE", "Upload the attachment again.")
        if _blocked(actor, _counterpart(conversation, actor)):
            raise ApiProblem(403, "USER_BLOCKED", "Messages between these accounts are blocked.")
        conversation.last_sequence += 1
        if not rejected:
            conversation.updated_at = now
        conversation.save(update_fields=["last_sequence", "updated_at"])
        message = Message.objects.create(
            conversation=conversation,
            sequence=conversation.last_sequence,
            sender_id=actor,
            kind=MessageKind.STICKER if sticker else MessageKind.TEXT,
            # A rejected message stays in its sender's history only.
            audience=role if rejected else Audience.BOTH,
            text="" if sticker else text,
            card={"sticker": sticker} if sticker else {},
            moderation={"outcome": "rejected", "violations": verdict["violations"]}
            if rejected
            else {},
            dedup_key=dedup_key,
            created_at=now,
            updated_at=now,
        )
        for position, key in enumerate(wanted):
            Attachment.objects.filter(pk=key).update(message=message, position=position)
    row = _with_files(Message.objects.filter(pk=message.pk)).get()
    return JsonResponse(_message(row, actor, None), status=201)


@_handle
def preferences(request, conversation_id):
    """The account's own pin, mute and block settings for one conversation."""
    actor = _actor(request)
    _method(request, "PUT")
    body = json_body(request, required=set(), optional={"pinned", "muted", "blocked"})
    if not body or any(type(value) is not bool for value in body.values()):
        raise ApiProblem(422, "INVALID_FIELDS", "Send pinned, muted or blocked as true or false.")
    conversation = _participant(conversation_id, actor)
    with transaction.atomic():
        preference, _ = ChatPreference.objects.select_for_update().get_or_create(
            conversation=conversation, user_id=actor
        )
        if "pinned" in body and body["pinned"] != (preference.pinned_at is not None):
            preference.pinned_at = timezone.now() if body["pinned"] else None
        if "muted" in body:
            preference.muted = body["muted"]
        preference.save()
        if "blocked" in body:
            pair = {"blocker_id": actor, "blocked_id": _counterpart(conversation, actor)}
            if body["blocked"]:
                Block.objects.get_or_create(**pair)
            else:
                Block.objects.filter(**pair).delete()
    return JsonResponse(_summary(conversation, actor, preference=preference))


@_handle
def read(request, conversation_id):
    actor = _actor(request)
    _method(request, "PUT")
    body = json_body(request, required={"last_read_sequence"})
    sequence = body["last_read_sequence"]
    if type(sequence) is not int or sequence < 0:
        raise ApiProblem(422, "INVALID_FIELDS", "Provide a message sequence.")
    with transaction.atomic():
        conversation = _participant(conversation_id, actor)
        cursor, _ = ReadCursor.objects.select_for_update().get_or_create(
            conversation=conversation, user_id=actor
        )
        target = min(sequence, conversation.last_sequence)
        changed = []
        if target > cursor.last_read_sequence:
            cursor.last_read_sequence = target
            changed.append("last_read_sequence")
        if target > cursor.last_delivered_sequence:
            cursor.last_delivered_sequence = target
            changed.append("last_delivered_sequence")
        if changed:
            cursor.save(update_fields=changed)
    return JsonResponse({"last_read_sequence": cursor.last_read_sequence})


@_handle
def upload(request, conversation_id):
    actor = _actor(request)
    _method(request, "POST")
    conversation = _participant(conversation_id, actor)
    if request.content_type != "multipart/form-data":
        raise ApiProblem(415, "UNSUPPORTED_MEDIA_TYPE", "Send the file as form data.")
    try:
        length = int(request.headers.get("Content-Length", "0"))
    except ValueError:
        length = 0
    if length > uploads.MAX_BYTES + 64 * 1024:
        raise ApiProblem(413, "FILE_TOO_LARGE", "Files can be up to 10 MB.")
    received = request.FILES.getlist("file")
    if len(received) != 1:
        raise ApiProblem(422, "INVALID_FIELDS", "Attach one file.")
    file = received[0]
    if file.size is None or file.size > uploads.MAX_BYTES:
        raise ApiProblem(413, "FILE_TOO_LARGE", "Files can be up to 10 MB.")
    try:
        checked = uploads.check(file.read(), file.name or "")
    except uploads.Rejected as error:
        raise ApiProblem(422, error.code, "This file cannot be sent.") from None
    stale = timezone.now() - timedelta(days=1)
    Attachment.objects.filter(
        uploader_id=actor, message__isnull=True, created_at__lt=stale
    ).delete()
    if (
        Attachment.objects.filter(
            conversation=conversation, uploader_id=actor, message__isnull=True
        ).count()
        >= PENDING_UPLOADS
    ):
        raise ApiProblem(429, "TOO_MANY_UPLOADS", "Send or remove the waiting files first.")
    row = Attachment.objects.create(
        conversation=conversation,
        uploader_id=actor,
        kind=checked.kind,
        name=checked.name,
        content_type=checked.content_type,
        size=len(checked.data),
        data=checked.data,
        preview=checked.preview,
        width=checked.width,
        height=checked.height,
    )
    return JsonResponse(_attachment(row, conversation.pk), status=201)


@_handle
def attachment(request, conversation_id, attachment_id):
    actor = _actor(request)
    _method(request, "GET", "DELETE")
    conversation = _participant(conversation_id, actor)
    row = (
        Attachment.objects.filter(pk=attachment_id, conversation=conversation)
        .filter(
            Q(message__isnull=False, message__audience=Audience.BOTH)
            | Q(message__isnull=True, uploader_id=actor)
        )
        .first()
    )
    if row is None:
        raise ApiProblem(404, "ATTACHMENT_NOT_FOUND", "This file is unavailable.")
    if request.method == "DELETE":
        if row.message_id is not None or row.uploader_id != actor:
            raise ApiProblem(409, "ATTACHMENT_SENT", "A sent file stays in the conversation.")
        row.delete()
        return JsonResponse({}, status=200)
    preview = request.GET.get("variant") == "preview" and row.preview is not None
    data = bytes(row.preview if preview else row.data)
    response = HttpResponse(data, content_type="image/jpeg" if preview else row.content_type)
    disposition = "inline" if row.kind == "image" else "attachment"
    fallback = re.sub(r"[^A-Za-z0-9._-]", "_", row.name)
    response["Content-Disposition"] = (
        f"{disposition}; filename=\"{fallback}\"; filename*=UTF-8''{quote(row.name)}"
    )
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "default-src 'none'; sandbox"
    # The bytes of an attachment never change; only participants can fetch them.
    response["Cache-Control"] = "private, max-age=86400, immutable"
    return response


@_handle
def system_messages(request):
    actor = _actor(request)
    _method(request, "GET")
    inbox = SystemInbox.objects.filter(pk=actor).first()
    if inbox is None:
        rows, has_more = [], False
    else:
        rows, has_more = _slice(inbox.messages.all(), request)
    return JsonResponse(
        {
            "conversation": _system_summary(actor),
            "items": [_system_message(row) for row in rows],
            "has_more": has_more,
            "read_sequence": inbox.last_read_sequence if inbox else 0,
            "counterpart_read_sequence": 0,
        }
    )


@_handle
def system_read(request):
    actor = _actor(request)
    _method(request, "PUT")
    body = json_body(request, required={"last_read_sequence"})
    sequence = body["last_read_sequence"]
    if type(sequence) is not int or sequence < 0:
        raise ApiProblem(422, "INVALID_FIELDS", "Provide a message sequence.")
    with transaction.atomic():
        inbox = SystemInbox.objects.select_for_update().filter(pk=actor).first()
        if inbox is None:
            return JsonResponse({"last_read_sequence": 0})
        target = min(sequence, inbox.last_sequence)
        if target > inbox.last_read_sequence:
            inbox.last_read_sequence = target
            inbox.save(update_fields=["last_read_sequence"])
    return JsonResponse({"last_read_sequence": inbox.last_read_sequence})


def _text(body, name, limit, *, required=True):
    value = body.get(name, "")
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise ApiProblem(422, "INVALID_FIELDS", f"Check {name}.")
    return value


@_handle
def system_inbox(request):
    """Deliver one message to an account's KAPO chat from Notifications; replay-safe."""
    context = caller(
        request,
        key=settings.MESSAGING_NOTIFICATIONS_KEY,
        issuer="notifications",
        audience="messaging",
    )
    if context.actor is not None:
        raise ApiProblem(403, "NOT_AUTHORIZED", "Use the Notifications service identity.")
    _method(request, "POST")
    body = json_body(request, required={"dedup_key", "user_id", "kind"}, optional={"text", "card"})
    try:
        user = UUID(str(body["user_id"]))
    except ValueError:
        raise ApiProblem(422, "INVALID_FIELDS", "Provide a valid account.") from None
    card = body.get("card", {})
    if body["kind"] not in SystemMessageKind.values or not isinstance(card, dict):
        raise ApiProblem(422, "INVALID_FIELDS", "Check the system message.")
    dedup_key = _text(body, "dedup_key", 200)
    text = _text(body, "text", TEXT_LIMIT, required=False)
    existing = SystemMessage.objects.filter(dedup_key=dedup_key).first()
    if existing is not None:
        if existing.inbox_id != user:
            raise ApiProblem(409, "DEDUP_KEY_CONFLICT", "This key belongs elsewhere.")
        return JsonResponse({"id": str(existing.id), "sequence": existing.sequence})
    try:
        with transaction.atomic():
            SystemInbox.objects.get_or_create(pk=user)
    except IntegrityError:
        pass
    now = timezone.now()
    with transaction.atomic():
        inbox = SystemInbox.objects.select_for_update().get(pk=user)
        existing = SystemMessage.objects.filter(dedup_key=dedup_key).first()
        if existing is not None:
            return JsonResponse({"id": str(existing.id), "sequence": existing.sequence})
        inbox.last_sequence += 1
        inbox.updated_at = now
        inbox.save(update_fields=["last_sequence", "updated_at"])
        created = SystemMessage.objects.create(
            inbox=inbox,
            sequence=inbox.last_sequence,
            kind=body["kind"],
            text=text,
            card=card,
            dedup_key=dedup_key,
            created_at=now,
        )
    return JsonResponse({"id": str(created.id), "sequence": created.sequence}, status=201)


@_handle
def system_message(request):
    """Create or revise one system card from Commerce; replay-safe by dedup key."""
    context = caller(
        request, key=settings.MESSAGING_COMMERCE_KEY, issuer="commerce", audience="messaging"
    )
    if context.actor is not None:
        raise ApiProblem(403, "NOT_AUTHORIZED", "Use the Commerce service identity.")
    _method(request, "POST")
    body = json_body(
        request,
        required={
            "dedup_key",
            "listing_id",
            "buyer_id",
            "seller_id",
            "kind",
            "audience",
            "card",
            "card_revision",
        },
        optional={"text", "listing_title", "buyer_name", "seller_name"},
    )
    try:
        listing_id, buyer_id, seller_id = (
            UUID(str(body[name])) for name in ("listing_id", "buyer_id", "seller_id")
        )
    except ValueError:
        raise ApiProblem(422, "INVALID_FIELDS", "Provide valid identifiers.") from None
    kind, audience = body["kind"], body["audience"]
    revision = body["card_revision"]
    if (
        kind not in SYSTEM_KINDS
        or audience not in Audience.values
        or not isinstance(body["card"], dict)
        or type(revision) is not int
        or revision < 0
        or buyer_id == seller_id
    ):
        raise ApiProblem(422, "INVALID_FIELDS", "Check the system message.")
    dedup_key = _text(body, "dedup_key", 200)
    text = _text(body, "text", 2000, required=False)
    now = timezone.now()
    participants = {"listing_id": listing_id, "buyer_id": buyer_id, "seller_id": seller_id}
    try:
        with transaction.atomic():
            Conversation.objects.get_or_create(**participants)
    except IntegrityError:
        pass  # Created concurrently by a redelivered notice.
    with transaction.atomic():
        conversation = Conversation.objects.select_for_update().get(**participants)
        for field, limit in (("listing_title", 180), ("buyer_name", 40), ("seller_name", 40)):
            value = _text(body, field, limit, required=False)
            if value:
                setattr(conversation, field, value)
        existing = Message.objects.select_for_update().filter(dedup_key=dedup_key).first()
        if existing is not None:
            if existing.conversation_id != conversation.pk:
                raise ApiProblem(409, "DEDUP_KEY_CONFLICT", "This key belongs elsewhere.")
            if revision > existing.card_revision:
                existing.card = body["card"]
                existing.card_revision = revision
                existing.text = text
                existing.updated_at = now
                existing.save(update_fields=["card", "card_revision", "text", "updated_at"])
                conversation.updated_at = now
            conversation.save()
            return JsonResponse({"id": str(existing.id), "sequence": existing.sequence})
        conversation.last_sequence += 1
        conversation.updated_at = now
        conversation.save()
        created = Message.objects.create(
            conversation=conversation,
            sequence=conversation.last_sequence,
            kind=kind,
            audience=audience,
            text=text,
            card=body["card"],
            card_revision=revision,
            dedup_key=dedup_key,
            created_at=now,
            updated_at=now,
        )
    return JsonResponse({"id": str(created.id), "sequence": created.sequence}, status=201)


@_handle
def pickup_candidates(request):
    """Commerce asks which chats show a buyer and a seller arranging a handover.

    A chat counts once both of them wrote a delivered message in it.
    """
    context = caller(
        request, key=settings.MESSAGING_COMMERCE_KEY, issuer="commerce", audience="messaging"
    )
    if context.actor is not None:
        raise ApiProblem(403, "NOT_AUTHORIZED", "Use the Commerce service identity.")
    _method(request, "POST")
    body = json_body(request, required={"buyer_id", "seller_id"})
    try:
        buyer, seller = UUID(str(body["buyer_id"])), UUID(str(body["seller_id"]))
    except ValueError:
        raise ApiProblem(422, "INVALID_FIELDS", "Provide valid identifiers.") from None
    delivered = Message.objects.filter(conversation=OuterRef("pk"), audience=Audience.BOTH)
    rows = (
        Conversation.objects.filter(buyer_id=buyer, seller_id=seller)
        .filter(Exists(delivered.filter(sender_id=buyer)))
        .filter(Exists(delivered.filter(sender_id=seller)))
        .order_by("-updated_at")[:50]
    )
    return JsonResponse(
        {
            "items": [
                {
                    "conversation_id": str(row.pk),
                    "listing_id": str(row.listing_id),
                    "listing_title": row.listing_title,
                    "buyer_name": row.buyer_name,
                }
                for row in rows
            ]
        }
    )
