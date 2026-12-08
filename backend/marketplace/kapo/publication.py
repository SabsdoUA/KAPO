"""Seller confirmation, exact-revision moderation and inventory-safe publication."""

from dataclasses import dataclass
from uuid import UUID, uuid4

from django.db import transaction
from django.utils import timezone
from kapo_support.events import enqueue
from kapo_support.http import ApiProblem, idempotency_conflict, require_version
from kapo_support.listing_content import listing_content_hash
from kapo_support.observability import correlation_id
from kapo_support.records import IdempotencyConflict, IdempotencyRecord

from .drafts import get_draft, publication_errors
from .media import derivative_key, original_key
from .models import (
    Draft,
    DraftUpload,
    DraftUploadState,
    ImageState,
    InventoryState,
    Listing,
    ListingImage,
    ListingRevision,
    ListingWithdrawal,
    ModerationState,
    RevisionPublication,
    Visibility,
)


@dataclass(frozen=True, slots=True)
class ListingState:
    published_revision_id: UUID | None
    review_pending: bool
    purchase_eligible: bool


def publication_state(listing: Listing, *, seller_allowed: bool = True) -> ListingState:
    visible = (
        listing.visibility == Visibility.PUBLIC
        and listing.published_revision is not None
        and listing.published_revision.moderation_state == ModerationState.APPROVED
    )
    pending = listing.pending_revision_id is not None
    return ListingState(
        listing.published_revision_id if visible else None,
        pending,
        visible
        and not pending
        and listing.inventory_state == InventoryState.AVAILABLE
        and listing.active_hold_id is None
        and seller_allowed,
    )


def listing_state(listing_id: UUID, *, seller_allowed: bool = True) -> ListingState:
    listing = Listing.objects.select_related("published_revision").filter(pk=listing_id).first()
    if listing is None:
        raise ApiProblem(404, "LISTING_NOT_FOUND", "This listing is unavailable.")
    return publication_state(listing, seller_allowed=seller_allowed)


def _validated_photos(draft: Draft):
    return list(draft.uploads.filter(state=DraftUploadState.VALIDATED).order_by("position"))


def _snapshot(draft, photos):
    return {
        "fields": draft.proposed_content,
        "photos": [{"id": str(photo.pk), "sha256": photo.checksum} for photo in photos],
    }


def _confirmation(draft, snapshot):
    return listing_content_hash(
        {
            **snapshot,
            "draft_id": str(draft.pk),
            "draft_version": draft.draft_version,
            "confirmed_fields": sorted(draft.confirmed_fields),
        }
    )


def confirmation_hash(draft: Draft, *, uploads: list[DraftUpload] | None = None) -> str:
    photos = (
        _validated_photos(draft)
        if uploads is None
        else [photo for photo in uploads if photo.state == DraftUploadState.VALIDATED]
    )
    return _confirmation(draft, _snapshot(draft, photos))


def _listing(listing_id, *, owner=None):
    rows = Listing.objects.select_for_update().filter(pk=listing_id, legacy_source_id__isnull=True)
    if owner is not None:
        rows = rows.filter(seller_id=owner)
    listing = rows.first()
    if listing is None:
        raise ApiProblem(404, "LISTING_NOT_FOUND", "This listing is unavailable.")
    return listing


def _receipt(owner, action, listing, key, body):
    if key is None:
        return None
    if not isinstance(key, str) or not key or len(key) > 255:
        raise ApiProblem(400, "IDEMPOTENCY_KEY_REQUIRED", "Supply an operation key.")
    try:
        receipt, _ = IdempotencyRecord.claim(
            actor=owner, route=f"listing.{action}:{listing.pk}", key=key, body=body
        )
    except IdempotencyConflict as error:
        raise idempotency_conflict() from error
    return receipt


def _complete(receipt, pk):
    if receipt is not None:
        receipt.result_ref = pk
        receipt.state = "succeeded"
        receipt.save(update_fields=["result_ref", "state"])


def _event(kind, aggregate_id, version, data, *, aggregate_type="listing"):
    enqueue(
        {
            "event_id": str(uuid4()),
            "type": kind,
            "schema_version": 1,
            "producer": "Marketplace",
            "aggregate_type": aggregate_type,
            "aggregate_id": str(aggregate_id),
            "aggregate_version": version,
            "occurred_at": timezone.now().isoformat(),
            "correlation_id": str(correlation_id()),
            "causation_id": None,
            "data": data,
        }
    )


