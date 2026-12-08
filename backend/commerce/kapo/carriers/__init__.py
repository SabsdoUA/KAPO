"""Normalized carrier interface: register, look up, label and track one parcel.

Every adapter sends the shipment's stable operation key as the carrier reference, so a
retry after an unknown outcome can first look for the parcel the previous attempt may
have created.
"""

from dataclasses import dataclass, field


class CarrierRejected(Exception):
    """The carrier answered and refused the parcel; retrying unchanged will not help."""


class CarrierUnavailable(Exception):
    """No usable answer: timeout, network error or malformed response. Outcome unknown."""


@dataclass
class Registered:
    carrier_shipment_id: str
    tracking_number: str
    drop_off_code: str = ""
    label_pdf: bytes | None = None
    detail: str = ""


@dataclass
class Tracking:
    code: str
    text: str
    handed_over: bool
    raw: dict = field(default_factory=dict)


@dataclass
class ParcelRequest:
    reference: str
    service: str
    weight_g: int
    length_cm: int
    width_cm: int
    height_cm: int
    value_cents: int
    recipient: dict
    point_id: str
    sender: dict
    content: str


def adapter(carrier: str, *, simulated: bool):
    if simulated:
        from .simulated import SimulatedCarrier

        return SimulatedCarrier(carrier)
    if carrier == "packeta":
        from .packeta import Packeta

        return Packeta()
    if carrier == "gls":
        from .gls import Gls

        return Gls()
    raise ValueError("Unknown carrier")
