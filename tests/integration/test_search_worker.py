"""The AI/Search projection consumer commits before any model call."""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

PROBE = """
import json
from datetime import UTC, datetime
from uuid import uuid4

import django
from django.conf import settings
from django.core.management import call_command
from django.db import connection

settings.configure(
    SECRET_KEY="search-worker-fixture",
    INSTALLED_APPS=["kapo", "kapo_support"],
    DATABASES={"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
    DEFAULT_AUTO_FIELD="django.db.models.BigAutoField",
    USE_TZ=True,
)
django.setup()
call_command("migrate", verbosity=0)

from kapo.indexing import ListingSnapshot
from kapo.management.commands import work_search
from kapo.models import ListingProjection
from kapo_support.records import Inbox

listing, revision, category = uuid4(), uuid4(), uuid4()
snapshot = ListingSnapshot(
    listing, 1, revision, category, "Oak desk", "Solid oak desk", 1000, eligible=True
)
calls = []


def index_missing(versions, *, limit=None):
    # The model call must not run inside the inbox transaction or hold its row lock.
    calls.append((versions, limit, connection.in_atomic_block))
    raise TimeoutError("Synthetic model is loading")


work_search.index_missing = index_missing
work_search.source_snapshots = lambda ids: [snapshot]
work_search.match_publication = lambda event: None
consumer = work_search.search_events(lambda *_: None)
event = {
    "event_id": str(uuid4()), "type": "listing.published", "producer": "Marketplace",
    "schema_version": 1, "aggregate_type": "listing", "aggregate_id": str(listing),
    "aggregate_version": 1, "occurred_at": datetime.now(UTC).isoformat(),
    "correlation_id": str(uuid4()), "causation_id": None,
    "data": {"listing_id": str(listing), "revision_id": str(revision)},
}
commits = []
for _ in range(2):
    consumer.handle(
        json.dumps(event).encode(), source=("fixture", 0, 1), commit=lambda: commits.append(1)
    )
# The projection is committed even though the model failed; a duplicate is ignored.
assert calls == [({listing: 1}, 1, False)], calls
assert commits == [1, 1] and Inbox.objects.count() == 1
assert ListingProjection.objects.get(pk=listing).eligible
"""


def test_projection_commits_before_the_embedding_call():
    paths = (ROOT / "backend/ai-search", ROOT / "packages/service-support")
    result = subprocess.run(
        [sys.executable, "-c", PROBE],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": os.pathsep.join(map(str, paths))},
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
