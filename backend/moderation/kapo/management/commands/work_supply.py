"""Run the local Moderation supply event worker."""

import os

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from kapo_support.ollama_warmup import start_warmup
from kapo_support.supply_worker import run_worker

from ...automation import RULE_VERSION, assess_one
from ...supply_events import listing_submissions


class Command(BaseCommand):
    help = "Process local Moderation supply events."

    def handle(self, *args, **options):
        if os.environ.get("APP_ENV") != "local" or os.environ.get("PROVIDER_MODE") != "fake":
            raise CommandError("Supply workers require the local fake-provider profile.")
        start_warmup(settings.MODERATION_OLLAMA_URL, settings.MODERATION_OLLAMA_MODEL)
        run_worker(
            "kapo-local.moderation.supply",
            lambda publish: listing_submissions(publish, rule_version=RULE_VERSION),
            assess_one,
        )
