"""GLS Slovakia MyGLS REST/JSON adapter (MyGLS API for system integration, 2026 edition).

Base URLs: https://api.mygls.sk (production) and https://api.test.mygls.sk (testing and
development), {base}/ParcelService.svc/json/{method}. Every request carries Username,
the SHA-512 digest of the password as a byte array and the client number. The parcel's
ClientReference is the shipment's stable operation key, so GetParcelList can find a
parcel that a timed-out PrintLabels call created before a retry creates another.
"""

import base64
import hashlib
import json
import urllib.error
import urllib.request
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from . import CarrierRejected, CarrierUnavailable, ParcelRequest, Registered, Tracking

# GLS status 51: data entered, parcel not yet handed over. Status 1: handed over to GLS.
NOT_HANDED_OVER = {"51", "52"}


def _date(moment) -> str:
    return f"/Date({int(moment.timestamp() * 1000)})/"


def _bytes(value) -> bytes | None:
    if isinstance(value, list):
        return bytes(value)
    if isinstance(value, str) and value:
        return base64.b64decode(value)
    return None


def _auth() -> dict:
    return {
        "Username": settings.GLS_USERNAME,
        "Password": list(hashlib.sha512(settings.GLS_PASSWORD.encode()).digest()),
        "ClientNumberList": [int(settings.GLS_CLIENT_NUMBER)],
        "WebshopEngine": "KAPO",
    }


