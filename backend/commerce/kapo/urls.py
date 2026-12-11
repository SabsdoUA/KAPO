from django.urls import path
from kapo_support.service import readiness

from . import api

urlpatterns = [
    path("health/ready", readiness),
    path("api/v1/checkout/attempts", api.checkout_attempts),
    path("api/v1/checkout/attempts/<uuid:attempt_id>", api.checkout_attempt),
    path("api/v1/checkout/<uuid:listing_id>", api.checkout),
    path("api/v1/checkout/<uuid:listing_id>/quote", api.checkout_quote),
    path("api/v1/cart", api.cart_view),
    path("api/v1/cart/items/<uuid:listing_id>", api.cart_item),
    path("api/v1/cart/items/<uuid:listing_id>/delivery", api.cart_item_delivery),
    path("api/v1/delivery-points", api.delivery_points),
    path("api/v1/orders", api.order_collection),
    path("api/v1/orders/<uuid:order_id>", api.order_detail),
    path("api/v1/orders/<uuid:order_id>/decision", api.order_decision),
    path("api/v1/orders/<uuid:order_id>/cancel", api.order_cancel),
    path("api/v1/orders/<uuid:order_id>/receipt", api.order_receipt),
    path("api/v1/orders/<uuid:order_id>/inspection-acceptance", api.order_acceptance),
    path("api/v1/orders/<uuid:order_id>/disputes", api.order_dispute),
    path("api/v1/order-items/<uuid:order_id>/reviews", api.order_review),
    path("api/v1/profiles/<uuid:user_id>/reviews", api.profile_reviews),
    path("api/v1/profiles/<uuid:user_id>/review-options", api.review_options),
    path("api/v1/profiles/<uuid:user_id>/pickup-reviews", api.pickup_review),
    path("api/v1/ops/disputes", api.ops_disputes),
    path("api/v1/ops/disputes/<uuid:order_id>/resolution", api.ops_dispute_resolution),
    path("api/v1/orders/<uuid:order_id>/shipment", api.shipment_retry),
    path("api/v1/orders/<uuid:order_id>/shipment/handover", api.shipment_handover),
    path("api/v1/orders/<uuid:order_id>/shipment/refresh", api.shipment_refresh),
    path("api/v1/orders/<uuid:order_id>/shipment/label", api.shipment_label),
]
