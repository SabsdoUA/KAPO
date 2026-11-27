"""Move Identity-owned delivery intents into the Notifications queue."""

import json
from http.client import HTTPConnection, HTTPException
from uuid import UUID

from django.core.exceptions import ValidationError
from kapo_support.adapters import Payload
from kapo_support.auth import sign_context

from .email import ContextUnavailable, queue_notice
from .models import Kind, Notification

ACCOUNT_KINDS = (Kind.VERIFICATION, Kind.RECOVERY)
PATH = "/internal/v1/identity/account-mail"


class AccountMailSource:
    def __init__(self, key: str, host: str = "identity", port: int = 8000):
        self.key = key
        self.host = host
        self.port = port

    def _request(self, method: str, path: str, empty_status: int) -> dict | None:
        connection = HTTPConnection(self.host, self.port, timeout=3)
        try:
            token = sign_context(key=self.key, issuer="notifications", audience="identity")
            connection.request(method, f"{PATH}/{path}", headers={"X-Kapo-Context": token})
            response = connection.getresponse()
            if response.status == empty_status:
                return None
            if response.status == 200 and method == "GET":
                payload = json.loads(response.read(4097))
                if isinstance(payload, dict):
                    return payload
        except (OSError, HTTPException, ValueError):
            pass
        finally:
            connection.close()
        raise ContextUnavailable("Identity account email source is unavailable")

    def ingest_one(self) -> bool:
        payload = self._request("GET", "next", 204)
        if payload is None:
            return False
        try:
            mail_id = UUID(payload["id"])
            kind = Kind(payload["kind"])
            if kind not in ACCOUNT_KINDS:
                raise ValueError
            queue_notice(
                user_id=UUID(payload["user_id"]),
                kind=kind,
                subject_ref=mail_id,
                identity=mail_id,
                recipient=payload["recipient"],
                locale=payload["locale"],
            )
        except (KeyError, ValueError, TypeError, AttributeError, ValidationError):
            raise ContextUnavailable("Invalid Identity account email intent") from None
        self._request("POST", f"{mail_id}/ack", 204)
        return True

    def context_for(self, notice: Notification) -> Payload | None:
        payload = self._request("GET", f"{notice.subject_ref}/context", 410)
        if payload is None:
            return None
        if not isinstance(payload.get("link"), str) or not payload["link"]:
            raise ContextUnavailable("Invalid Identity account email context")
        return {"link": payload["link"]}
