"""SMTP delivery: the local Mailpit sink or a real relay such as Gmail.

SMTP acceptance never claims recipient delivery. Errors keep only a code:
no server reply, credential or link ever reaches a log or the database.
"""

import json
import os
import smtplib
import ssl
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import parseaddr
from html import escape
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
        Kind.ORDER: ("Aktualizácia objednávky", "Vaša objednávka bola aktualizovaná."),
        Kind.SAVED_MATCH: (
            "Nová zhoda vyhľadávania",
            "Našli sme inzerát podľa uloženého vyhľadávania.",
        ),
    },
    Locale.EN: {
        Kind.ORDER: ("Order update", "Your order has been updated."),
        Kind.SAVED_MATCH: ("New saved search match", "A listing matched your saved search."),
    },
}

# Exact KAPO interface tokens (frontend/src/styles/tokens.css, dark theme): --bg #090909,
# --panel #171613, --divider #302c26, --ink #f4efe8, --muted #a9a198, and the --accent
# #ca9b69 / --accent-ink #171613 pair of the "Predať predmet" button. A dark design
# declared as such keeps clients' automatic dark modes from inverting it into mud.
ACCOUNT_HTML = """<!DOCTYPE html>
<html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark"><meta name="supported-color-schemes" content="dark">
<style>:root{{color-scheme:dark;supported-color-schemes:dark;}}</style>
<title>{subject}</title></head>
<body bgcolor="#090909" style="margin:0;padding:0;background:#090909;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" bgcolor="#090909"
 style="background:#090909;">
<tr><td align="center" style="padding:24px 12px;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" bgcolor="#171613"
 style="max-width:520px;background:#171613;border:1px solid #302c26;border-radius:16px;
 font-family:Inter,'Segoe UI',Arial,sans-serif;color:#f4efe8;">
<tr><td style="padding:22px 28px;border-bottom:1px solid #302c26;">
<span style="font-size:30px;line-height:1.2;font-weight:600;color:#f4efe8;">kapo<span
 style="color:#ca9b69;">.</span></span></td></tr>
<tr><td style="padding:28px 28px 8px;">
<h1 style="margin:0 0 12px;font-size:24px;line-height:1.3;font-weight:600;color:#f4efe8;">
{heading}</h1>
<p style="margin:0 0 24px;font-size:16px;line-height:1.5;color:#f4efe8;">{body}</p>
<table role="presentation" cellpadding="0" cellspacing="0"><tr>
<td bgcolor="#ca9b69" style="border-radius:8px;background:#ca9b69;">
<a href="{link}" style="display:inline-block;padding:14px 24px;font-size:16px;font-weight:600;
 color:#171613;text-decoration:none;border-radius:8px;">{button}</a></td></tr></table>
<p style="margin:20px 0 0;font-size:14px;line-height:1.5;color:#a9a198;">{expiry}</p>
<p style="margin:16px 0 4px;font-size:14px;line-height:1.5;color:#a9a198;">{fallback}</p>
<p style="margin:0;font-size:13px;line-height:1.5;word-break:break-all;">
<a href="{link}" style="color:#ca9b69;text-decoration:underline;">{link}</a></p></td></tr>
<tr><td style="padding:20px 28px 28px;">
<p style="margin:0;padding-top:16px;border-top:1px solid #302c26;font-size:13px;line-height:1.5;
 color:#a9a198;">{ignore}</p></td></tr>
</table></td></tr></table></body></html>
"""


def account_message(kind: str, locale: str, link: str) -> tuple[str, str, str]:
    """Subject, plain text and HTML of a verification or recovery email."""
    copy = ACCOUNT_COPY[Locale(locale)][Kind(kind)]
    text = (
        f"{copy['heading']}\n\n{copy['body']}\n\n{copy['button']}:\n{link}\n\n"
        f"{copy['expiry']}\n\n{copy['ignore']}\n\nKAPO\n"
    )
    html = ACCOUNT_HTML.format(
        lang=locale, link=escape(link), **{key: escape(value) for key, value in copy.items()}
    )
    return copy["subject"], text, html


