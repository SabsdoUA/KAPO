from django.urls import path
from kapo_support.service import readiness

from . import api

urlpatterns = [
    path("health/ready", readiness),
    path("api/v1/checkout/<uuid:listing_id>", api.checkout),
    path("api/v1/checkout/<uuid:listing_id>/quote", api.checkout_quote),
    path("api/v1/delivery-points", api.delivery_points),
    path("api/v1/orders", api.order_collection),
    path("api/v1/orders/<uuid:order_id>", api.order_detail),
    path("api/v1/orders/<uuid:order_id>/decision", api.order_decision),
    path("api/v1/orders/<uuid:order_id>/cancel", api.order_cancel),
    path("api/v1/orders/<uuid:order_id>/shipment", api.shipment_retry),
    path("api/v1/orders/<uuid:order_id>/shipment/handover", api.shipment_handover),
    path("api/v1/orders/<uuid:order_id>/shipment/refresh", api.shipment_refresh),
    path("api/v1/orders/<uuid:order_id>/shipment/label", api.shipment_label),
]
