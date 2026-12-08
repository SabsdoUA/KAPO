"""Marketplace-owned listing records and the isolated Alpha catalog."""

from uuid import uuid4

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone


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


class Favorite(models.Model):
    legacy_user_id = models.PositiveBigIntegerField(null=True)
    user_id = models.UUIDField(null=True)
    listing_id = models.UUIDField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["legacy_user_id", "listing_id"], name="favorite_owner_listing"
            ),
            models.UniqueConstraint(
                fields=["user_id", "listing_id"], name="favorite_account_listing"
            ),
            models.CheckConstraint(
                condition=models.Q(legacy_user_id__isnull=False, user_id__isnull=True)
                | models.Q(legacy_user_id__isnull=True, user_id__isnull=False),
                name="favorite_has_one_owner",
            ),
        ]
        indexes = [
            models.Index(fields=["legacy_user_id", "-id"], name="favorite_owner_recent"),
            models.Index(fields=["user_id", "-id"], name="favorite_account_recent"),
        ]


class CompletedSale(models.Model):
    transaction_item_id = models.UUIDField(primary_key=True)
    seller_id = models.UUIDField(db_index=True)


class PublishedRating(models.Model):
    review_id = models.UUIDField(primary_key=True)
    recipient_id = models.UUIDField(db_index=True)
    rating = models.PositiveSmallIntegerField()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(rating__gte=1, rating__lte=5),
                name="public_rating_range",
            )
        ]


class FulfillmentMode(models.TextChoices):
    PICKUP = "pickup", "Personal pickup"
    SHIPPING = "shipping", "Shipping"


def fulfillment_modes():
    return list(FulfillmentMode.values)


def validate_modes(modes):
    if (
        not isinstance(modes, list)
        or not modes
        or any(mode not in FulfillmentMode.values for mode in modes)
        or len(modes) != len(set(modes))
    ):
        raise ValidationError("Select distinct supported fulfillment modes.")


def validate_category_labels(labels):
    if (
        not isinstance(labels, dict)
        or set(labels) != {"sk", "en"}
        or any(
            not isinstance(label, str) or not label.strip() or len(label) > 100
            for label in labels.values()
        )
    ):
        raise ValidationError("Provide non-empty Slovak and English category labels.")


def validate_attribute_rules(rules):
    if not isinstance(rules, dict) or len(rules) > 30:
        raise ValidationError("Category attributes must be a mapping of up to thirty rules.")
    for name, rule in rules.items():
        if (
            not isinstance(name, str)
            or not name.isascii()
            or not 1 <= len(name) <= 40
            or not name.replace("_", "").isalnum()
            or not isinstance(rule, dict)
            or set(rule) != {"type", "required"}
            or rule["type"] not in ("string", "integer", "number", "boolean")
            or type(rule["required"]) is not bool
        ):
            raise ValidationError(
                "Category attributes require a name, scalar type and required flag."
            )


class Category(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    parent = models.ForeignKey("self", on_delete=models.PROTECT, null=True, blank=True)
    labels = models.JSONField(validators=[validate_category_labels])
    attribute_schema_version = models.PositiveIntegerField(default=1)
    attribute_rules = models.JSONField(
        default=dict, blank=True, validators=[validate_attribute_rules]
    )
    allowed_fulfillment_modes = models.JSONField(
        default=fulfillment_modes, validators=[validate_modes]
    )

    def clean(self):
        super().clean()
        visited = {self.pk}
        ancestor = self.parent_id
        while ancestor is not None:
            if ancestor in visited:
                raise ValidationError({"parent": "Category hierarchy cannot contain a cycle."})
            visited.add(ancestor)
            ancestor = (
                type(self).objects.filter(pk=ancestor).values_list("parent_id", flat=True).first()
            )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(parent=models.F("id")), name="category_not_own_parent"
            ),
            models.CheckConstraint(
                condition=models.Q(attribute_schema_version__gte=1),
                name="category_supported_schema_version",
            ),
        ]


class Visibility(models.TextChoices):
    PRIVATE = "private", "Private"
    PUBLIC = "public", "Public"
    WITHDRAWN = "withdrawn", "Withdrawn"
    HIDDEN = "hidden", "Hidden"


class InventoryState(models.TextChoices):
    AVAILABLE = "available", "Available"
    RESERVED = "reserved", "Reserved"
    PAYMENT_HOLD = "payment_hold", "Payment hold"
    SOLD = "sold", "Sold"
    UNAVAILABLE = "unavailable", "Unavailable"


