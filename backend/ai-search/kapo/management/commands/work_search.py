"""Consume Marketplace changes and periodically repair search projection gaps."""

import logging
from datetime import datetime
from time import monotonic, sleep
from uuid import UUID

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import OperationalError, close_old_connections, transaction
from django.utils import timezone
from kapo_support.events import EventConsumer, InvalidEvent
from kapo_support.http import ApiProblem
from kapo_support.ollama_warmup import start_warmup
from kapo_support.supply_worker import run_worker

from ...embeddings import index_missing
from ...enrichment import start_enrichment
from ...indexing import LISTING_EVENTS, index_event, reconcile
from ...limits import reconcile_abandoned
from ...marketplace import catalog_page, source_snapshots
from ...models import ListingProjection, RecommendationSignal, SearchSession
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

    def embed_now(versions):
        try:
            index_missing(versions, limit=1)
        except (TimeoutError, ValueError, OSError):
            LOGGER.warning("Embedding for a published listing will be retried.")

    def apply(event, using):
        if event["type"] in LISTING_EVENTS:
            if index_event(event, load):
                # Lexical search sees the projection at once. Embed the new revision now
                # rather than in the periodic sweep, and let the sweep retry on failure.
                # The model call runs after the inbox commit, so a slow or failing model
                # never holds the transaction and projection row lock or undoes the index.
                versions = {UUID(event["aggregate_id"]): event["aggregate_version"]}
                transaction.on_commit(lambda: embed_now(versions), using=using, robust=True)
            if event["type"] == "listing.published":
                match_publication(event)
        elif event["type"] == "identity.consent_changed":
            apply_consent_event(event)

    return EventConsumer("ai-search.projection", validate, apply, publish)


class Command(BaseCommand):
    help = "Run the AI/Search projection consumer and local reconciliation."

    def add_arguments(self, parser):
        parser.add_argument("--poll", action="store_true", help="Synchronize without Kafka.")

    def handle(self, *args, **options):
        if not settings.MARKETPLACE_AI_KEY:
            raise CommandError("Configure the Marketplace service key first.")
        start_warmup(
            settings.AI_SEARCH_OLLAMA_URL, settings.AI_SEARCH_EMBEDDING_MODEL, embedding=True
        )
        # The search model reads described needs during a buyer's turn; keep it loaded with
        # the same context size and threads the turn uses, so no turn waits for a reload.
        start_warmup(settings.AI_SEARCH_OLLAMA_URL, settings.AI_SEARCH_OLLAMA_MODEL, num_ctx=4096)
        start_enrichment()
        interval = 3 if options["poll"] else 60
        next_tick = next_cleanup = next_embedding = next_repair = 0
        cursors = {False: None, True: None}
        next_page = {False: 0, True: 0}
        repair_after = None

        def maintenance():
            nonlocal next_tick, next_cleanup, next_embedding, next_repair, repair_after
            now = monotonic()
            if now < next_tick:
                return False
            next_tick = now + 1
            if now >= next_cleanup:
                next_cleanup = now + 60
                reconcile_abandoned()
                for model in (SearchSession, RecommendationSignal):
                    expired = (
                        model.objects.filter(expires_at__lte=timezone.now())
                        .order_by("expires_at")
                        .values_list("pk", flat=True)[:500]
                    )
                    model.objects.filter(pk__in=list(expired)).delete()
            try:
                for previews, cursor in cursors.items():
                    if now < next_page[previews]:
                        continue
                    # Checkpoint after each committed page. Retry the same cursor on failure.
                    page = catalog_page(cursor, previews=previews)
                    cursors[previews] = page["next"]
                    if not page["next"]:
                        next_page[previews] = monotonic() + interval
                if now >= next_repair:
                    indexed = ListingProjection.objects.filter(eligible=True, is_preview=False)
                    if repair_after is not None:
                        indexed = indexed.filter(pk__gt=repair_after)
                    ids = list(indexed.order_by("pk").values_list("pk", flat=True)[:8])
                    if ids:
                        reconcile(source_snapshots(ids))
                    repair_after = ids[-1] if len(ids) == 8 else None
                    if repair_after is None:
                        next_repair = monotonic() + interval
                if now >= next_embedding:
                    next_embedding = now + 10
                    index_missing(None, limit=1)
            except ApiProblem:
                LOGGER.warning("Search projection reconciliation will retry.")
                return False
            except (TimeoutError, ValueError):
                LOGGER.warning("Search projection or embedding refresh will retry.")
            return True

        if options["poll"]:
            while True:
                close_old_connections()
                try:
                    maintenance()
                except OperationalError:
                    LOGGER.warning("Local search database is busy. Reconciliation will retry.")
                sleep(1)
        else:
            run_worker("kapo-local.ai-search.projection", search_events, maintenance)
