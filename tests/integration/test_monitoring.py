"""Check owner-confirmed monitoring and candidate invalidation on a fresh SQLite database."""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROBE = """
from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

import django
django.setup()
from django.core.management import call_command
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from kapo_support.http import ApiProblem
from kapo_support.records import Outbox

from kapo.indexing import ListingSnapshot, apply_snapshot
from kapo.models import MatchCandidate
from kapo.monitoring import (
    create_monitor, eligible_match, match_publication, update_monitor, validated_snapshot,
)

call_command("migrate", verbosity=0)
call_command("makemigrations", "kapo", check=True, dry_run=True, verbosity=0)
actor = uuid4()
category = uuid4()
criteria = validated_snapshot({
    "query": "wooden desk", "max_cents": 30000, "condition": [],
    "attributes": {}, "fulfillment": [], "sort": "relevance",
}, lambda _: {})
try:
    create_monitor(actor, criteria, key="not-confirmed", confirmed=False)
except ApiProblem as error:
    assert error.status == 422
else:
    raise AssertionError("Confirmation was bypassed")

monitor, created = create_monitor(actor, criteria, key="one", confirmed=True)
assert created
assert create_monitor(actor, criteria, key="one", confirmed=True)[0].pk == monitor.pk
other, _ = create_monitor(actor, criteria, key="two", confirmed=True)
different, _ = create_monitor(uuid4(), criteria, key="one", confirmed=True)
assert different.user_id != actor

for price in (35000, 30000):
    listing = ListingSnapshot(
        uuid4(), 1, uuid4(), category, title="wooden desk",
        price_cents=price, condition="used", eligible=True,
    )
    apply_snapshot(listing)
    publication = {
        "event_id": str(uuid4()), "aggregate_id": str(listing.listing_id), "aggregate_version": 1,
        "occurred_at": (timezone.now() + timedelta(seconds=1)).isoformat(),
    }
    public_item = {listing.listing_id: {"version": 1, "purchase_eligible": True}}
    with patch("kapo.monitoring.summaries", return_value=public_item):
        total = match_publication(publication)
        assert total == (0 if price > 30000 else 3)
        assert match_publication(publication) == 0
        if price <= 30000:
            assert eligible_match(actor, listing.listing_id, 1)
            try:
                update_monitor(uuid4(), monitor.pk, if_match="1", state="paused")
            except ApiProblem as error:
                assert error.status == 404
            else:
                raise AssertionError("Another user changed the monitor")
            pause = update_monitor(actor, monitor.pk, if_match="1", state="paused")
            assert pause.version == 2
            assert eligible_match(actor, listing.listing_id, 1)
            try:
                update_monitor(actor, monitor.pk, if_match="1", state="active")
            except ApiProblem as error:
                assert error.status == 412
            else:
                raise AssertionError("Stale resume overwrote the pause")
            resume = update_monitor(actor, monitor.pk, if_match="2", state="active")
            assert resume.version == 3 and resume.state == "active"
            cheaper = {**criteria, "max_cents": 25000}
            edited = update_monitor(actor, monitor.pk, if_match="3", criteria=cheaper)
            assert edited.version == 4 and edited.criteria_snapshot["max_cents"] == 25000
            update_monitor(actor, other.pk, state="deleted")
            assert not eligible_match(actor, listing.listing_id, 1)
            assert eligible_match(different.user_id, listing.listing_id, 1)
assert MatchCandidate.objects.filter(state="superseded").count() == 2
assert Outbox.objects.filter(type="saved_search.matched").count() == 2
"""