def submit_draft(
    owner: UUID,
    draft_id: UUID,
    if_match: str | None,
    *,
    confirmed_revision_hash: str,
    explicit_confirmation: bool,
    idempotency_key: str | None = None,
) -> ListingRevision:
    if explicit_confirmation is not True:
        raise ApiProblem(422, "CONFIRMATION_REQUIRED", "Confirm the final draft before submitting.")
    with transaction.atomic():
        listing = _listing(draft_id, owner=owner)
        receipt = _receipt(
            owner,
            "submit",
            listing,
            idempotency_key,
            {
                "confirmed_revision_hash": confirmed_revision_hash,
                "explicit_confirmation": explicit_confirmation,
            },
        )
        if receipt is not None and receipt.result_ref is not None:
            return ListingRevision.objects.get(pk=receipt.result_ref, listing=listing)
        draft = get_draft(owner, draft_id, lock=True)
        require_version(if_match, draft.draft_version)
        if (
            listing.active_hold_id
            or listing.inventory_state != InventoryState.AVAILABLE
            or listing.visibility in {Visibility.HIDDEN, Visibility.WITHDRAWN}
        ):
            raise ApiProblem(409, "LISTING_UNAVAILABLE", "This listing cannot be submitted now.")
        if listing.pending_revision_id:
            raise ApiProblem(409, "REVIEW_PENDING", "A revision is already awaiting review.")
        photos = _validated_photos(draft)
        errors = publication_errors(draft)
        if not photos:
            errors["photos"] = ["Add at least one validated photo."]
        if errors:
            raise ApiProblem(422, "DRAFT_INCOMPLETE", "Complete the draft.", field_errors=errors)
        snapshot = _snapshot(draft, photos)
        digest = _confirmation(draft, snapshot)
        if digest != confirmed_revision_hash:
            raise ApiProblem(409, "CONFIRMATION_STALE", "Review and confirm the current draft.")
        fields = draft.proposed_content
        previous = (
            listing.revisions.order_by("-revision_number")
            .values_list("revision_number", flat=True)
            .first()
        )
        revision = ListingRevision.objects.create(
            listing=listing,
            revision_number=(previous or 0) + 1,
            title=fields["title"],
            description=fields["description"],
            price_cents=fields["price"]["amount_cents"],
            condition=fields["condition"],
            location=fields["location"],
            attributes=fields.get("attributes", {}),
            fulfillment_options=fields["fulfillment_options"],
        )
        ListingImage.objects.bulk_create(
            [
                ListingImage(
                    revision=revision,
                    original_ref=original_key(photo),
                    derivative_ref=derivative_key(photo),
                    mime=photo.mime,
                    bytes=photo.size,
                    checksum=photo.checksum,
                    position=photo.position,
                    validation_state=ImageState.VALIDATED,
                )
                for photo in photos
            ]
        )
        content_hash = listing_content_hash(snapshot)
        if RevisionPublication.objects.filter(
            revision__listing=listing,
            revision__moderation_state=ModerationState.PROHIBITED,
            content_hash=content_hash,
        ).exists():
            # Resubmitting content already found to be a prohibited item changes nothing.
            raise ApiProblem(409, "LISTING_PROHIBITED", "Selling this item is prohibited on KAPO.")
        RevisionPublication.objects.create(
            revision=revision,
            category_id=fields["category_id"],
            snapshot=snapshot,
            content_hash=content_hash,
            confirmation_hash=digest,
        )
        listing.pending_revision = revision
        listing.version += 1
        listing.save(update_fields=["pending_revision", "version"])
        _event(
            "listing.submitted",
            revision.pk,
            1,
            {
                "listing_id": str(listing.pk),
                "revision_id": str(revision.pk),
                "content_hash": content_hash,
                "seller_id": str(owner),
            },
            aggregate_type="listing-revision",
        )
        if listing.published_revision_id:
            _event(
                "listing.revision_pending",
                listing.pk,
                listing.version,
                {
                    "listing_id": str(listing.pk),
                    "public_revision_id": str(listing.published_revision_id),
                    "pending_revision_id": str(revision.pk),
                },
            )
        _complete(receipt, revision.pk)
        return revision


def _availability(listing, revision_id=None):
    revision_id = revision_id or listing.published_revision_id
    if revision_id is not None:
        _event(
            "listing.availability_changed",
            listing.pk,
            listing.version,
            {
                "listing_id": str(listing.pk),
                "revision_id": str(revision_id),
                "state": "available"
                if publication_state(listing).purchase_eligible
                else "unavailable",
                "version": listing.version,
            },
        )


