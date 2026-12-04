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
            patch("kapo.matches._eligible", return_value=True),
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
            patch("kapo.matches._eligible", return_value=True),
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
        patch("kapo.matches._eligible", return_value=True),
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
        patch("kapo.matches._eligible", return_value=True),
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
        patch("kapo.matches._eligible", return_value=True),
        patch(
            "kapo.matches._recipient",
            side_effect=opt_out,
        ),
    ):
        process()
    job.refresh_from_db()
    assert job.state == State.SUPPRESSED
    assert len(provider.messages) == submissions + 1


if __name__ == "__main__":
    main()
