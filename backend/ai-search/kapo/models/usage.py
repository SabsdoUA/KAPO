"""Durable guest counters and consent-versioned recommendation inputs."""

from uuid import uuid4

from django.db import models


class SignalSource(models.TextChoices):
    VIEW = "view", "Listing view"
    FAVORITE = "favorite", "Favorite"
    SEARCH = "search", "Search"
    CONVERSATION = "conversation", "AI conversation"


class RecommendationSignal(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    user_id = models.UUIDField()
    source_kind = models.CharField(max_length=12, choices=SignalSource.choices)
    source_ref = models.UUIDField()
    consent_version = models.PositiveBigIntegerField(null=True, blank=True)
    derived_at = models.DateTimeField()
    expires_at = models.DateTimeField(db_index=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(source_kind__in=SignalSource.values),
                name="search_signal_known_source",
            ),
            models.CheckConstraint(
                condition=~models.Q(source_kind=SignalSource.CONVERSATION)
                | models.Q(consent_version__isnull=False, consent_version__gt=0),
                name="search_signal_conversation_consent",
            ),
            models.CheckConstraint(
                condition=models.Q(expires_at__gt=models.F("derived_at")),
                name="search_signal_forward_expiry",
            ),
        ]
        indexes = [models.Index(fields=["user_id", "expires_at"])]


class GuestUsage(models.Model):
    guest_hash = models.CharField(max_length=64)
    window_start = models.DateTimeField()
    successful_turns = models.PositiveIntegerField(default=0)
    pending_slots = models.PositiveIntegerField(default=0)
    expires_at = models.DateTimeField(db_index=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["guest_hash", "window_start"], name="search_guest_one_window"
            ),
            models.CheckConstraint(
                condition=~models.Q(guest_hash=""), name="search_guest_nonempty_hash"
            ),
            models.CheckConstraint(
                condition=models.Q(expires_at__gt=models.F("window_start")),
                name="search_guest_forward_expiry",
            ),
        ]


class AccountUsage(models.Model):
    user_id = models.UUIDField()
    window_start = models.DateTimeField()
    successful_turns = models.PositiveIntegerField(default=0)
    pending_slots = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user_id", "window_start"], name="search_account_one_window"
            )
        ]


class NetworkAttempts(models.Model):
    network_hash = models.CharField(max_length=64)
    window_start = models.DateTimeField()
    attempts = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["network_hash", "window_start"], name="search_network_one_window"
            )
        ]


class ModelBudget(models.Model):
    window_start = models.DateTimeField(primary_key=True)
    charged_micros = models.PositiveBigIntegerField(default=0)
    reserved_micros = models.PositiveBigIntegerField(default=0)


class SearchReservation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    guest = models.ForeignKey(GuestUsage, on_delete=models.CASCADE, null=True)
    account = models.ForeignKey(AccountUsage, on_delete=models.CASCADE, null=True)
    budget = models.ForeignKey(ModelBudget, on_delete=models.CASCADE)
    cost_ceiling_micros = models.PositiveBigIntegerField()
    deadline_at = models.DateTimeField(null=True, db_index=True)
    settled_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(guest__isnull=True, account__isnull=False)
                | models.Q(guest__isnull=False, account__isnull=True),
                name="search_reservation_one_owner",
            )
        ]