class SmtpProvider:
    def __init__(
        self,
        *,
        host: str,
        port: int,
        sender: str,
        security: str = "none",
        username: str = "",
        password: str = "",
        timeout: float = 15,
    ) -> None:
        if security not in {"none", "starttls", "ssl"}:
            raise ValueError("Unsupported SMTP security mode")
        self.host, self.port, self.security = host, port, security
        self.username, self._password = username, password
        self.sender, self.timeout = sender, timeout

    @classmethod
    def from_environment(cls, env=os.environ) -> "SmtpProvider":
        """Live relay; defaults are Gmail's: smtp.gmail.com, port 587, STARTTLS."""
        tls, implicit = env.get("SMTP_USE_TLS", "true"), env.get("SMTP_USE_SSL", "false")
        security = "ssl" if implicit == "true" else "starttls" if tls == "true" else "none"
        username, password = env.get("SMTP_USERNAME", ""), env.get("SMTP_PASSWORD", "")
        if security == "none" or not username or not password:
            raise ValueError("Live email requires SMTP credentials and TLS")
        name, address = parseaddr(env.get("DEFAULT_FROM_EMAIL", ""))
        return cls(
            host=env.get("SMTP_HOST") or "smtp.gmail.com",
            port=int(env.get("SMTP_PORT") or 587),
            security=security,
            username=username,
            password=password,
            sender=str(Address(name or "KAPO", addr_spec=address or username)),
        )

    def _connect(self) -> smtplib.SMTP:
        if self.security == "ssl":
            context = ssl.create_default_context()
            return smtplib.SMTP_SSL(self.host, self.port, timeout=self.timeout, context=context)
        return smtplib.SMTP(self.host, self.port, timeout=self.timeout)

    def submit(
        self,
        notification_id: UUID,
        message_id: str,
        locale: str,
        recipient: str,
        template: str,
        payload: Payload,
    ) -> Result:
        link = payload.get("link")
        message = EmailMessage()
        if template in ACCOUNT_COPY[Locale(locale)] and isinstance(link, str):
            subject, text, html = account_message(template, locale, link)
            message.set_content(text)
            message.add_alternative(html, subtype="html")
        else:
            subject, body = COPY[Locale(locale)][Kind(template)]
            message.set_content(f"{body}\n\n{link}" if isinstance(link, str) else body)
        message["Subject"] = subject
        message["From"] = self.sender
        message["To"] = recipient
        message["Message-ID"] = message_id

        def failed(code: str, retryable: bool) -> Result:
            return ProviderResult(
                Outcome.FAILED, timezone.now(), error_code=code, retryable=retryable
            )

        try:
            client = self._connect()
        except OSError:
            return failed("CONNECT_FAILED", True)
        try:
            # Nothing has been submitted yet, so every failure here is safe to retry,
            # except credentials the relay rejected outright.
            try:
                if self.security == "starttls":
                    client.starttls(context=ssl.create_default_context())
                if self.username:
                    client.login(self.username, self._password)
            except smtplib.SMTPAuthenticationError as error:
                return failed("AUTH_FAILED", 400 <= error.smtp_code < 500)
            except smtplib.SMTPResponseException as error:
                return failed("SESSION_REJECTED", 400 <= error.smtp_code < 500)
            except OSError:
                return failed("SESSION_FAILED", True)
            try:
                client.send_message(message)
            except smtplib.SMTPRecipientsRefused as error:
                temporary = all(400 <= status < 500 for status, _ in error.recipients.values())
                return failed("RECIPIENT_REJECTED", temporary)
            except smtplib.SMTPResponseException as error:
                return failed("SMTP_REJECTED", 400 <= error.smtp_code < 500)
            except OSError:
                return ProviderResult(
                    Outcome.UNKNOWN, timezone.now(), error_code="SUBMISSION_UNKNOWN"
                )
        finally:
            client.close()
        return ProviderResult(Outcome.SUCCEEDED, timezone.now(), reference=message_id)

    def lookup_submission(self, message_id: str) -> Result:
        # SMTP cannot attest that a message ID was never accepted.
        return ProviderResult(Outcome.UNKNOWN, timezone.now(), error_code="LOOKUP_UNAVAILABLE")


class MailpitProvider(SmtpProvider):
    """Test transport: an isolated local sink that needs no credentials."""

    def __init__(self, *, host: str, mode: str, port: int = 1025) -> None:
        if mode not in {"local", "test"} or host not in {"mailpit", "localhost", "127.0.0.1"}:
            raise ValueError("Mailpit delivery requires an isolated local or test sink")
        if port != 1025 and not (mode == "test" and host == "127.0.0.1" and port == 11025):
            raise ValueError("Mailpit must use the local submission port")
        super().__init__(host=host, port=port, sender="KAPO local <no-reply@kapo.invalid>")


def account_provider(env=os.environ) -> SmtpProvider:
    """The live relay only when explicitly enabled; otherwise the local sink."""
    if env.get("LIVE_EMAIL_ENABLED") == "true":
        return SmtpProvider.from_environment(env)
    return MailpitProvider(host="mailpit", mode=env.get("APP_ENV", ""))
