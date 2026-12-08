"""AI/Search-owned state and public Marketplace projections."""

from uuid import uuid4

from django.db import models
from django.db.models.lookups import Exact
from pgvector.django import VectorField


class Locale(models.TextChoices):
    SK = "sk", "Slovak"
    EN = "en", "English"


class SearchSort(models.TextChoices):
    RELEVANCE = "relevance", "Relevance"
    NEWEST = "newest", "Newest"
    VIEWS = "views", "Views"
    FOR_YOU = "for_you", "For you"


class SearchSession(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner_user_id = models.UUIDField(null=True, blank=True)
    guest_session_hash = models.CharField(max_length=64, null=True, blank=True)
    locale = models.CharField(max_length=2, choices=Locale.choices)
    criteria_version = models.PositiveBigIntegerField(default=0)
    active_listing_id = models.UUIDField(null=True, blank=True)
    context = models.JSONField(default=dict, blank=True)
    expires_at = models.DateTimeField(db_index=True)
    history_started_at = models.DateTimeField(null=True)
    history_updated_at = models.DateTimeField(null=True)
    # Owner-chosen name; empty means the first message titles the conversation.
    history_title = models.CharField(max_length=120, blank=True, default="")

    class Meta:
        indexes = [
            models.Index(
                fields=["owner_user_id", "-history_updated_at"], name="search_owner_history"
            )
        ]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(owner_user_id__isnull=False, guest_session_hash__isnull=True)
                    | (
                        models.Q(owner_user_id__isnull=True, guest_session_hash__isnull=False)
                        & ~models.Q(guest_session_hash="")
                    )
                ),
                name="search_session_one_owner",
            ),
            models.CheckConstraint(
                condition=models.Q(locale__in=Locale.values), name="search_session_known_locale"
            ),
        ]


class SearchTurn(models.Model):
    session = models.ForeignKey(SearchSession, on_delete=models.CASCADE, related_name="turns")
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    reply = models.JSONField()

    class Meta:
        indexes = [models.Index(fields=["session", "id"], name="search_turn_history")]


class SearchCriteria(models.Model):
    session = models.ForeignKey(SearchSession, on_delete=models.CASCADE, related_name="criteria")
    version = models.PositiveBigIntegerField()
    category = models.UUIDField(null=True, blank=True)
    price_min_cents = models.PositiveBigIntegerField(null=True, blank=True)
    price_max_cents = models.PositiveBigIntegerField(null=True, blank=True)
    condition_set = models.JSONField(default=list, blank=True)
    color = models.CharField(max_length=120, blank=True)
    brand = models.CharField(max_length=120, blank=True)
    shipping = models.BooleanField(null=True, blank=True)
    pickup = models.BooleanField(null=True, blank=True)
    geography = models.CharField(max_length=160, blank=True)
    validated_attributes = models.JSONField(default=dict, blank=True)
    sort = models.CharField(max_length=9, choices=SearchSort.choices, default=SearchSort.RELEVANCE)
    published_within_days = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["session", "version"], name="criteria_session_version"),
            models.CheckConstraint(
                condition=(
                    models.Q(price_min_cents__isnull=True)
                    | models.Q(price_max_cents__isnull=True)
                    | models.Q(price_min_cents__lte=models.F("price_max_cents"))
                ),
                name="criteria_ordered_prices",
            ),
            models.CheckConstraint(
                condition=models.Q(sort__in=SearchSort.values), name="criteria_known_sort"
            ),
        ]


class ListingProjection(models.Model):
    listing_id = models.UUIDField(primary_key=True, editable=False)
    source_version = models.PositiveBigIntegerField()
    approved_revision_id = models.UUIDField(null=True, blank=True)
    category = models.UUIDField(null=True, blank=True)
    title = models.TextField(blank=True)
    description = models.TextField(blank=True)
    lexical_title = models.TextField(blank=True, default="")
    lexical_description = models.TextField(blank=True, default="")
    lexical_model = models.TextField(blank=True, default="")
    price_cents = models.PositiveBigIntegerField(null=True, blank=True)
    condition = models.CharField(max_length=32, blank=True)
    color = models.CharField(max_length=120, blank=True)
    brand = models.CharField(max_length=120, blank=True)
    shipping = models.BooleanField(null=True, blank=True)
    pickup = models.BooleanField(null=True, blank=True)
    geography = models.CharField(max_length=160, blank=True)
    verified_attributes = models.JSONField(default=dict, blank=True)
    eligible = models.BooleanField(default=False)
    is_preview = models.BooleanField(default=False)
    indexed_at = models.DateTimeField()
    created_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["listing_id", "approved_revision_id"],
                name="search_projection_approved_revision",
            ),
            models.CheckConstraint(
                condition=models.Q(eligible=False)
                | models.Q(
                    approved_revision_id__isnull=False,
                    category__isnull=False,
                    price_cents__isnull=False,
                ),
                name="search_eligible_has_approved_facts",
            ),
        ]
        indexes = [
            models.Index(fields=["eligible", "category", "price_cents"]),
            models.Index(fields=["eligible", "brand", "category"], name="search_brand_facet"),
            models.Index(fields=["eligible", "geography", "category"], name="search_geo_facet"),
            models.Index(fields=["eligible", "created_at"], name="search_recent_listings"),
        ]


class VectorDimensions(models.Func):
    function = "vector_dims"
    output_field = models.IntegerField()

    def as_sqlite(self, compiler, connection, **kwargs):
        return super().as_sql(compiler, connection, function="json_array_length", **kwargs)


class ListingEmbedding(models.Model):
    listing = models.ForeignKey(ListingProjection, on_delete=models.CASCADE)
    revision_id = models.UUIDField()
    model_version = models.CharField(max_length=160)
    dimensions = models.PositiveIntegerField()
    vector = VectorField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["listing", "model_version"], name="search_embedding_listing_model"
            ),
            models.CheckConstraint(
                condition=models.Q(dimensions__gt=0)
                & Exact(VectorDimensions("vector"), models.F("dimensions")),
                name="search_embedding_vector_dimensions",
            ),
        ]


class ListingEnrichment(models.Model):
    """Model-written search words for one approved revision of a listing."""

    listing = models.OneToOneField(ListingProjection, on_delete=models.CASCADE)
    revision_id = models.UUIDField()
    model_version = models.CharField(max_length=160)
    tags = models.JSONField(default=list)
    updated_at = models.DateTimeField(auto_now=True)
