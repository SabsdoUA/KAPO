"""Move legacy favorites to actors already reconciled by Identity."""

from django.db import transaction

from .models import Favorite


@transaction.atomic
def reconcile_favorites(legacy_user_id, user_id):
    legacy_rows = list(
        Favorite.objects.select_for_update()
        .filter(legacy_user_id=legacy_user_id)
        .order_by("listing_id")
    )
    for legacy in legacy_rows:
        current, created = Favorite.objects.select_for_update().get_or_create(
            user_id=user_id, listing_id=legacy.listing_id
        )
        if created or legacy.created_at < current.created_at:
            current.created_at = legacy.created_at
            current.save(update_fields=["created_at"])
        legacy.delete()
    return len(legacy_rows)
