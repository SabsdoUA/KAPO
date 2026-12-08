"""Private listing-assistance boundary for scoped seller drafts."""

from dataclasses import asdict
from uuid import UUID

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from kapo_support.http import ApiProblem
from kapo_support.private_api import caller, json_body, signed_json

from .listing_assistant import Comparable, SellerDraft, assist_listing
from .providers.model import ExplicitAttributeExtractor


def _comparables(draft):
    from .pricing_evidence import comparables_for

    return comparables_for(draft)


def _live_comparables(draft):
    from .marketplace import inventory
    from .models import ListingProjection

    try:
        versions, _ = inventory()
    except ApiProblem:
        return []
    rows = (
        ListingProjection.objects.filter(
            pk__in=versions,
            eligible=True,
            category=draft.category_id,
        )
        .exclude(pk=draft.listing_id)
        .order_by("-created_at", "pk")
    )
    return [
        Comparable(row.pk, "asking", row.price_cents)
        for row in rows[:12]
        if row.source_version == versions[row.pk]
    ]


def _vision_inputs(actor, draft_id, version, photos):
    images = {}
    for photo in photos[:3]:
        try:
            response = signed_json(
                settings.AI_SEARCH_MARKETPLACE_HOST,
                f"/internal/v1/marketplace/drafts/{draft_id}/photos/{photo}/versions/{version}",
                issuer="ai-search",
                audience="marketplace",
                key=settings.MARKETPLACE_AI_KEY,
                port=settings.AI_SEARCH_MARKETPLACE_PORT,
                actor=actor,
                unavailable_code="IMAGE_UNAVAILABLE",
                response_limit=350000,
            )
            images[photo] = response["image"]
        except (ApiProblem, KeyError):
            return {}
    return images


@csrf_exempt
def listing_assistance(request):
    try:
        if request.method != "POST":
            raise ApiProblem(405, "METHOD_NOT_ALLOWED", "Use a POST request.")
        ctx = caller(
            request,
            key=getattr(settings, "MARKETPLACE_AI_KEY", ""),
            issuer="marketplace",
            audience="ai-search",
        )
        if ctx.actor is None:
            raise ApiProblem(403, "NOT_AUTHORIZED", "The draft owner is required.")
        model = getattr(settings, "AI_MODEL", "fake")
        if model not in {"fake", "rules", "ollama"} or (
            model == "ollama" and not settings.AI_SEARCH_LISTING_MODEL
        ):
            raise ApiProblem(
                503, "AI_UNAVAILABLE", "Listing assistance is unavailable.", retryable=True
            )
        data = json_body(
            request,
            required={
                "id",
                "version",
                "message",
                "photos",
                "category_id",
                "rules",
                "attributes",
                "price_cents",
                "locale",
            },
            optional={"listing_id"},
        )
        try:
            draft_id = UUID(data["id"])
            listing_id = UUID(data["listing_id"]) if "listing_id" in data else None
            category = UUID(data["category_id"]) if data["category_id"] is not None else None
            if (
                not isinstance(data["photos"], list)
                or len(data["photos"]) > 10
                or not isinstance(data["rules"], dict)
                or any(not isinstance(rule, dict) for rule in data["rules"].values())
                or not isinstance(data["attributes"], dict)
                or type(data["version"]) is not int
                or data["version"] < 0
                or data["locale"] not in ("sk", "en")
            ):
                raise ValueError
            photos = [UUID(value) for value in data["photos"]]
        except (TypeError, ValueError, AttributeError):
            raise ApiProblem(
                422, "INVALID_DRAFT_CONTEXT", "Supply a valid draft context."
            ) from None
        draft = SellerDraft(
            draft_id,
            ctx.actor,
            data["version"],
            category,
            data["rules"],
            data["attributes"],
            {photo: str(photo) for photo in photos},
            data["price_cents"],
            listing_id,
        )

        def analyze(images, message, rules):
            if model in {"fake", "rules"}:
                return ExplicitAttributeExtractor().analyze_listing(images, message, rules)
            from .providers.vision import OllamaListingModel

            loaded = _vision_inputs(ctx.actor, draft_id, draft.version, photos)
            # Keep provider photo indices aligned with the IDs validated by assist_listing.
            return OllamaListingModel(
                settings.AI_SEARCH_OLLAMA_URL,
                settings.AI_SEARCH_LISTING_MODEL,
            ).analyze_listing(list(loaded.values()), message, rules)

        proposal = assist_listing(
            actor=ctx.actor,
            draft_id=draft_id,
            draft_version=draft.version,
            message=data["message"],
            photo_ids=photos,
            locale=data["locale"],
            load_draft=lambda *_: draft,
            comparables_for=_comparables if model == "fake" else _live_comparables,
            analyze=analyze,
        )
        response = JsonResponse(asdict(proposal))
    except ApiProblem as error:
        response = error.response()
    response["Cache-Control"] = "no-store"
    return response