def apply_moderation(decision_id: UUID, revision_id: UUID, *, outcome: str, version: int) -> bool:
    if outcome not in {
        ModerationState.APPROVED,
        ModerationState.REJECTED,
        ModerationState.PROHIBITED,
        ModerationState.REVIEW_REQUIRED,
        ModerationState.UNAVAILABLE,
    }:
        raise ApiProblem(422, "INVALID_DECISION", "Choose a valid moderation outcome.")
    if type(version) is not int or not 1 <= version <= 2**63 - 1:
        raise ApiProblem(422, "INVALID_DECISION", "Supply a valid decision version.")
    with transaction.atomic():
        revision = ListingRevision.objects.filter(pk=revision_id).first()
        if revision is None:
            return False
        listing = _listing(revision.listing_id)
        if listing.pending_revision_id != revision_id:
            return False
        record = RevisionPublication.objects.get(revision_id=revision_id)
        if version <= record.decision_version:
            return False
        record.decision_version = version
        record.decision_id = decision_id
        record.save(update_fields=["decision_version", "decision_id"])
        revision.moderation_state = outcome
        revision.save(update_fields=["moderation_state"])
        if outcome == ModerationState.REVIEW_REQUIRED:
            return True
        listing.pending_revision = None
        listing.version += 1
        if (
            outcome == ModerationState.APPROVED
            and listing.visibility == Visibility.PRIVATE
            and listing.published_revision_id is not None
        ):
            # The seller paused this listing: approved edits replace its content
            # but it stays out of the catalog until the seller resumes it.
            listing.published_revision = revision
            listing.category_id = record.category_id
            _availability(listing)
        elif (
            outcome == ModerationState.APPROVED
            and listing.visibility in {Visibility.PRIVATE, Visibility.PUBLIC}
            and listing.inventory_state == InventoryState.AVAILABLE
            and listing.active_hold_id is None
        ):
            listing.visibility = Visibility.PUBLIC
            listing.published_revision = revision
            listing.category_id = record.category_id
            _event(
                "listing.published",
                listing.pk,
                listing.version,
                {
                    "listing_id": str(listing.pk),
                    "revision_id": str(revision.pk),
                    "category_id": str(record.category_id),
                    "version": listing.version,
                },
            )
        else:
            _availability(listing)
        listing.save(
            update_fields=[
                "pending_revision",
                "version",
                "visibility",
                "published_revision",
                "category",
            ]
        )
        return True


def expire_moderation():
    """Release a stalled automated submission even when its decision never arrives."""
    from datetime import timedelta

    from django.utils import timezone

    cutoff = timezone.now() - timedelta(minutes=5)
    with transaction.atomic():
        listing = (
            Listing.objects.select_for_update(skip_locked=True, of=("self",))
            .filter(
                pending_revision__moderation_state=ModerationState.PENDING,
                pending_revision__publication__submitted_at__lte=cutoff,
            )
            .order_by("pending_revision__publication__submitted_at")
            .first()
        )
        if listing is None:
            return False
        ListingRevision.objects.filter(pk=listing.pending_revision_id).update(
            moderation_state=ModerationState.UNAVAILABLE,
        )
        listing.pending_revision = None
        listing.version += 1
        listing.save(update_fields=["pending_revision", "version"])
        _availability(listing)
        return True


SELLER_ACTIONS = {"pause", "resume", "mark_sold", "mark_available"}
# Actions that put a listing back in the public catalog or make it purchasable again.
REPUBLISH_ACTIONS = {"resume", "mark_available"}


def require_publish_grant(owner: UUID, listing_id: UUID) -> None:
    """Ask Identity whether this seller may publish now. Fails closed when Identity is down."""
    from django.conf import settings
    from kapo_support.private_api import require_identity_grant

    require_identity_grant(
        issuer="marketplace",
        key=getattr(settings, "MARKETPLACE_IDENTITY_KEY", ""),
        actor=owner,
        action="listings.publish",
        resource={"listing_id": str(listing_id)},
    )


def change_listing_status(
    owner: UUID, listing_id: UUID, if_match: str | None, *, action: str
) -> Listing:
    """Apply a seller's reversible status change to a listing they own."""
    if action not in SELLER_ACTIONS:
        raise ApiProblem(422, "INVALID_LISTING_ACTION", "Choose a supported listing action.")
    if action in REPUBLISH_ACTIONS:
        # A publishing restriction must also block re-publishing a paused or sold listing.
        # Checked before the row lock so the Identity call never holds a transaction open.
        require_publish_grant(owner, listing_id)
    with transaction.atomic():
        listing = _listing(listing_id, owner=owner)
        require_version(if_match, listing.version)
        published = listing.published_revision_id is not None
        available = (
            listing.inventory_state == InventoryState.AVAILABLE and listing.active_hold_id is None
        )
        if action == "pause":
            allowed = listing.visibility == Visibility.PUBLIC and available
            listing.visibility = Visibility.PRIVATE
        elif action == "resume":
            allowed = listing.visibility == Visibility.PRIVATE and published and available
            listing.visibility = Visibility.PUBLIC
        elif action == "mark_sold":
            allowed = (
                published
                and available
                and listing.visibility in {Visibility.PUBLIC, Visibility.PRIVATE}
            )
            listing.inventory_state = InventoryState.SOLD
            listing.seller_marked_sold = True
        else:
            allowed = listing.inventory_state == InventoryState.SOLD and listing.seller_marked_sold
            listing.inventory_state = InventoryState.AVAILABLE
            listing.seller_marked_sold = False
        if not allowed:
            raise ApiProblem(
                409, "LISTING_STATUS_CONFLICT", "This listing cannot change to that status now."
            )
        listing.version += 1
        listing.save(
            update_fields=["visibility", "inventory_state", "seller_marked_sold", "version"]
        )
        _availability(listing)
        return listing


