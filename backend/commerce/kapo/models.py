"""Commerce-owned purchase requests, agreed terms, shipments and pending notices.

A purchase request is a single-seller, single-item order in this slice. Payment and
multi-seller carts stay outside it. Seller decision, shipment registration and physical
handover are tracked in separate fields so one cannot imply another.
"""

from uuid import uuid4

from django.db import models
from django.utils import timezone


class OrderStatus(models.TextChoices):
    AWAITING_SELLER = "awaiting_seller", "Awaiting seller confirmation"
    ACCEPTED = "accepted", "Accepted by seller"
    DECLINED = "declined", "Declined by seller"
    UNAVAILABLE = "unavailable", "Item no longer available"
    CANCELLED = "cancelled", "Cancelled by seller after acceptance"


class Carrier(models.TextChoices):
    PACKETA = "packeta", "Packeta"
    GLS = "gls", "GLS"


class Service(models.TextChoices):
    PICKUP_POINT = "pickup_point", "Pickup point"
    LOCKER = "locker", "Parcel locker"
    ADDRESS = "address", "Delivery to an address"


class Order(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    number = models.CharField(max_length=16, unique=True)
    buyer_id = models.UUIDField(db_index=True)
    seller_id = models.UUIDField(db_index=True)
    listing_id = models.UUIDField(db_index=True)
    revision_id = models.UUIDField()
    # Agreed terms, immutable after creation.
    title = models.CharField(max_length=180)
    image_url = models.CharField(max_length=300, blank=True)
    item_cents = models.PositiveBigIntegerField()
    shipping_cents = models.PositiveBigIntegerField()
    fee_cents = models.PositiveBigIntegerField(default=0)
    total_cents = models.PositiveBigIntegerField()
    currency = models.CharField(max_length=3, default="EUR")
    commission_bps = models.PositiveIntegerField(default=300)
    fee_policy_version = models.CharField(max_length=40)
    rate_card_version = models.CharField(max_length=40)
    quote_hash = models.CharField(max_length=64)
    carrier = models.CharField(max_length=10, choices=Carrier.choices)
    service = models.CharField(max_length=14, choices=Service.choices)
    simulated = models.BooleanField(default=False)
    # Pickup point or locker chosen by the buyer, as the carrier identifies it.
    point_id = models.CharField(max_length=64, blank=True)
    point_name = models.CharField(max_length=200, blank=True)
    point_address = models.CharField(max_length=300, blank=True)
    # Private recipient contact and address; serialized by role and stage only.
    recipient = models.JSONField(default=dict)
    buyer_name = models.CharField(max_length=40, blank=True)
    seller_name = models.CharField(max_length=40, blank=True)
    status = models.CharField(
        max_length=16, choices=OrderStatus.choices, default=OrderStatus.AWAITING_SELLER
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    status_reason = models.CharField(max_length=40, blank=True)
    # A cancelled order whose Marketplace hold still has to be returned to inventory.
    hold_release_pending = models.BooleanField(default=False)
    version = models.PositiveBigIntegerField(default=1)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(buyer_id=models.F("seller_id")), name="order_no_self_purchase"
            ),
            models.CheckConstraint(
                condition=models.Q(
                    total_cents=models.F("item_cents")
                    + models.F("shipping_cents")
                    + models.F("fee_cents")
                ),
                name="order_total_is_sum",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=OrderStatus.values)
                & models.Q(carrier__in=Carrier.values)
                & models.Q(service__in=Service.values),
                name="order_known_states",
            ),
            # One open request per buyer and listing; a repeated click returns it.
            models.UniqueConstraint(
                fields=["buyer_id", "listing_id"],
                condition=models.Q(status="awaiting_seller"),
                name="order_one_open_request_per_buyer",
            ),
            # At most one accepted order per listing: the single unit.
            models.UniqueConstraint(
                fields=["listing_id"],
                condition=models.Q(status="accepted"),
                name="order_one_accepted_per_listing",
            ),
        ]
        indexes = [models.Index(fields=["listing_id", "status"], name="order_listing_status")]


class OrderCommand(models.Model):
    """Buyer submission identity: the same key replays the same order."""

    buyer_id = models.UUIDField()
    key = models.CharField(max_length=255)
    request_hash = models.CharField(max_length=64)
    order = models.ForeignKey(Order, on_delete=models.CASCADE)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["buyer_id", "key"], name="order_command_key")
        ]


