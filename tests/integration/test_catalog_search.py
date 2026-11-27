"""Search the owner's visible catalog before paging either catalog source."""

from test_listing_lifecycle import run_probe


def test_search_filters_before_pagination_and_scopes_cursors():
    run_probe(
        """
import json
from django.core.management import call_command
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
"""
    )
