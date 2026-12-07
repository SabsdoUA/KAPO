"""Allowlisted browser routes to the Commerce and Messaging owners."""

import re

from ..middleware import RoutePolicy

ID = r"[0-9a-fA-F-]{36}"
COMMERCE = re.compile(
    rf"/api/v1/(?:checkout/{ID}(?:/quote)?|delivery-points"
    rf"|orders(?:/{ID}(?:/decision|/cancel|/shipment(?:/handover|/refresh|/label)?)?)?)"
)
MESSAGING = re.compile(
    rf"/api/v1/conversations(?:/system/(?:messages|read)"
    rf"|/{ID}/(?:messages|read|attachments(?:/{ID})?))?"
)
# A chat upload or download carries one file of up to 10 MB.
ATTACHMENT_UPLOAD = re.compile(rf"/api/v1/conversations/{ID}/attachments")
ATTACHMENT_FILE = re.compile(rf"/api/v1/conversations/{ID}/attachments/{ID}")
ATTACHMENT_LIMIT = 10 * 1024 * 1024 + 64 * 1024


def route_for(path, *, commerce_enabled, messaging_enabled):
    if commerce_enabled and COMMERCE.fullmatch(path):
        return RoutePolicy("commerce", authenticated=True)
    if messaging_enabled and MESSAGING.fullmatch(path):
        return RoutePolicy("messaging", authenticated=True)
    return None
