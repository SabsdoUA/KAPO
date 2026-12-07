"""Packeta REST/XML adapter (https://docs.packeta.com/docs/api-reference/api-methods).

Packeta documents no sandbox: with credentials this creates real packets in the
configured account. A packet costs nothing until it physically enters the Packeta
network, and cancelPacket withdraws one that was not handed over. Packeta offers no
lookup by order number, so an unknown createPacket outcome cannot be resolved through
the API; KAPO shows one label only, from the packet ID it recorded.
"""

import base64
import urllib.error
import urllib.request
from xml.etree import ElementTree
from xml.sax.saxutils import escape

from django.conf import settings

from . import CarrierRejected, CarrierUnavailable, ParcelRequest, Registered, Tracking

# Packet status codes after 1 ("We have received the packet data") mean that Packeta
# has the parcel; 11 is cancelled.
NOT_HANDED_OVER = {"1", "11"}


def _xml(method: str, fields: list[tuple[str, object]]) -> bytes:
    def render(name, value):
        if isinstance(value, list):
            return f"<{name}>" + "".join(render(k, v) for k, v in value) + f"</{name}>"
        return f"<{name}>{escape(str(value))}</{name}>"

    body = render("apiPassword", settings.PACKETA_API_PASSWORD) + "".join(
        render(name, value) for name, value in fields
    )
    return f'<?xml version="1.0" encoding="utf-8"?><{method}>{body}</{method}>'.encode()


def _call(method: str, fields: list[tuple[str, object]]) -> ElementTree.Element:
    request = urllib.request.Request(
        settings.PACKETA_API_URL,
        data=_xml(method, fields),
        headers={"Content-Type": "text/xml; charset=utf-8"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=settings.CARRIER_TIMEOUT_SECONDS) as reply:
            raw = reply.read(5 * 1024 * 1024)
        root = ElementTree.fromstring(raw)
    except (OSError, urllib.error.URLError, ElementTree.ParseError, TimeoutError) as error:
        raise CarrierUnavailable(f"Packeta {method}: {type(error).__name__}") from None
    if root.findtext("status") != "ok":
        detail = root.findtext("string") or root.findtext("fault") or "rejected"
        details = " ".join(
            (node.text or "") for node in root.iter() if node.tag in {"fault", "attribute"}
        )
        raise CarrierRejected(f"Packeta {method}: {detail} {details}".strip()[:300])
    result = root.find("result")
    if result is None:
        raise CarrierUnavailable(f"Packeta {method}: missing result")
    return result


class Packeta:
    name = "packeta"

    def create(self, parcel: ParcelRequest) -> Registered:
        recipient = parcel.recipient
        attributes: list[tuple[str, object]] = [
            ("number", parcel.reference.replace("-", "")),
            ("name", recipient["first_name"]),
            ("surname", recipient["last_name"]),
        ]
        for name in ("email", "phone"):
            if recipient.get(name):
                attributes.append((name, recipient[name]))
        if parcel.service == "address":
            attributes += [
                ("addressId", settings.PACKETA_SK_HOME_CARRIER_ID),
                ("street", recipient["street"]),
                ("houseNumber", recipient["house_number"]),
                ("city", recipient["city"]),
                ("zip", recipient["postal_code"]),
            ]
        else:
            attributes.append(("addressId", parcel.point_id))
        attributes += [
            ("currency", "EUR"),
            ("value", f"{parcel.value_cents / 100:.2f}"),
            ("weight", f"{parcel.weight_g / 1000:.3f}"),
        ]
        if settings.PACKETA_ESHOP:
            # The sender label is required only when the account has several senders.
            attributes.append(("eshop", settings.PACKETA_ESHOP))
        attributes += [
            (
                "size",
                [
                    ("length", parcel.length_cm * 10),
                    ("width", parcel.width_cm * 10),
                    ("height", parcel.height_cm * 10),
                ],
            ),
        ]
        result = _call("createPacket", [("packetAttributes", attributes)])
        packet_id = result.findtext("id") or ""
        if not packet_id:
            raise CarrierUnavailable("Packeta createPacket: no packet ID")
        registered = Registered(
            carrier_shipment_id=packet_id,
            tracking_number=result.findtext("barcode") or f"Z{packet_id}",
            drop_off_code=result.findtext("barcodeText") or "",
        )
        try:
            registered.label_pdf = self.label(packet_id)
        except (CarrierUnavailable, CarrierRejected) as error:
            registered.detail = f"Label pending: {error}"[:300]
        return registered

    def lookup(self, parcel: ParcelRequest) -> Registered | None:
        # No documented Packeta method finds a packet by its order number.
        return None

    def label(self, packet_id: str) -> bytes:
        result = _call(
            "packetLabelPdf", [("packetId", packet_id), ("format", "A6 on A6"), ("offset", 0)]
        )
        try:
            return base64.b64decode(result.text or "", validate=True)
        except ValueError:
            raise CarrierUnavailable("Packeta packetLabelPdf: invalid PDF") from None

    def cancel(self, packet_id: str) -> None:
        # Allowed until the packet enters the Packeta network; refused afterwards.
        _call("cancelPacket", [("packetId", packet_id)])

    def check_access(self) -> str:
        """Prove the API password without touching a packet: an unknown ID is refused."""
        try:
            _call("packetStatus", [("packetId", "1")])
        except CarrierRejected as error:
            if "IncorrectApiPassword" in str(error):
                raise
            return "API password accepted"
        return "API password accepted"

    def track(self, packet_id: str, tracking_number: str) -> Tracking:
        result = _call("packetStatus", [("packetId", packet_id)])
        code = result.findtext("statusCode") or ""
        text = result.findtext("statusText") or result.findtext("codeText") or ""
        return Tracking(
            code=code, text=text, handed_over=bool(code) and code not in NOT_HANDED_OVER
        )
