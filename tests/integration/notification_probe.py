"""Isolated integration probe for delivery state and local SMTP acceptance."""

import sys
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

import django
from django.conf import settings
from django.core.management import call_command
from django.db import connection
from django.test import override_settings
from django.utils import timezone
from kapo_support.adapters import Outcome, ProviderResult


def main():
    settings.configure(
        SECRET_KEY="isolated-notification-test-only",
        INSTALLED_APPS=["kapo_support", "kapo"],
        DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
        DEFAULT_AUTO_FIELD="django.db.models.BigAutoField",
        USE_TZ=True,
    )
    django.setup()
    call_command("migrate", verbosity=0)
    call_command("makemigrations", "kapo", check=True, dry_run=True, verbosity=0)

    from kapo.account_mail import ACCOUNT_KINDS, AccountMailSource
    from kapo.email import (
        ContextUnavailable,
        mark_interrupted,
        process_one,
        queue_notice,
        reconcile,
    )
    from kapo.mailpit import MailpitProvider
    from kapo.models import DeliveryAttempt, EmailDelivery, Kind, State

    owner, subject, operation = uuid4(), uuid4(), uuid4()

    def queue(kind, identity, locale="sk"):
        return queue_notice(
            user_id=owner,
            kind=kind,
            subject_ref=subject,
            identity=identity,
            recipient="notification-test@kapo.invalid",
            locale=locale,
        )

    def context(_notice):
        return {"link": "https://kapo.invalid/fixture"}

    notice = queue(Kind.VERIFICATION, operation)
    assert queue(Kind.VERIFICATION, operation).pk == notice.pk
    job = EmailDelivery.objects.get(notification=notice)
    if "--mailpit" in sys.argv:
        assert process_one(MailpitProvider(host="127.0.0.1", port=11025, mode="test"), context)
        job.refresh_from_db()
        assert job.state == State.ACCEPTED
        assert job.provider_ref == job.stable_message_id
        print("notification delivery passed")
        return

    class Provider:
        def __init__(self):
            self.result = ProviderResult(Outcome.UNKNOWN, timezone.now())
            self.messages = []

        def submit(self, notification_id, message_id, locale, recipient, template, payload):
            assert not connection.in_atomic_block
            assert DeliveryAttempt.objects.filter(
                delivery__notification_id=notification_id,
                outcome=State.SENDING,
            ).exists()
            self.messages.append((message_id, locale, template))
            return self.result

        def lookup_submission(self, message_id):
            assert message_id == job.stable_message_id
            return self.result

    provider = Provider()
    assert process_one(provider, context)
    job.refresh_from_db()
    assert job.state == State.UNKNOWN
    assert not process_one(provider, context)
    assert not reconcile(job.pk, provider)
    provider.result = ProviderResult(Outcome.SUCCEEDED, timezone.now(), reference="receipt")
    assert reconcile(job.pk, provider)
    job.refresh_from_db()
    assert job.state == State.ACCEPTED
    assert provider.messages == [(job.stable_message_id, "sk", "verification")]
    provider.result = ProviderResult(Outcome.SUCCEEDED, timezone.now(), value={"delivered": True})
    assert reconcile(job.pk, provider)
    job.refresh_from_db()
    assert job.state == State.DELIVERED

    match = queue(Kind.SAVED_MATCH, uuid4())
    assert queue(Kind.SAVED_MATCH, uuid4()).pk == match.pk
    assert process_one(provider, context)
    assert EmailDelivery.objects.get(notification=match).state == State.SUPPRESSED
    assert len(provider.messages) == 1

    recovery = queue(Kind.RECOVERY, uuid4(), "en")
    retry = EmailDelivery.objects.get(notification=recovery)
    provider.result = ProviderResult(Outcome.FAILED, timezone.now(), retryable=True)
    assert process_one(provider, context)
    retry.refresh_from_db()
    assert retry.state == State.QUEUED
    assert not process_one(provider, context)
    EmailDelivery.objects.filter(pk=retry.pk).update(available_at=timezone.now())
    provider.result = ProviderResult(Outcome.SUCCEEDED, timezone.now())
    assert process_one(provider, context)
    assert provider.messages[-2:] == [(retry.stable_message_id, "en", "recovery")] * 2
    assert DeliveryAttempt.objects.filter(delivery=retry).count() == 2

    interrupted = queue(Kind.ORDER, uuid4())

    def lost_context(_notice):
        raise RuntimeError("Simulated worker failure")

    try:
        process_one(provider, lost_context)
    except RuntimeError:
        pass
    else:
        raise AssertionError("Expected interrupted attempt")
    assert mark_interrupted(timedelta(0)) == 1
    assert EmailDelivery.objects.get(notification=interrupted).state == State.UNKNOWN

    mail_id = uuid4()
    source = AccountMailSource("fixture-key-for-notifications-to-identity")
    intent = {
        "id": str(mail_id),
        "user_id": str(owner),
        "kind": "verification",
        "recipient": "notification-test@kapo.invalid",
        "locale": "en",
    }
    with patch.object(
        source,
        "_request",
        side_effect=[
            intent,
            ContextUnavailable(),
            intent,
            None,
        ],
    ):
        try:
            source.ingest_one()
        except ContextUnavailable:
            pass
        else:
            raise AssertionError("Expected lost acknowledgment")
        assert source.ingest_one()
    handoff = EmailDelivery.objects.get(notification__subject_ref=mail_id)
    submissions = len(provider.messages)
    with patch.object(source, "_request", side_effect=ContextUnavailable):
        assert process_one(provider, source.context_for, kinds=ACCOUNT_KINDS)
    handoff.refresh_from_db()
    assert handoff.state == State.QUEUED
    EmailDelivery.objects.filter(pk=handoff.pk).update(available_at=timezone.now())
    with patch.object(source, "_request", return_value=None):
        assert process_one(provider, source.context_for, kinds=ACCOUNT_KINDS)
    handoff.refresh_from_db()
    assert handoff.state == State.SUPPRESSED
    assert len(provider.messages) == submissions
    verify_saved_match_delivery(provider)
    verify_chat_delivery()
    verify_delivery_preferences()
    verify_account_email()
    print("notification delivery passed")


