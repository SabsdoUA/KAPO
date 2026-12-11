"""Search the owner's visible catalog before paging either catalog source."""

from test_listing_lifecycle import run_probe


def test_public_category_cache_skips_sql_and_falls_back_when_redis_is_unavailable():
    run_probe(
        """
import json
from unittest.mock import Mock, patch

from django.core.management import call_command
from django.db import connection
from django.test import RequestFactory, override_settings
from django.test.utils import CaptureQueriesContext
from kapo.urls import categories
from redis.exceptions import ConnectionError

call_command("loaddata", "alpha_catalog", verbosity=0)
factory = RequestFactory()
entries = {}
redis = Mock()
redis.get.side_effect = entries.get
redis.set.side_effect = lambda key, value, *, ex: entries.update({key: value})

with (
    override_settings(MARKETPLACE_REDIS_URL="redis://fixture:6379/0"),
    patch("kapo.category_cache._client", return_value=redis),
):
    with override_settings(MARKETPLACE_SUPPLY_ENABLED=True):
        request = factory.get("/api/v1/categories")
        first = categories(request)
        assert json.loads(first.content)["items"][0]["id"] == str(category.pk)
        assert redis.set.call_args.kwargs["ex"] == 30
        with CaptureQueriesContext(connection) as queries:
            hit = categories(request)
        assert hit.content == first.content and len(queries) == 0

        assert categories(factory.get("/api/v1/categories", {"cursor": "bad"})).status_code == 400
        assert redis.get.call_count == 2 and redis.set.call_count == 1
        redis.get.side_effect = ConnectionError("cache unavailable")
        assert categories(request).content == first.content

    with override_settings(MARKETPLACE_SUPPLY_ENABLED=False):
        redis.get.side_effect = entries.get
        demo = categories(request)
        assert demo.content != first.content
        assert len(entries) == 2
        entries.clear()
        redis.set.side_effect = ConnectionError("cache unavailable")
        assert categories(request).content == demo.content
"""
    )


def test_search_filters_before_pagination_and_scopes_cursors():
    run_probe(
        """
import json
from django.core.management import call_command
from django.core import signing
from django.test import RequestFactory, override_settings
from kapo.models import DemoListing, Listing, ListingRevision
from kapo.urls import listings

call_command("loaddata", "alpha_catalog", verbosity=0)
factory = RequestFactory()

def page(**params):
    return listings(factory.get("/api/v1/listings", params))

def result(**params):
    response = page(**params)
    assert response.status_code == 200, response.content
    return json.loads(response.content)

for supply in (False, True):
    with override_settings(MARKETPLACE_SUPPLY_ENABLED=supply):
        expected = {str(row.pk) for row in DemoListing.objects.filter(location="Bratislava")}
        assert expected
        first = result(q="  BRATISLAVA  ", limit=1)
        ids = {row["id"] for row in first["items"]}
        cursor = first["next_cursor"]
        if cursor:
            assert page(q="other", cursor=cursor).status_code == 400
            assert page(cursor=cursor).status_code == 400
        while cursor:
            batch = result(q="BRATISLAVA", cursor=cursor, limit=1)
            ids.update(row["id"] for row in batch["items"])
            cursor = batch["next_cursor"]
        assert ids == expected
        assert result(q="definitely no matching item")["items"] == []
        assert page(q="x" * 201).status_code == 400
        assert len(result()["items"]) == DemoListing.objects.count()
        for sort, field in (
            ("newest", "-created_at"), ("views", "-popularity"),
            ("relevance", "position"), ("for_you", "position"),
        ):
            expected_order = [
                str(pk) for pk in DemoListing.objects.order_by(
                    field, "-created_at", "pk",
                ).values_list("pk", flat=True)
            ]
            assert [row["id"] for row in result(sort=sort)["items"]] == expected_order
            prefix = "supply.listings" if supply else "listings"
            previous_cursor = signing.dumps([f"{prefix}::{sort}", 1], salt="alpha.catalog")
            continued = result(sort=sort, limit=1, cursor=previous_cursor)
            assert continued["items"][0]["id"] == expected_order[1]
            # Seek cursors continue exactly where the previous page ended, across ties.
            walked, cursor = [], None
            while True:
                batch = result(sort=sort, limit=2, **({"cursor": cursor} if cursor else {}))
                walked.extend(row["id"] for row in batch["items"])
                cursor = batch["next_cursor"]
                if not cursor:
                    break
            assert walked == expected_order, sort
            following = result(sort=sort, limit=1, cursor=continued["next_cursor"])
            assert following["items"][0]["id"] == expected_order[2]
            other = "newest" if sort != "newest" else "views"
            assert page(sort=other, cursor=continued["next_cursor"]).status_code == 400

listing = Listing.objects.create(seller_id=seller, category=category)
revision = ListingRevision.objects.create(
    listing=listing, revision_number=1, title="Unique oak desk", description="Fixture",
    price_cents=1000, condition="used", location="Bratislava",
    moderation_state="approved", fulfillment_options=["pickup"],
)
Listing.objects.filter(pk=listing.pk).update(published_revision=revision, visibility="public")
with override_settings(MARKETPLACE_SUPPLY_ENABLED=True):
    assert [row["id"] for row in result(q="OAK DESK")["items"]] == [str(listing.pk)]
    Listing.objects.filter(pk=listing.pk).update(visibility="private")
    assert result(q="oak desk")["items"] == []

# Approved listings sort by counted daily views, then newest, then id (catalog-view-counting.md).
from datetime import date, timedelta
from django.utils import timezone
from kapo.models import ListingView
ranked = []
for index, views in enumerate((1, 2, 0, 2)):
    item = Listing.objects.create(seller_id=seller, category=category)
    Listing.objects.filter(pk=item.pk).update(created_at=timezone.now() - timedelta(hours=index))
    revision = ListingRevision.objects.create(
        listing=item, revision_number=1, title=f"Viewrank lamp {index}", description="Fixture",
        price_cents=1000, condition="used", location="Nitra",
        moderation_state="approved", fulfillment_options=["pickup"],
    )
    Listing.objects.filter(pk=item.pk).update(published_revision=revision, visibility="public")
    ListingView.objects.bulk_create(
        ListingView(listing=item, day=date(2026, 12, 1) + timedelta(days=day), viewer="v")
        for day in range(views)
    )
    ranked.append(str(item.pk))
expected_views = [ranked[1], ranked[3], ranked[0], ranked[2]]
with override_settings(MARKETPLACE_SUPPLY_ENABLED=True):
    assert [row["id"] for row in result(q="viewrank", sort="views")["items"]] == expected_views
    walked, cursor = [], None
    while True:
        more = {"cursor": cursor} if cursor else {}
        batch = result(q="viewrank", sort="views", limit=1, **more)
        walked.extend(row["id"] for row in batch["items"])
        cursor = batch["next_cursor"]
        if not cursor:
            break
    assert walked == expected_views
    assert [row["id"] for row in result(q="viewrank", sort="newest")["items"]] == ranked
"""
    )


