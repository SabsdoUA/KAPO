"""Maintain version-matched vectors from the Marketplace-owned catalog."""

from django.conf import settings
from django.db import connection
from django.db.models import Exists, OuterRef

from .indexing import listing_tags, store_embedding
from .models import ListingEmbedding, ListingProjection
from .providers.ollama import Ollama


def index_missing(versions, *, limit=None):
    version = settings.AI_SEARCH_EMBEDDING_MODEL
    if not version or versions == {} or connection.vendor != "postgresql":
        return 0
    provider = Ollama(settings.AI_SEARCH_OLLAMA_URL, version)
    cached = ListingEmbedding.objects.filter(
        listing_id=OuterRef("pk"),
        revision_id=OuterRef("approved_revision_id"),
        model_version=version,
        dimensions=1024,
    )
    rows = ListingProjection.objects.filter(eligible=True)
    if versions is not None:
        rows = rows.filter(pk__in=versions)
    rows = rows.filter(~Exists(cached)).order_by("is_preview", "pk")
    indexed = 0
    for row in rows[:limit].iterator(chunk_size=32):
        if versions is not None and row.source_version != versions[row.pk]:
            continue
        tags = listing_tags(row.pk, row.approved_revision_id)
        text = "\n".join((row.title, row.description, ", ".join(tags))).strip()
        vector = provider.embed(text, version)
        if vector is None:
            raise TimeoutError("The embedding provider did not return a usable vector.")
        indexed += store_embedding(row.pk, row.approved_revision_id, version, vector)
    return indexed
