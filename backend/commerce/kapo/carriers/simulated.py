"""Labeled test adapter for the isolated test profile. It never contacts a carrier.

It keeps carrier-side parcels in its own table, so an injected lost response behaves like
a real timeout: the parcel exists, the caller does not know, and a lookup finds it.
"""

import hashlib

from django.db import IntegrityError, transaction
from django.db.models import F

from ..models import SimulatedFault, SimulatedParcel
from . import CarrierRejected, CarrierUnavailable, ParcelRequest, Registered, Tracking

PREFIX = {"packeta": "Z", "gls": "9"}


def test_label(carrier: str, reference: str, tracking: str, recipient: str) -> bytes:
    lines = [
        "KAPO TEST LABEL - SIMULATED CARRIER RESPONSE",
        "NOT VALID FOR SHIPPING",
        f"Carrier: {carrier.upper()} (test adapter)",
        f"Shipment: {tracking}",
        f"Reference: {reference}",
        f"Recipient: {recipient}",
    ]
    text = (
        "BT /F1 12 Tf 40 380 Td 16 TL "
        + " ".join(
            "(" + line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ") '"
            for line in lines
        )
        + " ET"
    )
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 420 420] "
        "/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(text)} >>\nstream\n{text}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return out


def _take_fault(kind: str) -> bool:
    with transaction.atomic():
        fault = (
            SimulatedFault.objects.select_for_update().filter(kind=kind, remaining__gt=0).first()
        )
        if fault is None:
            return False
        SimulatedFault.objects.filter(pk=fault.pk).update(remaining=F("remaining") - 1)
        return True


class SimulatedCarrier:
    def __init__(self, carrier: str) -> None:
        self.name = carrier

    def _registered(self, row: SimulatedParcel, parcel: ParcelRequest) -> Registered:
        tracking = f"Z{row.parcel_id}" if self.name == "packeta" else row.parcel_id
        name = f"{parcel.recipient.get('first_name', '')} {parcel.recipient.get('last_name', '')}"
        return Registered(
            carrier_shipment_id=row.parcel_id,
            tracking_number=tracking,
            drop_off_code=(
                f"Z {row.parcel_id[:3]} {row.parcel_id[3:7]} {row.parcel_id[7:]}"
                if self.name == "packeta"
                else ""
            ),
            label_pdf=test_label(self.name, parcel.reference, tracking, name.strip()),
            detail="Simulated carrier response (test profile)",
        )

    def create(self, parcel: ParcelRequest) -> Registered:
        if parcel.recipient.get("last_name", "").upper() == "REJECT":
            raise CarrierRejected("Simulated carrier rejected the recipient (test profile)")
        digest = hashlib.sha256(f"{self.name}:{parcel.reference}".encode()).hexdigest()
        number = str(int(digest, 16) % 10**10).zfill(10)
        try:
            with transaction.atomic():
                row, _ = SimulatedParcel.objects.get_or_create(
                    carrier=self.name,
                    reference=parcel.reference,
                    defaults={"parcel_id": number},
                )
        except IntegrityError:
            row = SimulatedParcel.objects.get(carrier=self.name, reference=parcel.reference)
        if _take_fault("timeout_after_create"):
            # The parcel exists at the "carrier", but the response is lost.
            raise CarrierUnavailable("Simulated timeout after the carrier created the parcel")
        return self._registered(row, parcel)

    def lookup(self, parcel: ParcelRequest) -> Registered | None:
        row = SimulatedParcel.objects.filter(carrier=self.name, reference=parcel.reference).first()
        return self._registered(row, parcel) if row else None

    def label(self, parcel_id: str) -> bytes:
        row = SimulatedParcel.objects.filter(carrier=self.name, parcel_id=parcel_id).first()
        if row is None:
            raise CarrierRejected("Unknown simulated parcel")
        return test_label(self.name, row.reference, parcel_id, "")

    def cancel(self, parcel_id: str) -> None:
        if not SimulatedParcel.objects.filter(carrier=self.name, parcel_id=parcel_id).exists():
            raise CarrierRejected("Unknown simulated parcel")

    def check_access(self) -> str:
        return "Simulated carrier (test profile)"

    def track(self, parcel_id: str, tracking_number: str) -> Tracking:
        # The test carrier confirms receipt only after the seller reports the handover.
        return Tracking(code="sim", text="Simulated status", handed_over=False)