def test_search_inventory_metadata_is_signed_and_tombstones_hidden_rows():
    run_probe(
        """
import json

from django.test import RequestFactory, override_settings
from kapo.models import Listing, ListingRevision
from kapo.search_inventory import DELETED_VERSION, search_inventory
from kapo.supply_catalog import SUPPLY_FIXTURE_IDS
from kapo.urls import listings
from kapo_support.auth import sign_context

factory = RequestFactory()
key = "marketplace-catalog-search-fixture-key"
listing = Listing.objects.create(seller_id=seller, category=category)
revision = ListingRevision.objects.create(
    listing=listing, revision_number=1, title="Wooden desk", description="Fixture",
    price_cents=1000, condition="used", location="Bratislava",
    moderation_state="approved", fulfillment_options=["pickup"],
)
Listing.objects.filter(pk=listing.pk).update(published_revision=revision, visibility="public")
fixture = Listing.objects.create(pk=SUPPLY_FIXTURE_IDS[0], seller_id=seller, category=category)
fixture_revision = ListingRevision.objects.create(
    listing=fixture, revision_number=1, title="Seeded desk", description="Synthetic",
    price_cents=1000, condition="used", location="Bratislava",
    moderation_state="approved", fulfillment_options=["pickup"],
)
Listing.objects.filter(pk=fixture.pk).update(
    published_revision=fixture_revision, visibility="public",
)

def request(payload, token):
    return search_inventory(factory.post(
        "/internal/v1/marketplace/search-inventory", payload, content_type="application/json",
        headers={"X-Kapo-Context": token},
    ))

with override_settings(MARKETPLACE_SUPPLY_ENABLED=True, MARKETPLACE_AI_KEY=key):
    token = sign_context(key=key, issuer="ai-search", audience="marketplace", actor=None)
    assert request({"categories": True}, "").status_code == 401
    metadata = json.loads(request({"categories": True}, token).content)
    assert metadata["categories"][str(category.pk)]["labels"]["en"] == "Furniture"
    ids = {"snapshot_ids": [str(listing.pk)]}
    assert json.loads(request(ids, token).content)["items"][0]["eligible"] is True
    test_ids = {"snapshot_ids": [str(fixture.pk)]}
    assert json.loads(request(test_ids, token).content)["items"] == [{
        "listing_id": str(fixture.pk), "source_version": DELETED_VERSION, "eligible": False,
    }]
    classic = listings(factory.get("/api/v1/listings", {"q": "seeded"}))
    assert json.loads(classic.content)["items"] == []
    with override_settings(KAPO_TEST_FIXTURES=True):
        assert json.loads(request(test_ids, token).content)["items"][0]["eligible"] is True
    Listing.objects.filter(pk=listing.pk).update(visibility="private", version=2)
    assert json.loads(request(ids, token).content)["items"] == [{
        "listing_id": str(listing.pk), "source_version": 2, "eligible": False,
    }]
    assert json.loads(request({"listing_ids": [str(listing.pk)]}, token).content)["items"] == []
    assert json.loads(request({"snapshot_ids": [str(seller)]}, token).content)["items"] == [{
        "listing_id": str(seller), "source_version": DELETED_VERSION, "eligible": False,
    }]
"""
    )
