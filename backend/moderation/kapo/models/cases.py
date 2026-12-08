"""Moderation owns exact-revision cases and append-only decisions."""

from uuid import uuid4

from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone


class Status(models.TextChoices):
    PENDING = "pending", "Pending"
    REVIEW_REQUIRED = "review_required", "Review required"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    # A confirmed prohibited item: never published, editing the text cannot fix it.
    PROHIBITED = "prohibited", "Prohibited item"
    # A technical failure of the check itself, never a policy decision.
    UNAVAILABLE = "unavailable", "Unavailable"


class Outcome(models.TextChoices):
    REVIEW_REQUIRED = "review_required", "Review required"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    # A confirmed prohibited item: never published, editing the text cannot fix it.
    PROHIBITED = "prohibited", "Prohibited item"
    # A technical failure of the check itself, never a policy decision.
    UNAVAILABLE = "unavailable", "Unavailable"


class ModerationCase(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    content_type = models.CharField(max_length=40, default="listing")
    listing_id = models.UUIDField(db_index=True)
    seller_id = models.UUIDField(null=True, blank=True, db_index=True)
    revision_id = models.UUIDField(unique=True)
    content_hash = models.CharField(max_length=64, validators=[RegexValidator(r"\A[a-f0-9]{64}\Z")])
    rule_version = models.PositiveIntegerField()
    version = models.PositiveBigIntegerField(default=0)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(default=timezone.now)
    attempts = models.PositiveSmallIntegerField(default=0)
    next_attempt_at = models.DateTimeField(null=True)

    class Meta:
        indexes = [models.Index(fields=["status", "created_at"], name="moderation_queue_order")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=Status.values, rule_version__gte=1),
                name="moderation_case_known_state_and_rule",
            ),
        ]


class Decision(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    case = models.ForeignKey(ModerationCase, on_delete=models.PROTECT, related_name="decisions")
    version = models.PositiveBigIntegerField()
    rule_version = models.PositiveIntegerField()
    outcome = models.CharField(max_length=16, choices=Outcome.choices)
    reason_code = models.CharField(max_length=80)
    reason = models.CharField(max_length=500)
    assessment = models.JSONField(default=dict, blank=True)
    automated = models.BooleanField(default=False)
    staff_actor = models.UUIDField(null=True, blank=True)
    decided_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["case", "version"], name="moderation_decision_version"),
            models.CheckConstraint(
                condition=models.Q(outcome__in=Outcome.values, version__gte=1, rule_version__gte=1),
                name="moderation_decision_known_state_and_rule",
            ),
            models.CheckConstraint(
                condition=models.Q(automated=True, staff_actor__isnull=True)
                | models.Q(automated=False, staff_actor__isnull=False),
                name="moderation_decision_has_one_authority",
            ),
        ]