@override_settings(
    AI_SEARCH_NOTIFICATIONS_KEY="fixture-notifications-to-search-key",
    IDENTITY_NOTIFICATIONS_KEY="fixture-notifications-to-identity-key",
    KAPO_PUBLIC_ORIGIN="https://kapo.invalid",
)
def verify_saved_match_delivery(provider):
    import json

    from kapo.email import process_one
    from kapo.matches import delivery_context, saved_matches
    from kapo.models import DeliveryAttempt, EmailDelivery, Kind, NotificationPreferences, State
    from kapo_support.http import ApiProblem

    actor = uuid4()
    initial_address = {"recipient": "saved-match@kapo.invalid", "locale": "en"}
    NotificationPreferences.objects.create(user_id=actor, saved_search_email_enabled=True)
    consumer = saved_matches(lambda *_: None)

    delivery = {"eligible": True, "email": False, "legacy": True, "kapo_sources": [str(uuid4())]}

    def queue():
        event_id, listing = uuid4(), uuid4()
        event = {
            "event_id": str(event_id),
            "type": "saved_search.matched",
            "producer": "AI/Search",
            "schema_version": 1,
            "aggregate_id": str(event_id),
            "aggregate_version": 1,
            "data": {
                "user_id": str(actor),
                "listing_id": str(listing),
                "listing_version": 1,
                "match_id": str(event_id),
            },
        }
        commits = []
        with (
            patch("kapo.matches._eligible", return_value=delivery),
            patch(
                "kapo.matches._recipient",
                return_value=initial_address,
            ),
        ):
            for _ in range(2):
                consumer.handle(
                    json.dumps(event).encode(),
                    source=("fixture", 0, 1),
                    commit=lambda: commits.append(True),
                )
        assert len(commits) == 2
        return EmailDelivery.objects.get(notification__subject_ref=listing)

    def process():
        assert process_one(provider, delivery_context, kinds=(Kind.SAVED_MATCH,))

    submissions = len(provider.messages)
    for recipient in (
        {"recipient": None, "locale": None},
        {"recipient": "new-address@kapo.invalid", "locale": "en"},
    ):
        job = queue()
        with (
            patch("kapo.matches._eligible", return_value=delivery),
            patch(
                "kapo.matches._recipient",
                return_value=recipient,
            ),
        ):
            process()
        job.refresh_from_db()
        assert job.state == State.SUPPRESSED
        assert len(provider.messages) == submissions

    job = queue()
    with (
        patch("kapo.matches._eligible", return_value=delivery),
        patch(
            "kapo.matches._recipient",
            side_effect=ApiProblem(503, "IDENTITY_UNAVAILABLE", "Try again later."),
        ),
    ):
        process()
    job.refresh_from_db()
    assert job.state == State.QUEUED
    assert DeliveryAttempt.objects.get(delivery=job).error_code == "SOURCE_UNAVAILABLE"
    assert len(provider.messages) == submissions
    EmailDelivery.objects.filter(pk=job.pk).update(available_at=timezone.now())
    with (
        patch("kapo.matches._eligible", return_value=delivery),
        patch(
            "kapo.matches._recipient",
            return_value=initial_address,
        ),
    ):
        process()
        assert not process_one(provider, delivery_context, kinds=(Kind.SAVED_MATCH,))
    job.refresh_from_db()
    assert job.state == State.ACCEPTED
    assert len(provider.messages) == submissions + 1
    assert provider.messages[-1][0] == job.stable_message_id

    job = queue()

    def opt_out(_actor):
        NotificationPreferences.objects.filter(user_id=actor).update(
            saved_search_email_enabled=False
        )
        return initial_address

    with (
        patch("kapo.matches._eligible", return_value=delivery),
        patch(
            "kapo.matches._recipient",
            side_effect=opt_out,
        ),
    ):
        process()
    job.refresh_from_db()
    assert job.state == State.SUPPRESSED
    assert len(provider.messages) == submissions + 1

    # An explicit email-only search does not inherit the legacy account switch.
    delivery = {"eligible": True, "email": True, "legacy": False, "kapo_sources": []}
    job = queue()
    assert not hasattr(job.notification, "chatdelivery")
    with (
        patch("kapo.matches._eligible", return_value=delivery),
        patch("kapo.matches._recipient", return_value=initial_address),
    ):
        process()
    job.refresh_from_db()
    assert job.state == State.ACCEPTED
    assert len(provider.messages) == submissions + 2


