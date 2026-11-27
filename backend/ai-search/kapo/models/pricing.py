"""Source-versioned facts used to compute comparable listing prices."""

from django.db import models


class PriceKind(models.TextChoices):
    ASKING = "asking", "Asking price"
    VERIFIED_SOLD = "verified_sold", "Verified sale"


class PriceObservation(models.Model):
    kind = models.CharField(max_length=16, choices=PriceKind.choices)
    source_id = models.UUIDField()
    source_version = models.PositiveBigIntegerField()
    listing_id = models.UUIDField()
    category_id = models.UUIDField()
    amount_cents = models.PositiveBigIntegerField()
    eligible = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["kind", "source_id"], name="pricing_one_source_record"),
            models.CheckConstraint(
                condition=models.Q(kind__in=PriceKind.values), name="pricing_known_source_kind"
            ),
        ]
        indexes = [
            models.Index(
                fields=["category_id", "kind", "eligible"], name="pricing_category_evidence"
            )
        ]
