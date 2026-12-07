"""Allowlisted browser routes to the Commerce and Messaging owners."""

import re

from ..middleware import RoutePolicy

ID = r"[0-9a-fA-F-]{36}"
COMMERCE = re.compile(
    rf"/api/v1/(?:checkout/{ID}(?:/quote)?|delivery-points"
    rf"|orders(?:/{ID}(?:/decision|/cancel|/shipment(?:/handover|/refresh|/label)?)?)?)"
)
MESSAGING = re.compile(rf"/api/v1/conversations(?:/{ID}/(?:messages|read))?")


def route_for(path, *, commerce_enabled, messaging_enabled):
    if commerce_enabled and COMMERCE.fullmatch(path):
        return RoutePolicy("commerce", authenticated=True)
    if messaging_enabled and MESSAGING.fullmatch(path):
        return RoutePolicy("messaging", authenticated=True)
    return None
