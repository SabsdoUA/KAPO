"""Participant-only conversation history and system cards posted by Commerce.

Commerce owns orders and decisions. Messaging stores the cards and outcome messages
that show those orders in a conversation, keyed by a stable deduplication key so a
redelivered notice updates or repeats nothing.
"""

from uuid import UUID

from django.conf import settings
from django.db import IntegrityError, OperationalError, transaction
from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from kapo_support.http import ApiProblem
from kapo_support.private_api import caller, json_body

from .models import Audience, Conversation, Message, MessageKind, ReadCursor

SYSTEM_KINDS = {MessageKind.ORDER_REQUEST, MessageKind.ORDER_SENT, MessageKind.ORDER_OUTCOME}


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


def _role(conversation, actor):
    if conversation.buyer_id == actor:
        return Audience.BUYER
    if conversation.seller_id == actor:
        return Audience.SELLER
    return None


def _visible(actor_role):
    return Q(audience=Audience.BOTH) | Q(audience=actor_role)


def _message(row):
    return {
        "id": str(row.id),
        "sequence": row.sequence,
        "kind": row.kind,
        "system": row.sender_id is None,
        "text": row.text,
        "card": row.card,
        "card_revision": row.card_revision,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


def _summary(conversation, actor):
    role = _role(conversation, actor)
    visible = conversation.messages.filter(_visible(role))
    cursor = ReadCursor.objects.filter(conversation=conversation, user_id=actor).first()
    read = cursor.last_read_sequence if cursor else 0
    last = visible.order_by("-sequence").first()
    return {
        "id": str(conversation.id),
        "listing_id": str(conversation.listing_id),
        "listing_title": conversation.listing_title,
        "role": role,
        "counterpart_name": conversation.seller_name
        if role == Audience.BUYER
        else conversation.buyer_name,
        "unread_count": visible.filter(sequence__gt=read).count(),
        "last_message": _message(last) if last else None,
        "updated_at": conversation.updated_at,
    }


@_handle
def conversations(request):
    actor = _actor(request)
    if request.method != "GET":
        raise ApiProblem(405, "METHOD_NOT_ALLOWED", "Use a GET request.")
    rows = Conversation.objects.filter(Q(buyer_id=actor) | Q(seller_id=actor)).order_by(
        "-updated_at", "-id"
    )[:100]
    items = [_summary(row, actor) for row in rows]
    return JsonResponse(
        {"items": items, "unread_total": sum(item["unread_count"] for item in items)}
    )


def _participant(conversation_id, actor):
    conversation = Conversation.objects.filter(pk=conversation_id).first()
    if conversation is None or _role(conversation, actor) is None:
        # Unrelated accounts learn nothing about the conversation.
        raise ApiProblem(404, "CONVERSATION_NOT_FOUND", "This conversation is unavailable.")
    return conversation


@_handle
def messages(request, conversation_id):
    actor = _actor(request)
    if request.method != "GET":
        raise ApiProblem(405, "METHOD_NOT_ALLOWED", "Use a GET request.")
    conversation = _participant(conversation_id, actor)
    role = _role(conversation, actor)
    rows = conversation.messages.filter(_visible(role)).order_by("sequence")[:500]
    return JsonResponse(
        {"conversation": _summary(conversation, actor), "items": [_message(r) for r in rows]}
    )


@_handle
def read(request, conversation_id):
    actor = _actor(request)
    if request.method != "PUT":
        raise ApiProblem(405, "METHOD_NOT_ALLOWED", "Use a PUT request.")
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
        if target > cursor.last_read_sequence:
            cursor.last_read_sequence = target
            cursor.save(update_fields=["last_read_sequence"])
    return JsonResponse({"last_read_sequence": cursor.last_read_sequence})


def _text(body, name, limit, *, required=True):
    value = body.get(name, "")
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise ApiProblem(422, "INVALID_FIELDS", f"Check {name}.")
    return value


@_handle
def system_message(request):
    """Create or revise one system card from Commerce; replay-safe by dedup key."""
    context = caller(
        request, key=settings.MESSAGING_COMMERCE_KEY, issuer="commerce", audience="messaging"
    )
    if context.actor is not None:
        raise ApiProblem(403, "NOT_AUTHORIZED", "Use the Commerce service identity.")
    if request.method != "POST":
        raise ApiProblem(405, "METHOD_NOT_ALLOWED", "Use a POST request.")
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