class Listing(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    seller_id = models.UUIDField(null=True, blank=True, db_index=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, null=True, blank=True)
    published_revision = models.ForeignKey(
        "ListingRevision", related_name="+", on_delete=models.PROTECT, null=True, blank=True
    )
    pending_revision = models.ForeignKey(
        "ListingRevision", related_name="+", on_delete=models.PROTECT, null=True, blank=True
    )
    version = models.PositiveBigIntegerField(default=0)
    visibility = models.CharField(
        max_length=12, choices=Visibility.choices, default=Visibility.PRIVATE
    )
    inventory_state = models.CharField(
        max_length=16, choices=InventoryState.choices, default=InventoryState.AVAILABLE
    )
    active_hold_id = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    legacy_source_id = models.UUIDField(unique=True, null=True, blank=True)
    # A seller can record a sale made outside KAPO and undo that mark later. Sales
    # completed through Commerce never set this flag and stay final.
    seller_marked_sold = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(legacy_source_id__isnull=True, seller_id__isnull=False)
                | models.Q(
                    legacy_source_id__isnull=False,
                    seller_id__isnull=True,
                    published_revision__isnull=True,
                    pending_revision__isnull=True,
                    visibility=Visibility.HIDDEN,
                    inventory_state=InventoryState.UNAVAILABLE,
                ),
                name="listing_legacy_has_no_transaction_authority",
            ),
            models.CheckConstraint(
                condition=models.Q(visibility__in=Visibility.values)
                & (
                    ~models.Q(visibility=Visibility.PUBLIC)
                    | models.Q(published_revision__isnull=False)
                ),
                name="listing_visibility_requires_revision",
            ),
            models.CheckConstraint(
                condition=models.Q(inventory_state__in=InventoryState.values),
                name="listing_known_inventory_state",
            ),
            models.CheckConstraint(
                condition=~models.Q(published_revision=models.F("pending_revision")),
                name="listing_distinct_revision_pointers",
            ),
        ]
        indexes = [
            # Serves the public catalog's newest-first seek pagination.
            models.Index(
                fields=["-created_at", "id"],
                condition=models.Q(visibility=Visibility.PUBLIC),
                name="listing_public_recent",
            ),
        ]


class Condition(models.TextChoices):
    NEW = "new", "New"
    USED = "used", "Used"


class ModerationState(models.TextChoices):
    UNREVIEWED = "unreviewed", "Alpha import"
    PENDING = "pending", "Pending"
    REVIEW_REQUIRED = "review_required", "Review required"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    # Confirmed prohibited item: the revision can never be published.
    PROHIBITED = "prohibited", "Prohibited item"
    UNAVAILABLE = "unavailable", "Unavailable"


class ListingRevision(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    listing = models.ForeignKey(Listing, on_delete=models.PROTECT, related_name="revisions")
    revision_number = models.PositiveIntegerField()
    title = models.CharField(max_length=180)
    description = models.TextField()
    price_cents = models.PositiveBigIntegerField()
    condition = models.CharField(max_length=4, choices=Condition.choices, null=True, blank=True)
    location = models.CharField(max_length=100)
    attributes = models.JSONField(default=dict, blank=True)
    fulfillment_options = models.JSONField(default=list, blank=True)
    moderation_state = models.CharField(
        max_length=16, choices=ModerationState.choices, default=ModerationState.PENDING
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["listing", "revision_number"], name="listing_unique_revision_number"
            ),
            models.CheckConstraint(
                condition=models.Q(revision_number__gte=1), name="listing_positive_revision_number"
            ),
            models.CheckConstraint(
                condition=models.Q(moderation_state__in=ModerationState.values)
                & (
                    models.Q(condition__isnull=False, condition__in=Condition.values)
                    | models.Q(condition__isnull=True, moderation_state=ModerationState.UNREVIEWED)
                ),
                name="revision_known_moderation_and_condition",
            ),
        ]


class ImageState(models.TextChoices):
    PENDING = "pending", "Pending"
    VALIDATED = "validated", "Validated"
    REJECTED = "rejected", "Rejected"


