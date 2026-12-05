"""Model-written search words for listings, prepared in the background.

A buyer may describe an item in other words or another language than its seller did. The
local model writes, once for each approved revision, common names, uses and typical buyers
for the listing in English, Slovak and Ukrainian. They extend the indexed description and
the listing's embedding, so both retrieval paths can reach the listing. Only public listing
text is sent, and the work yields to every buyer's search."""

import logging
from datetime import timedelta
from threading import Thread
from time import sleep

from django.conf import settings
from django.db import DatabaseError, close_old_connections, connection
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from .indexing import store_enrichment
from .model_activity import search_waiting
from .models import ListingEnrichment, ListingProjection
from .models.usage import SearchReservation
from .providers.ollama import TAGS_VERSION, Ollama

LOGGER = logging.getLogger(__name__)
# Buyers often search again soon after a turn; leave the model to them meanwhile.
QUIET_SECONDS = 120
INTERVAL_SECONDS = 30
TIMEOUT_SECONDS = 60


def enrichment_version():
    return f"{settings.AI_SEARCH_OLLAMA_MODEL}|{TAGS_VERSION}"


def _busy():
    # Every buyer's turn, a guest's too, reserves its allowance and settles it at the end.
    recent = timezone.now() - timedelta(seconds=QUIET_SECONDS)
    turns = SearchReservation.objects.filter(Q(settled_at=None) | Q(settled_at__gte=recent))
    return search_waiting() or turns.exists()


def enrich_missing(*, limit=1):
    """Write search words for listings whose approved revision has none yet."""
    model = settings.AI_SEARCH_OLLAMA_MODEL
    if not model or connection.vendor != "postgresql" or _busy():
        return 0
    provider = Ollama(settings.AI_SEARCH_OLLAMA_URL, model, timeout=TIMEOUT_SECONDS)
    version = enrichment_version()
    done = ListingEnrichment.objects.filter(
        listing_id=OuterRef("pk"),
        revision_id=OuterRef("approved_revision_id"),
        model_version=version,
    )
    rows = (
        ListingProjection.objects.filter(eligible=True, approved_revision_id__isnull=False)
        .filter(~Exists(done))
        .order_by("is_preview", "pk")
    )
    enriched = 0
    for row in rows[:limit]:
        tags = provider.listing_tags(row.title, row.description, yield_to=_busy)
        if tags is None:
            break
        enriched += store_enrichment(row.pk, row.approved_revision_id, version, tags)
    return enriched


def start_enrichment():
    """Prepare listings one at a time in a background thread of the projection worker."""

    def serve():
        while True:
            sleep(INTERVAL_SECONDS)
            close_old_connections()
            try:
                if enrich_missing(limit=1):
                    LOGGER.info("search_enrichment listing=1")
            except DatabaseError:
                LOGGER.warning("Search enrichment will retry.")
            finally:
                connection.close()

    Thread(target=serve, name="search-enrichment", daemon=True).start()
