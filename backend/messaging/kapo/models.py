"""Messaging-owned conversations, ordered messages and read cursors."""

from uuid import uuid4

from django.db import models
from django.utils import timezone


class Conversation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    listing_id = models.UUIDField()
    buyer_id = models.UUIDField(db_index=True)
    seller_id = models.UUIDField(db_index=True)
    listing_title = models.CharField(max_length=180, blank=True)
    buyer_name = models.CharField(max_length=40, blank=True)
    seller_name = models.CharField(max_length=40, blank=True)
    last_sequence = models.PositiveBigIntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["listing_id", "buyer_id", "seller_id"], name="conversation_participants"
            ),
            models.CheckConstraint(
                condition=~models.Q(buyer_id=models.F("seller_id")),
                name="conversation_no_self_buy",
            ),
        ]


class Audience(models.TextChoices):
    BOTH = "both", "Both participants"
    BUYER = "buyer", "Buyer only"
    SELLER = "seller", "Seller only"


class MessageKind(models.TextChoices):
    TEXT = "text", "Text"
    ORDER_REQUEST = "order_request", "Purchase request card"
    ORDER_SENT = "order_sent", "Purchase request sent"
    ORDER_OUTCOME = "order_outcome", "Purchase request outcome"


class Message(models.Model):
    """One persisted message. System cards carry no sender and a structured card body."""

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    conversation = models.ForeignKey(
        Conversation, on_delete=models.PROTECT, related_name="messages"
    )
    sequence = models.PositiveBigIntegerField()
    sender_id = models.UUIDField(null=True, blank=True)
    kind = models.CharField(max_length=16, choices=MessageKind.choices)
    audience = models.CharField(max_length=6, choices=Audience.choices, default=Audience.BOTH)
    text = models.TextField(blank=True)
    card = models.JSONField(default=dict, blank=True)
    card_revision = models.PositiveIntegerField(default=0)
    dedup_key = models.CharField(max_length=200, unique=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["conversation", "sequence"], name="message_conversation_sequence"
            ),
            models.CheckConstraint(
                condition=models.Q(kind__in=MessageKind.values)
                & models.Q(audience__in=Audience.values),
                name="message_known_kind_audience",
            ),
        ]


class ReadCursor(models.Model):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE)
    user_id = models.UUIDField()
    last_read_sequence = models.PositiveBigIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["conversation", "user_id"], name="read_cursor_owner")
        ]
