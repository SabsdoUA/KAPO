"""Marketplace-owned public reputation projection."""

from django.conf import settings
from django.db.models import Avg, Count
from django.http import JsonResponse
from kapo_support.auth import InvalidContext, verify_context

from .models import CompletedSale, PublishedRating


def profile_reputation(request, user_id):
    if request.method != "GET":
        return JsonResponse({"code": "METHOD_NOT_ALLOWED"}, status=405)
    key = getattr(settings, "MARKETPLACE_IDENTITY_REPUTATION_KEY", "")
    try:
        if len(key) < 32:
            raise InvalidContext("Reputation key is unavailable")
        verify_context(
            request.headers.get("X-Kapo-Context", ""),
            key=key,
            issuer="identity",
            audience="marketplace",
        )
    except InvalidContext:
        return JsonResponse({"code": "UNTRUSTED_CALLER"}, status=401)
    return JsonResponse(reputation_for(user_id), headers={"Cache-Control": "no-store"})


def reputation_for(user_id):
    ratings = PublishedRating.objects.filter(recipient_id=user_id).aggregate(
        review_count=Count("pk"), average_rating=Avg("rating")
    )
    return {**ratings, "completed_sales": CompletedSale.objects.filter(seller_id=user_id).count()}
