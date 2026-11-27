"""Consume Marketplace changes and periodically repair search projection gaps."""

import logging
from datetime import datetime
from time import monotonic

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from kapo_support.events import EventConsumer, InvalidEvent
from kapo_support.http import ApiProblem
from kapo_support.ollama_warmup import start_warmup
from kapo_support.supply_worker import run_worker

from ...embeddings import index_missing
from ...indexing import LISTING_EVENTS, index_event
from ...limits import reconcile_abandoned
from ...marketplace import inventory, source_snapshots
from ...models import RecommendationSignal, SearchSession
from ...monitoring import match_publication
from ...recommendations import apply_consent_event

LOGGER = logging.getLogger(__name__)


def search_events(publish):
    def validate(event):
        if event["type"] in LISTING_EVENTS and (
            event.get("producer") != "Marketplace" or event.get("schema_version") != 1
        ):
            raise InvalidEvent("Invalid Marketplace event source.")
        if event["type"] == "identity.consent_changed" and (
            event.get("producer") != "Identity" or event.get("schema_version") != 1
        ):
            raise InvalidEvent("Invalid Identity consent source.")
        if event["type"] == "listing.published":
            try:
                occurred = datetime.fromisoformat(event["occurred_at"])
                if occurred.utcoffset() is None:
                    raise ValueError
            except (ValueError, TypeError, KeyError):
                raise InvalidEvent("Invalid publication timestamp.") from None

    def load(pk):
        snapshots = source_snapshots([pk])
        if not snapshots:
            raise RuntimeError("Marketplace has not supplied this listing.")
        return snapshots[0]

    def apply(event, _using):
        if event["type"] in LISTING_EVENTS:
            index_event(event, load)
            if event["type"] == "listing.published":
                match_publication(event)
        elif event["type"] == "identity.consent_changed":
            apply_consent_event(event)

    return EventConsumer("ai-search.projection", validate, apply, publish)


class Command(BaseCommand):
    help = "Run the AI/Search projection consumer and local reconciliation."

    def handle(self, *args, **options):
        if not settings.MARKETPLACE_AI_KEY:
            raise CommandError("Configure the Marketplace service key first.")
        start_warmup(
            settings.AI_SEARCH_OLLAMA_URL, settings.AI_SEARCH_EMBEDDING_MODEL, embedding=True
        )
        next_reconcile = 0

        def maintenance():
            nonlocal next_reconcile
            if monotonic() < next_reconcile:
                return False
            next_reconcile = monotonic() + 60
            reconcile_abandoned()
            for model in (SearchSession, RecommendationSignal):
                expired = (
                    model.objects.filter(expires_at__lte=timezone.now())
                    .order_by(
                        "expires_at",
                    )
                    .values_list("pk", flat=True)[:500]
                )
                model.objects.filter(pk__in=list(expired)).delete()
            try:
                versions, _ = inventory(repair=True)
                previews, _ = inventory(previews=True)
                index_missing(previews | versions, limit=8)
            except ApiProblem:
                LOGGER.warning("Search projection reconciliation will retry.")
                return False
            except (TimeoutError, ValueError):
                LOGGER.warning("Search embedding refresh will retry.")
            return True

        run_worker("kapo-local.ai-search.projection", search_events, maintenance)