@override_settings(
    AI_SEARCH_NOTIFICATIONS_KEY="fixture-notifications-to-search-key",
    IDENTITY_NOTIFICATIONS_KEY="fixture-notifications-to-identity-key",
    MESSAGING_NOTIFICATIONS_KEY="fixture-notifications-to-messaging-key",
)
def verify_chat_delivery():
    """Each match reaches the KAPO chat once, only while it is still eligible."""
    import json

    from kapo.matches import deliver_chat_one, saved_matches
    from kapo.models import ChatDelivery, State
    from kapo_support.http import ApiProblem

    actor = uuid4()
    consumer = saved_matches(lambda *_: None)
    # Matches queued by the email scenario above are not part of this check.
    ChatDelivery.objects.update(state=State.SUPPRESSED)

    first_search, second_search = sorted(str(uuid4()) for _ in range(2))

    delivery = {
        "eligible": True,
        "email": False,
        "legacy": True,
        "kapo_sources": [first_search, second_search],
    }

    def match(listing, version=1):
        event_id = uuid4()
        event = {
            "event_id": str(event_id),
            "type": "saved_search.matched",
            "producer": "AI/Search",
            "schema_version": 1,
            "aggregate_id": str(event_id),
            "aggregate_version": 1,
            "data": {
                "user_id": str(actor),
                "listing_id": str(listing),
                "listing_version": version,
                "match_id": str(event_id),
                "source_searches": [
                    {"id": second_search, "version": 1},
                    {"id": first_search, "version": 3},
                ],
            },
        }
        with patch("kapo.matches._eligible", return_value=delivery):
            consumer.handle(json.dumps(event).encode(), source=("chat", 0, 1), commit=lambda: None)

    listing = uuid4()
    match(listing)
    match(listing, version=2)  # A second match for the same listing adds nothing.
    assert ChatDelivery.objects.filter(notification__subject_ref=listing).count() == 1
    posted = []
    with (
        patch("kapo.matches._eligible", return_value=delivery),
        patch("kapo.matches._post_chat", side_effect=lambda body: posted.append(body) or {}),
    ):
        assert deliver_chat_one()
        assert not deliver_chat_one()
    assert len(posted) == 1
    assert posted[0]["dedup_key"] == f"saved_match:{actor}:{listing}"
    assert posted[0]["kind"] == "saved_match" and posted[0]["user_id"] == str(actor)
    # The card names every saved search that found the listing, once.
    assert posted[0]["card"]["saved_search_ids"] == [first_search, second_search]
    job = ChatDelivery.objects.get(notification__subject_ref=listing)
    assert job.state == State.DELIVERED

    # A search paused or a listing sold before delivery suppresses the message.
    paused = uuid4()
    match(paused)
    with (
        patch("kapo.matches._eligible", return_value={**delivery, "eligible": False}),
        patch("kapo.matches._post_chat", side_effect=AssertionError),
    ):
        assert deliver_chat_one()
    assert ChatDelivery.objects.get(notification__subject_ref=paused).state == State.SUPPRESSED

    # Messaging outages are retried later without losing the match.
    later = uuid4()
    match(later)
    with (
        patch("kapo.matches._eligible", return_value=delivery),
        patch(
            "kapo.matches._post_chat",
            side_effect=ApiProblem(503, "MESSAGING_UNAVAILABLE", "Try again later."),
        ),
    ):
        assert not deliver_chat_one()
    job = ChatDelivery.objects.get(notification__subject_ref=later)
    assert job.state == State.QUEUED and job.last_error == "MESSAGING_UNAVAILABLE"
    assert job.available_at > timezone.now()
    ChatDelivery.objects.filter(pk=job.pk).update(available_at=timezone.now())
    with (
        patch("kapo.matches._eligible", return_value=delivery),
        patch("kapo.matches._post_chat", return_value={}),
    ):
        assert deliver_chat_one()
    job.refresh_from_db()
    assert job.state == State.DELIVERED and job.attempts == 2


