"""Durable search monitors and versioned candidate facts."""

from uuid import uuid4

from django.db import models
from django.utils import timezone


class MonitorState(models.TextChoices):
    ACTIVE = "active", "Active"
    PAUSED = "paused", "Paused"
    DELETED = "deleted", "Deleted"


class SavedSearch(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    user_id = models.UUIDField(db_index=True)
    criteria_snapshot = models.JSONField()
    # Null retains the original inbox plus account-level email preference.
    channels = models.JSONField(null=True)
    reference = models.JSONField(null=True)
    version = models.PositiveBigIntegerField(default=1)
    state = models.CharField(
        max_length=7, choices=MonitorState.choices, default=MonitorState.ACTIVE
    )
    created_at = models.DateTimeField(default=timezone.now)
    active_since = models.DateTimeField(default=timezone.now)
    last_reconciled_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(state__in=MonitorState.values),
                name="monitor_known_state",
            ),
            models.CheckConstraint(condition=models.Q(version__gt=0), name="monitor_has_version"),
        ]
        indexes = [models.Index(fields=["state", "active_since"])]


class MatchCandidate(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    saved_search = models.ForeignKey(SavedSearch, on_delete=models.PROTECT)
    saved_search_version = models.PositiveBigIntegerField()
    listing_id = models.UUIDField(db_index=True)
    listing_version = models.PositiveBigIntegerField()
    score = models.FloatField(default=1)
    evidence = models.JSONField()
    state = models.CharField(max_length=12, default="eligible")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["saved_search", "saved_search_version", "listing_id", "listing_version"],
                name="monitor_one_candidate_per_version",
            ),
            models.CheckConstraint(
                condition=models.Q(state__in=("eligible", "superseded")),
                name="monitor_candidate_known_state",
            ),
            models.CheckConstraint(
                condition=models.Q(score__gte=0, score__lte=1),
                name="monitor_candidate_unit_score",
            ),
        ]