class Registration(models.TextChoices):
    NOT_STARTED = "not_started", "Not started"
    SUBMITTING = "submitting", "Submitting to the carrier"
    REGISTERED = "registered", "Registered with the carrier"
    FAILED = "failed", "Rejected by the carrier"
    UNKNOWN = "unknown", "Carrier outcome unknown"
    CANCELLED = "cancelled", "Withdrawn from the carrier"


class Handover(models.TextChoices):
    NOT_READY = "not_ready", "Waiting for registration"
    AWAITING = "awaiting_handover", "Awaiting handover"
    SELLER_REPORTED = "seller_reported", "Seller reported handover"
    CARRIER_CONFIRMED = "carrier_confirmed", "Carrier confirmed receipt"


class Shipment(models.Model):
    order = models.OneToOneField(Order, primary_key=True, on_delete=models.CASCADE)
    carrier = models.CharField(max_length=10, choices=Carrier.choices)
    service = models.CharField(max_length=14, choices=Service.choices)
    simulated = models.BooleanField(default=False)
    # Stable carrier-side reference: the same value is sent on every attempt.
    operation_key = models.CharField(max_length=36, unique=True)
    weight_g = models.PositiveIntegerField()
    length_cm = models.PositiveIntegerField()
    width_cm = models.PositiveIntegerField()
    height_cm = models.PositiveIntegerField()
    sender = models.JSONField(default=dict, blank=True)
    registration = models.CharField(
        max_length=12, choices=Registration.choices, default=Registration.NOT_STARTED
    )
    attempts = models.PositiveIntegerField(default=0)
    lease_until = models.DateTimeField(null=True, blank=True)
    carrier_shipment_id = models.CharField(max_length=40, blank=True)
    tracking_number = models.CharField(max_length=40, blank=True)
    drop_off_code = models.CharField(max_length=40, blank=True)
    label_pdf = models.BinaryField(null=True, blank=True)
    registered_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=300, blank=True)
    handover = models.CharField(max_length=18, choices=Handover.choices, default=Handover.NOT_READY)
    handover_reported_at = models.DateTimeField(null=True, blank=True)
    carrier_status = models.CharField(max_length=200, blank=True)
    carrier_status_code = models.CharField(max_length=20, blank=True)
    carrier_confirmed_at = models.DateTimeField(null=True, blank=True)
    last_tracked_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(registration__in=Registration.values)
                & models.Q(handover__in=Handover.values),
                name="shipment_known_states",
            ),
            models.CheckConstraint(
                condition=~models.Q(registration="registered") | ~models.Q(carrier_shipment_id=""),
                name="shipment_registered_has_carrier_id",
            ),
        ]


class ShipmentAttempt(models.Model):
    """Audit of each carrier call; an unknown outcome is checked before any retry."""

    shipment = models.ForeignKey(Shipment, on_delete=models.CASCADE, related_name="history")
    number = models.PositiveIntegerField()
    action = models.CharField(max_length=12)  # create | lookup
    outcome = models.CharField(max_length=12)  # registered | failed | unknown | not_found
    detail = models.CharField(max_length=300, blank=True)
    at = models.DateTimeField(default=timezone.now)


class Notice(models.Model):
    """A Messaging card or outcome message waiting for delivery; replay-safe."""

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="notices")
    key = models.CharField(max_length=220, unique=True)
    payload = models.JSONField()
    delivered_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveIntegerField(default=0)
    available_at = models.DateTimeField(default=timezone.now)

    class Meta:
        indexes = [models.Index(fields=["delivered_at", "available_at"], name="notice_ready")]


class SimulatedParcel(models.Model):
    """Carrier-side state of the labeled test adapter, kept apart from real shipments."""

    carrier = models.CharField(max_length=10)
    reference = models.CharField(max_length=36)
    parcel_id = models.CharField(max_length=40)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["carrier", "reference"], name="simulated_reference")
        ]


class SimulatedFault(models.Model):
    """A test-profile instruction: lose the next carrier responses after creation."""

    kind = models.CharField(max_length=30)
    remaining = models.PositiveIntegerField(default=1)
