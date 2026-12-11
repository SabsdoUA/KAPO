"""Messaging-owned conversations, ordered messages, attachments, read cursors and the
official KAPO system chat of each account."""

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
    listing_image_url = models.CharField(max_length=500, blank=True)
    listing_price_cents = models.PositiveBigIntegerField(null=True, blank=True)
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
    STICKER = "sticker", "Sticker"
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
    # Moderation's verdict on a participant's text: {} when delivered, or
    # {"outcome": "rejected", "violations": [...]} for a message only its sender sees.
    moderation = models.JSONField(default=dict, blank=True)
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


class AttachmentKind(models.TextChoices):
    IMAGE = "image", "Photo"
    FILE = "file", "File"


class Attachment(models.Model):
    """A validated upload; images are re-encoded, files are type-checked by content."""

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name="attachments"
    )
    uploader_id = models.UUIDField(db_index=True)
    message = models.ForeignKey(
        Message, on_delete=models.CASCADE, null=True, blank=True, related_name="attachments"
    )
    kind = models.CharField(max_length=5, choices=AttachmentKind.choices)
    name = models.CharField(max_length=120)
    content_type = models.CharField(max_length=100)
    size = models.PositiveIntegerField()
    data = models.BinaryField()
    preview = models.BinaryField(null=True, blank=True)
    width = models.PositiveIntegerField(null=True, blank=True)
    height = models.PositiveIntegerField(null=True, blank=True)
    position = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(kind__in=AttachmentKind.values), name="attachment_known_kind"
            )
        ]


class ReadCursor(models.Model):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE)
    user_id = models.UUIDField()
    last_read_sequence = models.PositiveBigIntegerField(default=0)
    last_delivered_sequence = models.PositiveBigIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["conversation", "user_id"], name="read_cursor_owner")
        ]


class SystemInbox(models.Model):
    """The pinned official KAPO chat of one account; only KAPO writes to it."""

    user_id = models.UUIDField(primary_key=True)
    last_sequence = models.PositiveBigIntegerField(default=0)
    last_read_sequence = models.PositiveBigIntegerField(default=0)
    updated_at = models.DateTimeField(default=timezone.now)


class SystemMessageKind(models.TextChoices):
    NOTICE = "notice", "Notice"
    SAVED_MATCH = "saved_match", "Saved search match"


class SystemMessage(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    inbox = models.ForeignKey(SystemInbox, on_delete=models.CASCADE, related_name="messages")
    sequence = models.PositiveBigIntegerField()
    kind = models.CharField(max_length=16, choices=SystemMessageKind.choices)
    text = models.TextField(blank=True)
    card = models.JSONField(default=dict, blank=True)
    dedup_key = models.CharField(max_length=200, unique=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["inbox", "sequence"], name="system_message_sequence"),
            models.CheckConstraint(
                condition=models.Q(kind__in=SystemMessageKind.values),
                name="system_message_known_kind",
            ),
        ]


class ChatPreference(models.Model):
    """One account's own pin and notification settings for one conversation."""

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE)
    user_id = models.UUIDField()
    pinned_at = models.DateTimeField(null=True, blank=True)
    muted = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["conversation", "user_id"], name="chat_preference_owner"
            )
        ]


class Block(models.Model):
    """While it exists, neither account can send direct messages to the other."""

    blocker_id = models.UUIDField(db_index=True)
    blocked_id = models.UUIDField(db_index=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["blocker_id", "blocked_id"], name="block_pair"),
            models.CheckConstraint(
                condition=~models.Q(blocker_id=models.F("blocked_id")), name="block_not_self"
            ),
        ]
