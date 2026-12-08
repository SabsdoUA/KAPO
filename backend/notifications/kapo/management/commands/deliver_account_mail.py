"""Run the Notifications account-mail worker with the local Mailpit provider."""

import logging
import os
from datetime import timedelta
from time import monotonic, sleep

from django.core.management.base import BaseCommand, CommandError
from django.db import OperationalError, close_old_connections

from ...account_mail import ACCOUNT_KINDS, AccountMailSource
from ...email import ContextUnavailable, mark_interrupted, process_one
from ...mailpit import MailpitProvider

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Deliver Identity account emails to the local Mailpit sink."

    def handle(self, *args, **options):
        key = os.environ.get("IDENTITY_NOTIFICATIONS_KEY", "")
        mode = os.environ.get("APP_ENV", "")
        if len(key) < 32 or os.environ.get("PROVIDER_MODE") != "fake":
            raise CommandError("The local worker requires a dedicated Identity key and fake mode.")
        provider = MailpitProvider(host="mailpit", mode=mode)
        source = AccountMailSource(key)
        next_recovery = 0.0
        next_ingest = 0.0
        while True:
            close_old_connections()
            try:
                now = monotonic()
                if now >= next_recovery:
                    mark_interrupted(timedelta(minutes=2))
                    next_recovery = now + 60
                ingested = False
                if now >= next_ingest:
                    try:
                        ingested = source.ingest_one()
                    except ContextUnavailable:
                        logger.warning("Identity account email handoff unavailable")
                        next_ingest = now + 10
                processed = process_one(provider, source.context_for, kinds=ACCOUNT_KINDS)
                if not (ingested or processed):
                    sleep(1)
            except OperationalError:
                logger.warning("Notifications database unavailable")
                sleep(5)