def _call(method: str, payload: dict) -> dict:
    url = f"{settings.GLS_API_URL.rstrip('/')}/ParcelService.svc/json/{method}"
    request = urllib.request.Request(
        url,
        data=json.dumps({**_auth(), **payload}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=settings.CARRIER_TIMEOUT_SECONDS) as reply:
            body = json.loads(reply.read(20 * 1024 * 1024))
    except urllib.error.HTTPError as error:
        if error.code in {400, 401, 403}:
            raise CarrierRejected(f"GLS {method}: HTTP {error.code}") from None
        raise CarrierUnavailable(f"GLS {method}: HTTP {error.code}") from None
    except (OSError, urllib.error.URLError, ValueError, TimeoutError) as error:
        raise CarrierUnavailable(f"GLS {method}: {type(error).__name__}") from None
    if not isinstance(body, dict):
        raise CarrierUnavailable(f"GLS {method}: malformed response")
    return body


def _errors(body: dict, name: str) -> list[dict]:
    return [error for error in body.get(name) or [] if isinstance(error, dict)]


def _address(person: dict, *, name: str) -> dict:
    return {
        "Name": name,
        "Street": person["street"],
        "HouseNumber": person["house_number"],
        "City": person["city"],
        "ZipCode": person["postal_code"].replace(" ", ""),
        "CountryIsoCode": "SK",
        "ContactName": name,
        "ContactPhone": person.get("phone", ""),
        "ContactEmail": person.get("email", ""),
    }


class Gls:
    name = "gls"

    def _parcel(self, parcel: ParcelRequest) -> dict:
        recipient = parcel.recipient
        full_name = f"{recipient['first_name']} {recipient['last_name']}"
        sender = parcel.sender
        services = []
        if parcel.service in {"pickup_point", "locker"}:
            point = parcel.recipient.get("point_address") or {}
            delivery = {
                "Name": full_name,
                "Street": point.get("street", "-"),
                "City": point.get("city", "-"),
                "ZipCode": point.get("zip", "00000").replace(" ", ""),
                "CountryIsoCode": "SK",
                "ContactName": full_name,
                "ContactPhone": recipient["phone"],
                "ContactEmail": recipient["email"],
            }
            services.append({"Code": "PSD", "PSDParameter": {"StringValue": parcel.point_id}})
        else:
            delivery = _address(recipient, name=full_name)
        return {
            "ClientNumber": int(settings.GLS_CLIENT_NUMBER),
            "ClientReference": parcel.reference,
            "Count": 1,
            "Content": parcel.content[:40],
            "PickupDate": _date(timezone.now()),
            "PickupAddress": _address(sender, name=sender["name"]),
            "DeliveryAddress": delivery,
            "ServiceList": services,
        }

    def create(self, parcel: ParcelRequest) -> Registered:
        body = _call(
            "PrintLabels",
            {
                "ParcelList": [self._parcel(parcel)],
                "TypeOfPrinter": "A4_2x2",
                "PrintPosition": 1,
                "ShowPrintDialog": False,
            },
        )
        errors = _errors(body, "PrintLabelsErrorList")
        if errors:
            text = "; ".join(
                f"{e.get('ErrorCode')}: {e.get('ErrorDescription', '')}" for e in errors
            )
            if any(e.get("ErrorCode") in {31, 1000, 1001} for e in errors):
                raise CarrierUnavailable(f"GLS PrintLabels: {text}"[:300])
            raise CarrierRejected(f"GLS PrintLabels: {text}"[:300])
        info = [row for row in body.get("PrintLabelsInfoList") or [] if isinstance(row, dict)]
        if not info:
            raise CarrierUnavailable("GLS PrintLabels: no parcel information")
        row = info[0]
        return Registered(
            carrier_shipment_id=str(row.get("ParcelId", "")),
            tracking_number=str(row.get("ParcelNumber", "")),
            drop_off_code=str(row.get("PIN") or ""),
            label_pdf=_bytes(body.get("Labels")),
        )

    def lookup(self, parcel: ParcelRequest) -> Registered | None:
        now = timezone.now()
        body = _call(
            "GetParcelList",
            {"PrintDateFrom": _date(now - timedelta(days=3)), "PrintDateTo": _date(now)},
        )
        for row in body.get("PrintDataInfoList") or []:
            if isinstance(row, dict) and row.get("ClientReference") == parcel.reference:
                parcel_id = str(row.get("ParcelId", ""))
                registered = Registered(
                    carrier_shipment_id=parcel_id,
                    tracking_number=str(
                        row.get("ParcelNumberWithCheckdigit") or row.get("ParcelNumber") or ""
                    ),
                )
                try:
                    registered.label_pdf = self.label(parcel_id)
                except (CarrierUnavailable, CarrierRejected) as error:
                    registered.detail = f"Label pending: {error}"[:300]
                return registered
        return None

    def label(self, parcel_id: str) -> bytes:
        body = _call(
            "GetPrintedLabels",
            {"ParcelIdList": [int(parcel_id)], "TypeOfPrinter": "A4_2x2", "PrintPosition": 1},
        )
        label = _bytes(body.get("Labels"))
        if not label:
            raise CarrierUnavailable("GLS GetPrintedLabels: no label")
        return label

    def cancel(self, parcel_id: str) -> None:
        # GLS deletes parcel data until the courier collects the parcel.
        body = _call("DeleteLabels", {"ParcelIdList": [int(parcel_id)]})
        errors = _errors(body, "DeleteLabelsErrorList")
        if errors:
            text = "; ".join(
                f"{e.get('ErrorCode')}: {e.get('ErrorDescription', '')}" for e in errors
            )
            raise CarrierRejected(f"GLS DeleteLabels: {text}"[:300])

    def check_access(self) -> str:
        """Prove the account with a read-only parcel list query; nothing is created."""
        now = timezone.now()
        body = _call(
            "GetParcelList",
            {"PrintDateFrom": _date(now - timedelta(days=1)), "PrintDateTo": _date(now)},
        )
        errors = _errors(body, "GetParcelListErrors")
        if errors:
            text = "; ".join(
                f"{e.get('ErrorCode')}: {e.get('ErrorDescription', '')}" for e in errors
            )
            raise CarrierRejected(f"GLS GetParcelList: {text}"[:300])
        return "Account accepted"

    def track(self, parcel_id: str, tracking_number: str) -> Tracking:
        body = _call(
            "GetParcelStatuses",
            {"ParcelNumber": int(tracking_number), "ReturnPOD": False, "LanguageIsoCode": "SK"},
        )
        statuses = [row for row in body.get("ParcelStatusList") or [] if isinstance(row, dict)]
        if not statuses:
            return Tracking(code="", text="", handed_over=False)
        latest = statuses[0]
        codes = {str(row.get("StatusCode", "")) for row in statuses}
        return Tracking(
            code=str(latest.get("StatusCode", "")),
            text=str(latest.get("StatusDescription", "")),
            handed_over=bool(codes - NOT_HANDED_OVER - {""}),
        )