QUERY_PROBE = """
from collections import Counter

from kapo.models import SavedSearch

SavedSearch.objects.all().update(state="paused")
SavedSearch.objects.bulk_create(
    SavedSearch(user_id=uuid4(), criteria_snapshot=criteria) for _ in range(32)
)
listing = ListingSnapshot(
    uuid4(), 1, uuid4(), category, title="wooden desk",
    price_cents=35000, condition="used", eligible=True,
)
apply_snapshot(listing)
publication = {
    "event_id": str(uuid4()), "aggregate_id": str(listing.listing_id), "aggregate_version": 1,
    "occurred_at": (timezone.now() + timedelta(seconds=1)).isoformat(),
}
public_item = {listing.listing_id: {"version": 1, "purchase_eligible": True}}
samples = Counter()
with patch("kapo.monitoring.summaries", return_value=public_item):
    assert match_publication(publication) == 0
    for _ in range(30):
        with CaptureQueriesContext(connection) as queries:
            assert match_publication(publication) == 0
        samples[len(queries)] += 1
print(f"Queries per publication over 30 measured runs: {dict(samples)}")
assert max(samples) <= 5, samples

permissive, _ = create_monitor(
    actor, {**criteria, "max_cents": 35000}, key="larger-budget", confirmed=True,
)
with patch("kapo.monitoring.summaries", return_value=public_item):
    assert match_publication(publication | {
        "occurred_at": (timezone.now() + timedelta(seconds=1)).isoformat(),
    }) == 1
assert MatchCandidate.objects.get(listing_id=listing.listing_id).saved_search_id == permissive.pk
"""


def test_monitor_confirmation_strict_price_deduplication_and_pause():
    run_probe(PROBE)


def test_identical_monitors_share_one_listing_match_query():
    run_probe(PROBE + QUERY_PROBE)


def test_reference_requires_both_text_and_image_and_stays_private():
    run_probe(
        PROBE
        + """
import base64
from io import BytesIO
from PIL import Image
from django.test import override_settings
from kapo.monitor_api import _options, _render
from kapo.monitoring import owned_monitor, delivery_options
from kapo.models import SavedSearch

SavedSearch.objects.all().update(state="paused")
buffer = BytesIO()
Image.new("RGB", (240, 160)).save(buffer, "JPEG")
encoded = base64.b64encode(buffer.getvalue()).decode()
with override_settings(AI_SEARCH_VISION_MODEL="test"), patch(
    "kapo.monitor_api.catalog_categories", return_value={}
), patch("kapo.monitor_api.analyze_photos", return_value={
    "brand": "", "model": "", "product": "desk"
}):
    options = _options({"reference_image": encoded, "channels": ["email"]})
watch, _ = create_monitor(
    actor, {**criteria, "query": "wooden"}, key="photo", confirmed=True, options=options,
)
assert _render(owned_monitor(actor, watch.pk))["image_term"] == "desk"
assert Image.open(BytesIO(base64.b64decode(watch.reference["thumbnail"]))).width == 128
try:
    owned_monitor(uuid4(), watch.pk)
except ApiProblem as error:
    assert error.status == 404
else:
    raise AssertionError("Another user accessed the reference")
for title in ("wooden chair", "metal desk", "wooden desk"):
    item = ListingSnapshot(
        uuid4(), 1, uuid4(), category, title=title,
        price_cents=30000, condition="used", eligible=True,
    )
    apply_snapshot(item)
    public = {item.listing_id: {"version": 1, "purchase_eligible": True}}
    with patch("kapo.monitoring.summaries", return_value=public):
        count = match_publication({
            "event_id": str(uuid4()), "aggregate_id": str(item.listing_id),
            "aggregate_version": 1, "occurred_at": timezone.now().isoformat(),
        })
        assert count == int(title == "wooden desk")
        delivery = delivery_options(actor, item.listing_id, 1)
        assert not delivery["kapo_sources"] and delivery["email"] == bool(count)
assert update_monitor(actor, watch.pk, state="deleted").reference is None
"""
    )


def run_probe(code):
    env = {
        **os.environ,
        "PYTHONPATH": os.pathsep.join(
            map(str, (ROOT / "backend/ai-search", ROOT / "packages/service-support"))
        ),
        "DJANGO_SETTINGS_MODULE": "kapo.settings",
        "APP_ENV": "test",
        "AI_SEARCH_LOCAL_SQLITE": ":memory:",
        "AI_SEARCH_SERVICE_SECRET": "monitor-test-fixture-key-for-sqlite",
    }
    process = subprocess.run(
        [sys.executable, "-c", code],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=45,
    )
    assert process.returncode == 0, process.stdout + process.stderr
    print(process.stdout, end="")