class ListingImage(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    revision = models.ForeignKey(ListingRevision, on_delete=models.PROTECT, related_name="images")
    original_ref = models.CharField(max_length=512)
    derivative_ref = models.CharField(max_length=512, blank=True)
    mime = models.CharField(max_length=16)
    bytes = models.PositiveIntegerField()
    checksum = models.CharField(max_length=64, validators=[RegexValidator(r"\A[a-f0-9]{64}\Z")])
    position = models.PositiveSmallIntegerField()
    validation_state = models.CharField(
        max_length=12, choices=ImageState.choices, default=ImageState.PENDING
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["revision", "position"], name="listing_image_position"),
            models.CheckConstraint(
                condition=models.Q(
                    bytes__gte=1,
                    bytes__lte=10 * 1024 * 1024,
                    mime__in=["image/jpeg", "image/png", "image/webp"],
                    position__lt=10,
                    validation_state__in=ImageState.values,
                ),
                name="listing_image_allowed_metadata",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(validation_state=ImageState.VALIDATED) & ~models.Q(derivative_ref="")
                )
                | (~models.Q(validation_state=ImageState.VALIDATED) & models.Q(derivative_ref="")),
                name="listing_image_validated_derivative",
            ),
        ]


class Draft(models.Model):
    listing = models.OneToOneField(
        Listing, primary_key=True, related_name="draft", on_delete=models.CASCADE
    )
    owner_id = models.UUIDField(db_index=True)
    draft_version = models.PositiveBigIntegerField(default=0)
    proposed_content = models.JSONField(default=dict, blank=True)
    confirmed_fields = models.JSONField(default=list, blank=True)
    updated_at = models.DateTimeField(default=timezone.now)


class DraftUploadState(models.TextChoices):
    AWAITING_UPLOAD = "awaiting_upload", "Awaiting upload"
    PENDING = "pending", "Pending validation"
    VALIDATING = "validating", "Validating"
    VALIDATED = "validated", "Validated"
    REJECTED = "rejected", "Rejected"
    CLEANUP = "cleanup", "Awaiting cleanup"


class DraftUpload(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    draft = models.ForeignKey(Draft, related_name="uploads", on_delete=models.PROTECT)
    mime = models.CharField(max_length=16)
    size = models.PositiveIntegerField()
    checksum = models.CharField(max_length=64)
    position = models.PositiveSmallIntegerField()
    state = models.CharField(
        max_length=16, choices=DraftUploadState.choices, default=DraftUploadState.AWAITING_UPLOAD
    )
    upload_deadline = models.DateTimeField()
    validation_deadline = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["draft", "position"],
                condition=~models.Q(state=DraftUploadState.CLEANUP),
                name="draft_upload_unique_position",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    size__gte=1,
                    size__lte=10 * 1024 * 1024,
                    mime__in=["image/jpeg", "image/png", "image/webp"],
                    position__lt=10,
                    state__in=DraftUploadState.values,
                ),
                name="draft_upload_allowed_metadata",
            ),
        ]
        indexes = [
            models.Index(fields=["state", "upload_deadline"], name="draft_upload_work_queue")
        ]


class RevisionPublication(models.Model):
    revision = models.OneToOneField(
        ListingRevision, primary_key=True, on_delete=models.PROTECT, related_name="publication"
    )
    category = models.ForeignKey(Category, on_delete=models.PROTECT)
    snapshot = models.JSONField()
    content_hash = models.CharField(max_length=64)
    confirmation_hash = models.CharField(max_length=64)
    submitted_at = models.DateTimeField(default=timezone.now)
    decision_version = models.PositiveBigIntegerField(default=0)
    decision_id = models.UUIDField(null=True, unique=True)


class ListingView(models.Model):
    """One visitor's daily view of a public listing, used for seller statistics.

    ``viewer`` is a salted digest of the signed-in account or the gateway's
    hashed client scope, so the table holds no raw identifiers.
    """

    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="views")
    day = models.DateField()
    viewer = models.CharField(max_length=64)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["listing", "day", "viewer"], name="listing_view_unique_daily_viewer"
            )
        ]
        indexes = [models.Index(fields=["listing", "day"], name="listing_view_daily")]


class ListingWithdrawal(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    listing = models.OneToOneField(Listing, on_delete=models.PROTECT, related_name="withdrawal")
    reason = models.CharField(max_length=500)
    payment_hold_id = models.UUIDField(null=True)
    requested_at = models.DateTimeField(default=timezone.now)
    completed_at = models.DateTimeField(null=True)
