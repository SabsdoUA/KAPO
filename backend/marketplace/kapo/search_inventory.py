"""Signed Search inventory for approved listings and separately scoped local examples."""

from uuid import UUID

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from kapo_support.http import ApiProblem
from kapo_support.private_api import caller, json_body

from . import supply_catalog
from .models import Category, DemoListing, Listing

PAGE_SIZE = 8
DELETED_VERSION = 2**63 - 1


def preview_snapshot(row):
    publication = getattr(row, "alphapublication", None)
    attributes = publication.attributes if publication else {}
    return {
        "listing_id": str(row.pk),
        "source_version": 1,
        "approved_revision_id": str(row.revision_id),
        "category": str(row.category_id),
        "title": row.title,
        "description": row.description,
        "price_cents": row.cents,
        "condition": publication.condition if publication else "",
        "brand": attributes.get("brand", "") if isinstance(attributes.get("brand"), str) else "",
        "color": attributes.get("color", "") if isinstance(attributes.get("color"), str) else "",
        "shipping": publication.shipping if publication else None,
        "pickup": publication.pickup if publication else None,
        "geography": row.location,
        "verified_attributes": attributes,
        "eligible": True,
        "is_preview": True,
        "created_at": row.created_at.isoformat(),
    }


def snapshot(row):
    revision = row.published_revision
    attributes = revision.attributes
    return {
        "listing_id": str(row.pk),
        "source_version": row.version,
        "approved_revision_id": str(revision.pk),
        "category": str(row.category_id),
        "title": revision.title,
        "description": revision.description,
        "price_cents": revision.price_cents,
        "condition": revision.condition,
        "color": attributes.get("color", "") if isinstance(attributes.get("color"), str) else "",
        "brand": attributes.get("brand", "") if isinstance(attributes.get("brand"), str) else "",
        "shipping": "shipping" in revision.fulfillment_options,
        "pickup": "pickup" in revision.fulfillment_options,
        "geography": revision.location,
        "verified_attributes": attributes,
        "eligible": True,
        "created_at": row.created_at.isoformat(),
    }


@csrf_exempt
def search_inventory(request):
    try:
        caller(request, key=settings.MARKETPLACE_AI_KEY, issuer="ai-search", audience="marketplace")
        if request.method != "POST":
            raise ApiProblem(405, "METHOD_NOT_ALLOWED", "Use a POST request.")
        if not settings.MARKETPLACE_SUPPLY_ENABLED:
            raise ApiProblem(503, "CATALOG_UNAVAILABLE", "Approved inventory is unavailable.")
        data = json_body(
            request,
            required=set(),
            optional={
                "after",
                "listing_ids",
                "snapshot_ids",
                "category_id",
                "categories",
                "preview_after",
                "preview_ids",
            },
        )
        if len(data) > 1:
            raise ValueError
        rows = supply_catalog.public_rows().select_related("published_revision", "category")
        if "categories" in data:
            return JsonResponse(
                {
                    "categories": {
                        str(row.pk): supply_catalog.category_data(row)
                        for row in supply_catalog.public_categories()
                    }
                }
            )
        if "preview_after" in data or "preview_ids" in data:
            if not settings.SEARCH_CATALOG_PREVIEWS:
                return JsonResponse({"items": [], "categories": {}, "next": None})
            previews = DemoListing.objects.select_related("alphapublication").exclude(
                pk__in=rows.values("pk"),
            )
            if "preview_ids" in data:
                return JsonResponse(
                    {
                        "items": [
                            supply_catalog.demo_summary(row)
                            for row in previews.filter(pk__in=_ids(data["preview_ids"]))
                        ]
                    }
                )
            if data["preview_after"] is not None:
                previews = previews.filter(pk__gt=UUID(data["preview_after"]))
            batch = list(previews.order_by("pk")[: PAGE_SIZE + 1])
            categories = Category.objects.in_bulk({row.category_id for row in batch[:PAGE_SIZE]})
            return JsonResponse(
                {
                    "items": [preview_snapshot(row) for row in batch[:PAGE_SIZE]],
                    "categories": {
                        str(key): supply_catalog.category_data(row)
                        for key, row in categories.items()
                    },
                    "next": str(batch[PAGE_SIZE - 1].pk) if len(batch) > PAGE_SIZE else None,
                }
            )
        if "category_id" in data:
            category = Category.objects.filter(pk=UUID(data["category_id"])).first()
            return JsonResponse(
                {"category": supply_catalog.category_data(category) if category else None}
            )
        if "listing_ids" in data:
            ids = _ids(data["listing_ids"])
            rows = rows.filter(pk__in=ids).prefetch_related("published_revision__images")
            return JsonResponse({"items": [supply_catalog.summary(row) for row in rows]})
        if "snapshot_ids" in data:
            ids = _ids(data["snapshot_ids"])[:PAGE_SIZE]
            items = []
            rows = Listing.objects.filter(pk__in=ids).select_related("published_revision")
            public_ids = set(
                supply_catalog.public_rows().filter(pk__in=ids).values_list("pk", flat=True)
            )
            found = set()
            for row in rows:
                found.add(row.pk)
                if row.pk in public_ids:
                    items.append(snapshot(row))
                else:
                    version = row.version
                    if row.pk in supply_catalog.SUPPLY_FIXTURE_IDS and not getattr(
                        settings, "KAPO_TEST_FIXTURES", False
                    ):
                        version = DELETED_VERSION
                    items.append(
                        {
                            "listing_id": str(row.pk),
                            "source_version": version,
                            "eligible": False,
                        }
                    )
            # A seller deleted these listings permanently: answer with a final
            # tombstone so Search removes them and ignores any older event.
            demos = set(
                DemoListing.objects.filter(pk__in=set(ids) - found).values_list("pk", flat=True)
            )
            for pk in ids:
                if pk not in found and pk not in demos:
                    items.append(
                        {
                            "listing_id": str(pk),
                            "source_version": DELETED_VERSION,
                            "eligible": False,
                        }
                    )
            return JsonResponse({"items": items})
        if data.get("after"):
            rows = rows.filter(pk__gt=UUID(data["after"]))
        batch = list(rows.order_by("pk")[: PAGE_SIZE + 1])
        return JsonResponse(
            {
                "items": [snapshot(row) for row in batch[:PAGE_SIZE]],
                "categories": {
                    str(row.category_id): supply_catalog.category_data(row.category)
                    for row in batch[:PAGE_SIZE]
                },
                "next": str(batch[PAGE_SIZE - 1].pk) if len(batch) > PAGE_SIZE else None,
            }
        )
    except (TypeError, ValueError, AttributeError):
        return ApiProblem(422, "INVALID_FIELDS", "Check the required fields.").response()
    except ApiProblem as error:
        return error.response()


def _ids(values):
    if not isinstance(values, list) or not 0 < len(values) <= 24:
        raise ValueError
    return [UUID(value) for value in values]
