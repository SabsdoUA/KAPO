"""Isolated synthetic read model. Future listing commands own separate domain tables."""

from django.db import models


class DemoCategory(models.Model):
    id = models.UUIDField(primary_key=True)
    labels = models.JSONField()


class DemoListing(models.Model):
    id = models.UUIDField(primary_key=True)
    category = models.ForeignKey(DemoCategory, on_delete=models.PROTECT)
    revision_id = models.UUIDField(unique=True)
    title = models.CharField(max_length=180)
    cents = models.PositiveIntegerField()
    location = models.CharField(max_length=100)
    image = models.CharField(max_length=160)
    description = models.TextField()
    seller = models.CharField(max_length=80)
    seller_id = models.UUIDField()
    created_at = models.DateTimeField()
    popularity = models.PositiveIntegerField()
    position = models.PositiveIntegerField()


class AlphaPublication(models.Model):
    listing = models.OneToOneField(DemoListing, on_delete=models.CASCADE, primary_key=True)
    condition = models.CharField(max_length=4)
    attributes = models.JSONField(default=dict)
    pickup = models.BooleanField()
    shipping = models.BooleanField()


class AlphaPhoto(models.Model):
    id = models.UUIDField(primary_key=True)
    publication = models.ForeignKey(
        AlphaPublication, on_delete=models.CASCADE, related_name="photos"
    )
    position = models.PositiveSmallIntegerField()
    content = models.BinaryField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["publication", "position"], name="alpha_photo_position"
            ),
        ]