@override_settings(
    AI_SEARCH_NOTIFICATIONS_KEY="fixture-notifications-to-search-key",
    IDENTITY_NOTIFICATIONS_KEY="fixture-notifications-to-identity-key",
    MESSAGING_NOTIFICATIONS_KEY="fixture-notifications-to-messaging-key",
    NOTIFICATIONS_GATEWAY_KEY="fixture-gateway-to-notifications-key",
    SECRET_KEY="isolated-notification-cursor-signing-key",
)
def verify_delivery_preferences():
    """Frequency holds both channels; the in-app switch stops the inbox and KAPO chat."""
    import json
    from datetime import UTC, datetime, time
    from types import SimpleNamespace

    from django.test import RequestFactory
    from kapo.api import notification_api
    from kapo.matches import deliver_chat_one, delivery_time, saved_matches
    from kapo.models import ChatDelivery, EmailDelivery, Notification, NotificationPreferences

    def due(frequency, *at, **schedule):
        row = NotificationPreferences(match_frequency=frequency, **schedule)
        return delivery_time(row, datetime(*at, tzinfo=UTC))

    assert due("instant", 2026, 12, 15, 6, 30) == datetime(2026, 12, 15, 6, 30, tzinfo=UTC)
    assert due("interval", 2026, 12, 15, 23, 30) == datetime(2026, 12, 16, 0, 0, tzinfo=UTC)
    quarter = {"match_interval_minutes": 15}
    assert due("interval", 2026, 12, 15, 6, 1, **quarter) == datetime(
        2026, 12, 15, 6, 15, tzinfo=UTC
    )
    assert due("interval", 2026, 12, 15, 6, 15, **quarter) == datetime(
        2026, 12, 15, 6, 30, tzinfo=UTC
    )
    evening = {"match_time": time(18, 30)}
    assert due("daily", 2026, 12, 15, 6, 0, **evening) == datetime(2026, 12, 15, 17, 30, tzinfo=UTC)
    # 8:00 in Bratislava is 7:00 UTC in winter and 6:00 UTC in summer.
    assert due("daily", 2026, 12, 15, 6, 59) == datetime(2026, 12, 15, 7, 0, tzinfo=UTC)
    assert due("daily", 2026, 12, 15, 7, 0) == datetime(2026, 12, 16, 7, 0, tzinfo=UTC)
    assert due("daily", 2026, 7, 1, 5, 0) == datetime(2026, 7, 1, 6, 0, tzinfo=UTC)
    assert due("daily", 2026, 3, 28, 12, 0) == datetime(2026, 3, 29, 6, 0, tzinfo=UTC)

    actor = uuid4()
    consumer = saved_matches(lambda *_: None)
    eligible = {"eligible": True, "email": True, "legacy": False, "kapo_sources": [str(uuid4())]}
    address = {"recipient": "frequency@kapo.invalid", "locale": "en"}

    def call(method="GET", data=None, version=None, preferences=True):
        headers = {} if version is None else {"If-Match": str(version)}
        request = RequestFactory().generic(
            method, "/", json.dumps(data or {}), content_type="application/json", headers=headers
        )
        with patch("kapo.api.caller", return_value=SimpleNamespace(actor=actor)):
            reply = notification_api(request, preferences=preferences)
        return reply.status_code, json.loads(reply.content)

    def match():
        event_id, listing = uuid4(), uuid4()
        event = {
            "event_id": str(event_id),
            "type": "saved_search.matched",
            "producer": "AI/Search",
            "schema_version": 1,
            "aggregate_id": str(event_id),
            "aggregate_version": 1,
            "data": {
                "user_id": str(actor),
                "listing_id": str(listing),
                "listing_version": 1,
                "match_id": str(event_id),
            },
        }
        with (
            patch("kapo.matches._eligible", return_value=eligible),
            patch("kapo.matches._recipient", return_value=address),
        ):
            consumer.handle(json.dumps(event).encode(), source=("pref", 0, 1), commit=lambda: None)
        return Notification.objects.get(subject_ref=listing)

    def inbox():
        return len(call(preferences=False)[1]["items"])

    defaults = {
        "saved_search_email_enabled": False,
        "match_frequency": "instant",
        "match_interval_minutes": 60,
        "match_time": "08:00",
        "in_app_enabled": True,
        "version": 0,
    }
    assert call() == (200, defaults)
    for invalid in (
        {},
        {"match_frequency": "hourly"},
        {"match_interval_minutes": 4},
        {"match_interval_minutes": 1441},
        {"match_interval_minutes": True},
        {"match_interval_minutes": 7.5},
        {"match_time": "24:00"},
        {"match_time": "8:00"},
        {"match_time": None},
        {"in_app_enabled": 1},
        {"version": 3},
    ):
        assert call("PATCH", invalid, 0)[0] == 422
    assert call("PATCH", {"match_frequency": "daily"}, 5)[0] == 412
    assert call("PATCH", {"match_frequency": "daily"}, 0) == (
        200,
        {**defaults, "match_frequency": "daily", "version": 1},
    )

    held = match()
    assert held.chatdelivery.available_at > timezone.now()
    assert EmailDelivery.objects.get(notification=held).available_at > timezone.now()
    assert inbox() == 0 and not deliver_chat_one()

    # A custom time also moves what is already waiting.
    assert call("PATCH", {"match_frequency": "interval", "match_interval_minutes": 5}, 1) == (
        200,
        {**defaults, "match_frequency": "interval", "match_interval_minutes": 5, "version": 2},
    )
    held.chatdelivery.refresh_from_db()
    assert held.chatdelivery.available_at <= timezone.now() + timedelta(minutes=5)
    assert call("PATCH", {"match_time": "18:30"}, 2)[1]["match_time"] == "18:30"

    # A faster choice releases what was waiting.
    assert call("PATCH", {"match_frequency": "instant"}, 3)[0] == 200
    assert EmailDelivery.objects.get(notification=held).available_at <= timezone.now()
    assert inbox() == 1

    # Turned off before delivery: nothing reaches the chat or inbox, email still does.
    assert call("PATCH", {"in_app_enabled": False}, 4)[0] == 200
    with patch("kapo.matches._post_chat", side_effect=AssertionError):
        assert deliver_chat_one()
    assert inbox() == 0
    quiet = match()
    assert not ChatDelivery.objects.filter(notification__in=[held, quiet]).exists()
    assert EmailDelivery.objects.filter(notification=quiet).exists()