def delete_listing(owner: UUID, listing_id: UUID) -> None:
    """Permanently remove a seller's listing, its revisions, statistics and photos."""
    from django.db.models import Q

    from .media_store import configured_store
    from .models import Favorite, ListingView, RevisionPublication

    with transaction.atomic():
        listing = _listing(listing_id, owner=owner)
        if listing.active_hold_id or listing.inventory_state in {
            InventoryState.RESERVED,
            InventoryState.PAYMENT_HOLD,
        }:
            raise ApiProblem(
                409, "LISTING_RESERVED", "A reserved listing cannot be deleted right now."
            )
        uploads = DraftUpload.objects.filter(draft__listing=listing)
        keys = {(original_key(upload), derivative_key(upload)) for upload in uploads}
        images = ListingImage.objects.filter(revision__listing=listing)
        keys.update(images.values_list("original_ref", "derivative_ref"))
        indexed = (
            listing.revisions.filter(
                Q(moderation_state=ModerationState.APPROVED) | Q(pk=listing.published_revision_id)
            )
            .order_by("-revision_number")
            .values_list("pk", flat=True)
        )
        last_revision = next(iter(indexed), None)
        if last_revision is not None:
            # Tell Search to drop the listing; Marketplace answers later snapshot
            # requests for a missing listing with a final ineligible tombstone.
            _event(
                "listing.availability_changed",
                listing.pk,
                listing.version + 1,
                {
                    "listing_id": str(listing.pk),
                    "revision_id": str(last_revision),
                    "state": "unavailable",
                    "version": listing.version + 1,
                },
            )
        Listing.objects.filter(pk=listing.pk).update(
            published_revision=None, pending_revision=None, visibility=Visibility.PRIVATE
        )
        Favorite.objects.filter(listing_id=listing.pk).delete()
        ListingView.objects.filter(listing=listing).delete()
        images.delete()
        RevisionPublication.objects.filter(revision__listing=listing).delete()
        ListingRevision.objects.filter(listing=listing).delete()
        ListingWithdrawal.objects.filter(listing=listing).delete()
        uploads.delete()
        Draft.objects.filter(listing=listing).delete()
        Listing.objects.filter(pk=listing.pk).delete()

        def purge():
            import logging

            store = configured_store()
            for original, derivative in sorted(keys):
                try:
                    store.delete_upload(original, derivative)
                except Exception:  # noqa: BLE001 - the rows are gone; log orphaned media.
                    logging.getLogger(__name__).warning("Could not delete media %s", original)

        if keys:
            transaction.on_commit(purge)


def withdraw_listing(
    owner: UUID,
    listing_id: UUID,
    if_match: str | None,
    *,
    reason: str,
    idempotency_key: str | None = None,
) -> ListingWithdrawal:
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 500:
        raise ApiProblem(422, "INVALID_WITHDRAWAL", "Provide a withdrawal reason.")
    with transaction.atomic():
        listing = _listing(listing_id, owner=owner)
        receipt = _receipt(owner, "withdraw", listing, idempotency_key, {"reason": reason})
        if receipt is not None and receipt.result_ref:
            return ListingWithdrawal.objects.get(pk=receipt.result_ref, listing=listing)
        require_version(if_match, listing.version)
        if listing.inventory_state == InventoryState.SOLD:
            raise ApiProblem(409, "LISTING_SOLD", "A sold listing cannot be withdrawn.")
        prior = ListingWithdrawal.objects.filter(listing=listing).first()
        if prior is not None:
            _complete(receipt, prior.pk)
            return prior
        on_hold = listing.inventory_state == InventoryState.PAYMENT_HOLD
        if on_hold and listing.active_hold_id is None:
            raise ApiProblem(409, "HOLD_UNRESOLVED", "The payment hold must be reconciled.")
        withdrawal = ListingWithdrawal.objects.create(
            listing=listing,
            reason=reason.strip(),
            payment_hold_id=listing.active_hold_id if on_hold else None,
            completed_at=None if on_hold else timezone.now(),
        )
        listing.visibility = Visibility.WITHDRAWN
        listing.pending_revision = None
        listing.version += 1
        listing.save(update_fields=["visibility", "pending_revision", "version"])
        _availability(listing)
        _complete(receipt, withdrawal.pk)
        return withdrawal
