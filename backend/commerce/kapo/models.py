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
    # Set for an order paid through a checkout attempt; its unit is held from payment on.
    checkout_attempt = models.ForeignKey(
        "CheckoutAttempt", null=True, blank=True, on_delete=models.PROTECT, related_name="orders"
    )
    # A paid order that ended without delivery and whose money still has to be returned.
    refund_pending = models.BooleanField(default=False)
    refunded_at = models.DateTimeField(null=True, blank=True)
    # Inspection of a paid order: starts once at confirmed receipt and never restarts.
    delivered_at = models.DateTimeField(null=True, blank=True)
    inspection_ends_at = models.DateTimeField(null=True, blank=True)
    buyer_accepted_at = models.DateTimeField(null=True, blank=True)
    # Seller transfer through the payment provider, separate from any bank payout.
    payout_ref = models.CharField(max_length=40, blank=True)
    paid_out_at = models.DateTimeField(null=True, blank=True)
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
    # Blank for Packeta: the seller enters the parcel size in the Packeta app.
    weight_g = models.PositiveIntegerField(null=True, blank=True)
    length_cm = models.PositiveIntegerField(null=True, blank=True)
    width_cm = models.PositiveIntegerField(null=True, blank=True)
    height_cm = models.PositiveIntegerField(null=True, blank=True)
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


class Cart(models.Model):
    """A buyer's items from any sellers; every change bumps the version the quote binds to."""

    buyer_id = models.UUIDField(primary_key=True)
    version = models.PositiveBigIntegerField(default=1)
    updated_at = models.DateTimeField(default=timezone.now)


class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="items")
    listing_id = models.UUIDField()
    # Delivery chosen by the buyer for this item; blank until chosen.
    carrier = models.CharField(max_length=10, choices=Carrier.choices, blank=True)
    service = models.CharField(max_length=14, choices=Service.choices, blank=True)
    added_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["cart", "listing_id"], name="cart_item_once"),
        ]


class AttemptStatus(models.TextChoices):
    RESERVING = "reserving", "Reserving the items"
    PAYING = "paying", "Waiting for the payment provider"
    PAID = "paid", "Paid; orders created"
    FAILED = "failed", "Not paid; items released"
    UNKNOWN = "unknown", "Payment outcome unknown; items stay held"


class CheckoutAttempt(models.Model):
    """One confirmed cart quote on its way to payment; its key replays the same attempt.

    The attempt ID is the payment operation key. Each line carries the order ID that is
    also the Marketplace hold ID, so reservation, payment and order creation all replay.
    """

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    buyer_id = models.UUIDField(db_index=True)
    key = models.CharField(max_length=255)
    request_hash = models.CharField(max_length=64)
    quote_hash = models.CharField(max_length=64)
    cart_version = models.PositiveBigIntegerField()
    lines = models.JSONField()
    total_cents = models.PositiveBigIntegerField()
    currency = models.CharField(max_length=3, default="EUR")
    status = models.CharField(
        max_length=10, choices=AttemptStatus.choices, default=AttemptStatus.RESERVING
    )
    failure = models.CharField(max_length=40, blank=True)
    payment_provider = models.CharField(max_length=20)
    payment_ref = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["buyer_id", "key"], name="checkout_attempt_key"),
            models.CheckConstraint(
                condition=models.Q(status__in=AttemptStatus.values), name="attempt_known_status"
            ),
        ]


class FakePayment(models.Model):
    """Provider-side state of the labeled fake payment adapter; never real money."""

    operation_key = models.CharField(max_length=80, unique=True)
    reference = models.CharField(max_length=40, unique=True)
    amount_cents = models.PositiveBigIntegerField()
    refunded_cents = models.PositiveBigIntegerField(default=0)
    refund_keys = models.JSONField(default=list)
    created_at = models.DateTimeField(default=timezone.now)


class DisputeReason(models.TextChoices):
    NOT_RECEIVED = "not_received", "Not received"
    NOT_AS_DESCRIBED = "not_as_described", "Not as described"
    DAMAGED = "damaged", "Damaged"
    OTHER = "other", "Other"


class DisputeStatus(models.TextChoices):
    OPEN = "open", "Open"
    REFUNDED = "refunded", "Resolved with a refund"
    RELEASED = "released", "Resolved for the seller"


class Dispute(models.Model):
    """A buyer's dispute on a paid order; while open it blocks the seller transfer."""

    order = models.OneToOneField(Order, primary_key=True, on_delete=models.PROTECT)
    reason = models.CharField(max_length=20, choices=DisputeReason.choices)
    details = models.TextField(max_length=2000)
    status = models.CharField(
        max_length=10, choices=DisputeStatus.choices, default=DisputeStatus.OPEN
    )
    opened_at = models.DateTimeField(default=timezone.now)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.UUIDField(null=True, blank=True)
    resolution_note = models.CharField(max_length=500, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=DisputeStatus.values)
                & models.Q(reason__in=DisputeReason.values),
                name="dispute_known_states",
            )
        ]


class FakeTransfer(models.Model):
    """Seller transfer recorded by the labeled fake payment adapter; never real money."""

    operation_key = models.CharField(max_length=80, unique=True)
    reference = models.CharField(max_length=40, unique=True)
    amount_cents = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(default=timezone.now)


class Review(models.Model):
    """A buyer's review of a seller: of one completed order, or of one in-person pickup
    arranged in a chat without an online order. At most one per order or chat."""

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    # Unique: a retried or concurrent submission cannot add a second review.
    order = models.OneToOneField(
        Order, on_delete=models.PROTECT, related_name="review", null=True, blank=True
    )
    conversation_id = models.UUIDField(null=True, blank=True, unique=True)
    buyer_id = models.UUIDField()
    buyer_name = models.CharField(max_length=40, blank=True)
    seller_id = models.UUIDField()
    rating = models.PositiveSmallIntegerField()
    text = models.TextField(max_length=2000)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(rating__gte=1, rating__lte=5), name="review_rating_range"
            ),
            models.CheckConstraint(
                condition=models.Q(order__isnull=False, conversation_id__isnull=True)
                | models.Q(order__isnull=True, conversation_id__isnull=False),
                name="review_one_source",
            ),
        ]
        indexes = [
            models.Index(fields=["seller_id", "-created_at", "-id"], name="review_seller_newest")
        ]
