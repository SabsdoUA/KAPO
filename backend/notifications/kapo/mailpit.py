"""Local SMTP adapter. SMTP acceptance never claims recipient delivery."""

import json
import smtplib
from email.message import EmailMessage
from importlib.resources import files
from uuid import UUID

from django.utils import timezone
from kapo_support.adapters import Outcome, Payload, ProviderResult, Result

from .models import Kind, Locale

ACCOUNT_COPY = json.loads(
    files(__package__).joinpath("templates/accounts.json").read_text(encoding="utf-8")
)
COPY = {
    Locale.SK: {
        **ACCOUNT_COPY["sk"],
        Kind.ORDER: ("Aktualizácia objednávky", "Vaša objednávka bola aktualizovaná."),
        Kind.SAVED_MATCH: (
            "Nová zhoda vyhľadávania",
            "Našli sme inzerát podľa uloženého vyhľadávania.",
        ),
    },
    Locale.EN: {
        **ACCOUNT_COPY["en"],
        Kind.ORDER: ("Order update", "Your order has been updated."),
        Kind.SAVED_MATCH: ("New saved search match", "A listing matched your saved search."),
    },
}


class MailpitProvider:
    def __init__(self, *, host: str, mode: str, port: int = 1025) -> None:
        if mode not in {"local", "test"} or host not in {"mailpit", "localhost", "127.0.0.1"}:
            raise ValueError("Mailpit delivery requires an isolated local or test sink")
        if port != 1025 and not (mode == "test" and host == "127.0.0.1" and port == 11025):
            raise ValueError("Mailpit must use the local submission port")
        self.host = host
        self.port = port

    def submit(
        self,
        notification_id: UUID,
        message_id: str,
        locale: str,
        recipient: str,
        template: str,
        payload: Payload,
    ) -> Result:
        subject, body = COPY[Locale(locale)][Kind(template)]
        link = payload.get("link")
        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = "KAPO local <no-reply@kapo.invalid>"
        message["To"] = recipient
        message["Message-ID"] = message_id
        message.set_content(f"{body}\n\n{link}" if isinstance(link, str) else body)
        try:
            client = smtplib.SMTP(self.host, self.port, timeout=5)
        except OSError:
            return ProviderResult(
                Outcome.FAILED, timezone.now(), error_code="CONNECT_FAILED", retryable=True
            )
        try:
            client.send_message(message)
        except smtplib.SMTPRecipientsRefused as error:
            temporary = all(400 <= status < 500 for status, _ in error.recipients.values())
            return ProviderResult(
                Outcome.FAILED, timezone.now(), error_code="RECIPIENT_REJECTED", retryable=temporary
            )
        except smtplib.SMTPResponseException as error:
            return ProviderResult(
                Outcome.FAILED,
                timezone.now(),
                error_code="SMTP_REJECTED",
                retryable=400 <= error.smtp_code < 500,
            )
        except OSError:
            return ProviderResult(Outcome.UNKNOWN, timezone.now(), error_code="SUBMISSION_UNKNOWN")
        finally:
            client.close()
        return ProviderResult(Outcome.SUCCEEDED, timezone.now(), reference=message_id)

    def lookup_submission(self, message_id: str) -> Result:
        # SMTP cannot attest that a message ID was never accepted.
        return ProviderResult(Outcome.UNKNOWN, timezone.now(), error_code="LOOKUP_UNAVAILABLE")