def verify_account_email():
    """Gmail-style STARTTLS relay: both formats, both languages, safe failures."""
    import smtplib

    from kapo.mailpit import MailpitProvider, account_message, account_provider

    link = "https://kapo.invalid/verify-email#token=a&b<c>"
    for kind, locale, button in (
        ("verification", "sk", "Potvrdiť e-mail"),
        ("verification", "en", "Verify email"),
        ("recovery", "sk", "Nastaviť nové heslo"),
        ("recovery", "en", "Set a new password"),
    ):
        subject, text, html = account_message(kind, locale, link)
        assert subject and button in text and button in html and link in text
        assert "token=a&amp;b&lt;c&gt;" in html and link not in html
        assert ("24" if kind == "verification" else "1 ") in text
        assert f'lang="{locale}"' in html and "max-width:520px" in html

    env = {
        "LIVE_EMAIL_ENABLED": "true",
        "SMTP_USERNAME": "sender@example.com",
        "SMTP_PASSWORD": "fixture-app-password",
        "DEFAULT_FROM_EMAIL": "KAPO <sender@example.com>",
    }
    relay = account_provider(env)
    assert (relay.host, relay.port, relay.security) == ("smtp.gmail.com", 587, "starttls")
    assert relay.sender == "KAPO <sender@example.com>"
    assert isinstance(account_provider({"APP_ENV": "local"}), MailpitProvider)
    for unsafe in ({"SMTP_PASSWORD": ""}, {"SMTP_USE_TLS": "false"}):
        try:
            account_provider({**env, **unsafe})
        except ValueError as error:
            assert "fixture-app-password" not in str(error)
        else:
            raise AssertionError("Live email started without credentials or TLS")

    sent = []

    class Relay:
        fail = None

        def __init__(self, host, port, timeout):
            assert (host, port) == ("smtp.gmail.com", 587)

        def starttls(self, context):
            sent.append("starttls")

        def login(self, user, password):
            if Relay.fail:
                raise Relay.fail
            sent.append(("login", user, password))

        def send_message(self, message):
            sent.append(message)

        def close(self):
            pass

    def submit():
        return relay.submit(
            uuid4(), "<m@kapo.invalid>", "en", "buyer@kapo.invalid", "recovery", {"link": link}
        )

    with patch("kapo.mailpit.smtplib.SMTP", Relay):
        assert submit().outcome == Outcome.SUCCEEDED
        assert sent[:2] == ["starttls", ("login", "sender@example.com", "fixture-app-password")]
        message = sent[2]
        assert message["Subject"] == "Reset your KAPO password"
        assert message["To"] == "buyer@kapo.invalid"
        assert [part.get_content_type() for part in message.iter_parts()] == [
            "text/plain",
            "text/html",
        ]
        Relay.fail = smtplib.SMTPAuthenticationError(535, b"fixture-app-password rejected")
        result = submit()
        assert result.outcome == Outcome.FAILED and not result.retryable
        assert result.error_code == "AUTH_FAILED"
        Relay.fail = smtplib.SMTPResponseException(421, b"try later")
        result = submit()
        assert result.outcome == Outcome.FAILED and result.retryable
    with patch("kapo.mailpit.smtplib.SMTP", side_effect=OSError("down")):
        result = submit()
        assert result.outcome == Outcome.FAILED and result.retryable


if __name__ == "__main__":
    main()
