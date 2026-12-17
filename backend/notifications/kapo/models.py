from datetime import time
from uuid import uuid4

from django.db import models
from django.utils import timezone


class Kind(models.TextChoices):
    VERIFICATION = "verification", "Verification"
    RECOVERY = "recovery", "Recovery"
    ORDER = "order", "Order"
    SAVED_MATCH = "saved_match", "Saved search match"


class Locale(models.TextChoices):
    SK = "sk", "Slovak"
    EN = "en", "English"


class State(models.TextChoices):
    QUEUED = "queued", "Queued"
    SENDING = "sending", "Sending"
    ACCEPTED = "accepted", "Accepted"
    DELIVERED = "delivered", "Delivered"
    FAILED = "failed", "Failed"
    UNKNOWN = "unknown", "Unknown"
    SUPPRESSED = "suppressed", "Suppressed"


class MatchFrequency(models.TextChoices):
    INSTANT = "instant", "Instant"
    INTERVAL = "interval", "Custom interval"
    DAILY = "daily", "Once a day"


class Notification(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    user_id = models.UUIDField(db_index=True)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    subject_ref = models.UUIDField()
    dedup_key = models.CharField(max_length=200, unique=True)
    created_at = models.DateTimeField(default=timezone.now)
    read_at = models.DateTimeField(null=True, blank=True)

    @property
    def content_ref(self):
        return self.kind


class NotificationPreferences(models.Model):
    user_id = models.UUIDField(primary_key=True)
    saved_search_email_enabled = models.BooleanField(default=False)
    match_frequency = models.CharField(
        max_length=8, choices=MatchFrequency.choices, default=MatchFrequency.INSTANT
    )
    match_interval_minutes = models.PositiveSmallIntegerField(default=60)
    match_time = models.TimeField(default=time(8))
    in_app_enabled = models.BooleanField(default=True)
    locale = models.CharField(max_length=2, choices=Locale.choices, default=Locale.SK)
    version = models.PositiveBigIntegerField(default=0)


class SavedMatchOrigin(models.Model):
    notification = models.OneToOneField(Notification, on_delete=models.PROTECT)
    listing_version = models.PositiveBigIntegerField()
    # Saved searches that matched, so the KAPO chat can say which search found it.
    source_searches = models.JSONField(default=list)


class ChatDelivery(models.Model):
    """A notice waiting to appear in the account's pinned KAPO chat in Messaging.

    Eligibility is checked again right before delivery, so a paused or deleted search,
    changed criteria or a listing that is no longer available suppresses the message.
    """

    notification = models.OneToOneField(Notification, on_delete=models.PROTECT)
    state = models.CharField(max_length=12, choices=State.choices, default=State.QUEUED)
    attempts = models.PositiveIntegerField(default=0)
    available_at = models.DateTimeField(default=timezone.now)
    last_error = models.CharField(max_length=80, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(state__in=State.values), name="chat_delivery_known_state"
            ),
        ]
        indexes = [models.Index(fields=["state", "available_at"], name="chat_ready_jobs")]


class EmailDelivery(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    notification = models.ForeignKey(Notification, on_delete=models.PROTECT)
    channel = models.CharField(max_length=8, default="email", editable=False)
    stable_message_id = models.CharField(max_length=100, unique=True)
    recipient = models.EmailField()
    locale = models.CharField(max_length=2, choices=Locale.choices)
    state = models.CharField(max_length=12, choices=State.choices, default=State.QUEUED)
    attempts = models.PositiveIntegerField(default=0)
    available_at = models.DateTimeField(default=timezone.now)
    provider_ref = models.CharField(max_length=255, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["notification", "channel"], name="notification_one_delivery_per_channel"
            ),
            models.CheckConstraint(condition=models.Q(channel="email"), name="delivery_email_only"),
            models.CheckConstraint(
                condition=models.Q(state__in=State.values), name="delivery_known_state"
            ),
        ]
        indexes = [models.Index(fields=["state", "available_at"], name="notification_ready_jobs")]


class DeliveryAttempt(models.Model):
    delivery = models.ForeignKey(EmailDelivery, on_delete=models.PROTECT)
    number = models.PositiveIntegerField()
    started_at = models.DateTimeField(default=timezone.now)
    finished_at = models.DateTimeField(null=True)
    outcome = models.CharField(max_length=12, choices=State.choices, default=State.SENDING)
    error_code = models.CharField(max_length=80, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["delivery", "number"], name="delivery_attempt_number")
        ]
