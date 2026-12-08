"""Marketplace HTTP bindings for listing commands."""

import json
from functools import wraps
from uuid import UUID, uuid4

from django.conf import settings
from django.core.exceptions import RequestDataTooBig
from django.db import OperationalError, transaction
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from kapo_support.auth import InvalidContext, verify_context
from kapo_support.http import (
    ApiProblem,
    CursorCodec,
    idempotency_conflict,
    page_limit,
    require_version,
)
from kapo_support.private_api import (
    caller,
    idempotency_key,
    json_body,
    require_identity_grant,
    signed_json,
)

from .. import drafts, media
from ..models import (
    Category,
    DraftUploadState,
    ImageState,
    InventoryState,
    Listing,
    ListingImage,
    ListingWithdrawal,
    RevisionPublication,
    Visibility,
)

MODERATION_PRINCIPAL = UUID("375d9366-8a46-46c5-afa9-2380766da80b")


def _apply(request):
    if request.method != "POST":
        raise ApiProblem(405, "METHOD_NOT_ALLOWED", "Use a POST request.")
    key = getattr(settings, "MARKETPLACE_MODERATION_KEY", "")
    try:
        context = verify_context(
            request.headers.get("X-Kapo-Context", ""),
            key=key,
            issuer="moderation",
            audience="marketplace",
        )
    except (InvalidContext, ValueError):
        raise ApiProblem(401, "UNTRUSTED_CALLER", "Request authentication is required.") from None
    if context.actor is not None:
        raise ApiProblem(403, "NOT_AUTHORIZED", "Use the Moderation service identity.")
    operation_key = request.headers.get("Idempotency-Key", "")
    if not 1 <= len(operation_key) <= 255:
        raise ApiProblem(400, "IDEMPOTENCY_KEY_REQUIRED", "Supply an operation key.")
    try:
        if request.content_type != "application/json" or len(request.body) > 4096:
            raise ValueError
        body = json.loads(request.body)
        if not isinstance(body, dict) or set(body) != {
            "decision_id",
            "revision_id",
            "outcome",
            "version",
        }:
            raise ValueError
        decision = UUID(body["decision_id"])
        revision = UUID(body["revision_id"])
        if not isinstance(body["outcome"], str) or type(body["version"]) is not int:
            raise ValueError
    except (ValueError, TypeError, AttributeError, RequestDataTooBig):
        raise ApiProblem(
            422, "INVALID_DECISION", "Supply the exact revision and decision."
        ) from None

    from kapo_support.records import IdempotencyConflict, IdempotencyRecord

    from ..publication import apply_moderation

    with transaction.atomic():
        try:
            receipt, created = IdempotencyRecord.claim(
                actor=MODERATION_PRINCIPAL,
                route="listing.apply_moderation",
                key=operation_key,
                body=body,
            )
        except IdempotencyConflict as error:
            raise idempotency_conflict() from error
        if created:
            applied = apply_moderation(
                decision, revision, outcome=body["outcome"], version=body["version"]
            )
            receipt.state = "succeeded" if applied else "failed"
            receipt.result_ref = revision
            receipt.save(update_fields=["state", "result_ref"])
    return JsonResponse(
        {
            "applied": receipt.state == "succeeded",
            "revision_id": revision,
            "version": body["version"],
        }
    )


@csrf_exempt
def apply_moderation_decision(request):
    try:
        response = _apply(request)
    except ApiProblem as error:
        response = error.response()
    except OperationalError:
        response = ApiProblem(
            503, "MARKETPLACE_UNAVAILABLE", "Try again later.", retryable=True
        ).response()
    response["Cache-Control"] = "no-store"
    return response


@csrf_exempt
def review_snapshot(request, revision_id):
    try:
        if request.method != "GET":
            raise ApiProblem(405, "METHOD_NOT_ALLOWED", "Use a GET request.")
        identity = caller(
            request,
            key=getattr(settings, "MARKETPLACE_MODERATION_KEY", ""),
            issuer="moderation",
            audience="marketplace",
        )
        if identity.actor is not None:
            raise ApiProblem(403, "NOT_AUTHORIZED", "Use the Moderation service identity.")
        record = RevisionPublication.objects.filter(revision_id=revision_id).first()
        if record is None:
            raise ApiProblem(404, "REVISION_NOT_FOUND", "This revision is unavailable.")
        category = Category.objects.filter(pk=record.category_id).first()
        photos = ListingImage.objects.filter(
            revision_id=revision_id, validation_state=ImageState.VALIDATED
        ).order_by("position")
        response = JsonResponse(
            {
                "fields": record.snapshot["fields"],
                "snapshot": record.snapshot,
                "category": category.labels if category is not None else {},
                "content_hash": record.content_hash,
                "photos": [
                    {
                        "id": photo.pk,
                        "url": f"/api/v1/ops/moderation/revisions/{revision_id}/images/{photo.pk}",
                    }
                    for photo in photos
                ],
            }
        )
    except ApiProblem as error:
        response = error.response()
    except OperationalError:
        response = ApiProblem(
            503, "MARKETPLACE_UNAVAILABLE", "Try again later.", retryable=True
        ).response()
    response["Cache-Control"] = "no-store"
    return response


def seller_api(*methods):
    def bind(view):
        @wraps(view)
        def endpoint(request, *args, **kwargs):
            try:
                if request.method not in methods:
                    raise ApiProblem(405, "METHOD_NOT_ALLOWED", "Unsupported request method.")
                identity = caller(
                    request,
                    key=getattr(settings, "MARKETPLACE_GATEWAY_KEY", ""),
                    issuer="gateway",
                    audience="marketplace",
                )
                if identity.actor is None:
                    raise ApiProblem(401, "AUTHENTICATION_REQUIRED", "Sign in to continue.")
                reply = view(request, identity.actor, *args, **kwargs)
            except ApiProblem as error:
                reply = error.response()
            except (OperationalError, media.StorageUnavailable):
                reply = ApiProblem(
                    503, "MARKETPLACE_UNAVAILABLE", "Try again later.", retryable=True
                ).response()
            reply["Cache-Control"] = "no-store"
            return reply

        return csrf_exempt(endpoint)

    return bind


def _claim(request, owner, route, body):
    from kapo_support.records import IdempotencyConflict, IdempotencyRecord

    try:
        return IdempotencyRecord.claim(
            actor=owner, route=route, key=idempotency_key(request), body=body
        )[0]
    except IdempotencyConflict as error:
        raise idempotency_conflict() from error


def _finish(receipt, identifier):
    receipt.result_ref = identifier
    receipt.state = "succeeded"
    receipt.save(update_fields=["result_ref", "state"])


def _verify_publish(owner, draft_id):
    from ..publication import require_publish_grant

    require_publish_grant(owner, draft_id)


def _draft_data(draft):
    from ..publication import confirmation_hash

    uploads = getattr(draft, "visible_uploads", None)
    if uploads is None:
        uploads = list(draft.uploads.exclude(state=DraftUploadState.CLEANUP).order_by("position"))
    listing = draft.listing
    latest = getattr(listing, "latest_revisions", None)
    errors = drafts.publication_errors(
        draft, category=listing.category if latest is not None else None
    )
    if not any(upload.state == DraftUploadState.VALIDATED for upload in uploads):
        errors["photos"] = ["Add at least one validated photo."]
    detail = {
        "id": draft.pk,
        "version": draft.draft_version,
        "photos": [_photo_data(upload) for upload in uploads],
        "proposed_fields": draft.proposed_content,
        "confirmed_fields": draft.confirmed_fields,
        "missing_required": list(errors),
        "pricing_advice": [],
        "updated_at": draft.updated_at,
        "confirmation_hash": confirmation_hash(draft, uploads=uploads),
    }
    revision = (
        listing.revisions.order_by("-revision_number").first()
        if latest is None
        else next(iter(latest), None)
    )
    if revision is not None:
        detail["moderation"] = {
            "revision_id": revision.pk,
            "status": revision.moderation_state,
            "url": f"/api/v1/moderation/cases/{revision.pk}",
        }
    return detail


def _photo_data(upload):
    state = upload.state
    data = {"id": upload.pk, "state": "pending"}
    if state == DraftUploadState.REJECTED:
        data["state"] = "rejected"
    elif state == DraftUploadState.VALIDATED:
        data["state"] = "validated"
        data["derivative_url"] = (
            f"/api/v1/listing-drafts/{upload.draft_id}/images/{upload.pk}/preview"
        )
    return data


def _page(request, rows, scope, serialize):
    limit = page_limit(request.GET.get("limit"))
    cursor = CursorCodec(settings.SECRET_KEY, scope)
    offset = int(cursor.decode(request.GET.get("cursor")) or "0")
    batch = list(rows[offset : offset + limit + 1])
    return JsonResponse(
        {
            "items": [serialize(row) for row in batch[:limit]],
            "next_cursor": cursor.encode(str(offset + limit)) if len(batch) > limit else None,
        }
    )


@seller_api("GET", "POST")
def draft_collection(request, owner):
    if request.method == "GET":
        return _page(request, drafts.list_drafts(owner), f"drafts:{owner}", _draft_data)
    body = json_body(request, required=set(), optional={"category", "description"})
    if "category" in body and not isinstance(body["category"], str):
        raise ApiProblem(422, "INVALID_FIELDS", "Choose an available category.")
    if "description" in body and not isinstance(body["description"], str):
        raise ApiProblem(422, "INVALID_FIELDS", "Enter a description.")
    with transaction.atomic():
        receipt = _claim(request, owner, "draft.create", body)
        replay = receipt.result_ref is not None
        if replay:
            draft = drafts.get_draft(owner, receipt.result_ref)
        else:
            draft = drafts.create_draft(
                owner, category_id=body.get("category"), description=body.get("description")
            )
            _finish(receipt, draft.pk)
    return JsonResponse(_draft_data(draft), status=200 if replay else 201)


@seller_api("GET", "PATCH")
def draft_resource(request, owner, draft_id):
    if request.method == "GET":
        return JsonResponse(_draft_data(drafts.get_draft(owner, draft_id)))
    body = json_body(request, required=set(), optional={"fields", "confirmed_fields"})
    if not body or any(value is None for value in body.values()):
        raise ApiProblem(422, "INVALID_FIELDS", "Provide draft fields or confirmations.")
    draft = drafts.save_draft(owner, draft_id, request.headers.get("If-Match"), **body)
    return JsonResponse(_draft_data(draft))


@seller_api("POST")
def draft_assist(request, owner, draft_id=None):
    """Suggest values for a saved draft or for an unsaved listing form.

    ``fields`` carries the seller's unsaved edits: they are validated and used for
    the suggestion only, so asking for help never saves or creates a draft.
    """
    body = json_body(
        request, required={"message", "photo_ids", "draft_version"}, optional={"fields"}
    )
    message = body["message"]
    if (
        not isinstance(message, str)
        or not message.strip()
        or len(message) > 5000
        or type(body["draft_version"]) is not int
        or body["draft_version"] < 0
        or not isinstance(body["photo_ids"], list)
        or len(body["photo_ids"]) > 10
    ):
        raise ApiProblem(422, "INVALID_DRAFT_CONTEXT", "Supply a valid message and draft context.")
    try:
        photos = [UUID(value) for value in body["photo_ids"]]
        if len(set(photos)) != len(photos):
            raise ValueError
    except (TypeError, ValueError, AttributeError):
        raise ApiProblem(422, "PHOTO_NOT_AVAILABLE", "Use validated draft photos.") from None
    if draft_id is None:
        # An unsaved form has no uploaded photos yet.
        if photos:
            raise ApiProblem(422, "PHOTO_NOT_AVAILABLE", "Use validated draft photos.")
        fields = {}
        answer = {}
        context = {"id": str(uuid4()), "version": 0}
    else:
        draft = drafts.get_draft(owner, draft_id)
        require_version(str(body["draft_version"]), draft.draft_version)
        known = set(
            draft.uploads.filter(pk__in=photos, state=DraftUploadState.VALIDATED).values_list(
                "pk", flat=True
            )
        )
        if known != set(photos):
            raise ApiProblem(422, "PHOTO_NOT_AVAILABLE", "Use validated draft photos.")
        fields = draft.proposed_content
        answer = _draft_data(draft)
        context = {
            "id": str(draft.pk),
            "listing_id": str(draft.listing_id),
            "version": draft.draft_version,
        }
    if "fields" in body:
        fields = drafts.preview_content(fields, body["fields"])
    category = Category.objects.filter(pk=fields.get("category_id")).first()
    try:
        result = signed_json(
            "ai-search",
            "/internal/v1/ai/listing-assistance",
            issuer="marketplace",
            audience="ai-search",
            key=getattr(settings, "MARKETPLACE_AI_KEY", ""),
            actor=owner,
            unavailable_code="AI_UNAVAILABLE",
            timeout=24,
            payload={
                **context,
                "message": message,
                "photos": [str(photo) for photo in photos],
                "category_id": str(category.pk) if category else None,
                "rules": category.attribute_rules if category else {},
                "attributes": fields.get("attributes", {}),
                "price_cents": fields.get("price", {}).get("amount_cents"),
                "locale": "sk"
                if request.headers.get("Accept-Language", "").startswith("sk")
                else "en",
            },
        )
    except ApiProblem as error:
        if error.status != 503:
            raise
        result = {"analysis_available": False, "attributes": [], "questions": []}
    pricing = result.pop("pricing", None)
    if pricing is not None:
        answer["pricing_advice"] = [pricing]
    answer["assistant"] = result
    return JsonResponse(answer)


def _store():
    from ..media_store import configured_store

    return configured_store()


@seller_api("POST")
def upload_grant(request, owner, draft_id):
    body = json_body(request, required={"bytes", "checksum", "mime"})
    metadata = {"size": body["bytes"], "mime": body["mime"], "checksum": body["checksum"]}
    media.validate_upload_metadata(**metadata)
    with transaction.atomic():
        draft = drafts.get_draft(owner, draft_id, lock=True)
        receipt = _claim(request, owner, f"draft.upload:{draft_id}", body)
        store = _store()
        if receipt.result_ref is None:
            grant = media.grant_upload(owner, draft_id, store, **metadata)
            _finish(receipt, grant.image_id)
            reply = {
                "image_id": grant.image_id,
                "expires_at": grant.expires_at,
                "upload_url": grant.upload_url,
            }
            return JsonResponse(reply, status=201)
        prior = draft.uploads.filter(
            pk=receipt.result_ref, state=DraftUploadState.AWAITING_UPLOAD
        ).first()
        ttl = int((prior.upload_deadline - timezone.now()).total_seconds()) if prior else 0
        if ttl < 1:
            raise ApiProblem(409, "UPLOAD_GRANT_CLOSED", "Request a new upload grant.")
        url = store.sign_upload(media.original_key(prior), ttl=ttl, **metadata)
        return JsonResponse(
            {"image_id": prior.pk, "expires_at": prior.upload_deadline, "upload_url": url}
        )


@seller_api("POST")
def upload_complete(request, owner, draft_id, image_id):
    idempotency_key(request)
    upload = media.complete_upload(owner, draft_id, image_id)
    photo = _photo_data(upload)
    return JsonResponse(photo, status=202 if photo["state"] == "pending" else 200)


@seller_api("DELETE")
def upload_remove(request, owner, draft_id, image_id):
    draft = media.remove_upload(owner, draft_id, image_id, request.headers.get("If-Match"))
    return JsonResponse(_draft_data(draft))


@seller_api("GET")
def upload_preview(request, owner, draft_id, image_id):
    draft = drafts.get_draft(owner, draft_id)
    upload = draft.uploads.filter(pk=image_id, state=DraftUploadState.VALIDATED).first()
    if upload is None:
        raise ApiProblem(404, "IMAGE_NOT_FOUND", "This photo is unavailable.")
    return HttpResponse(
        _store().read_derivative(media.derivative_key(upload)), content_type="image/jpeg"
    )


@seller_api("GET")
def reviewer_photo(request, actor, revision_id, image_id):
    require_identity_grant(
        issuer="marketplace",
        key=getattr(settings, "MARKETPLACE_IDENTITY_KEY", ""),
        actor=actor,
        action="ops.moderation.review",
        resource={"revision_id": str(revision_id)},
    )
    photo = ListingImage.objects.filter(
        pk=image_id,
        revision_id=revision_id,
        validation_state=ImageState.VALIDATED,
    ).first()
    if photo is None:
        raise ApiProblem(404, "IMAGE_NOT_FOUND", "This photo is unavailable.")
    return HttpResponse(_store().read_derivative(photo.derivative_ref), content_type="image/jpeg")


def published_photo(request, listing_id, image_id):
    from ..supply_catalog import public_rows

    if request.method not in {"GET", "HEAD"}:
        return ApiProblem(405, "METHOD_NOT_ALLOWED", "Unsupported request method.").response()
    try:
        photo = (
            ListingImage.objects.filter(
                pk=image_id,
                validation_state=ImageState.VALIDATED,
                revision_id__in=public_rows().filter(pk=listing_id).values("published_revision_id"),
            ).first()
            if getattr(settings, "MARKETPLACE_SUPPLY_ENABLED", False)
            else None
        )
        if photo is None:
            raise ApiProblem(404, "IMAGE_NOT_FOUND", "This photo is unavailable.")
        response = HttpResponse(
            _store().read_derivative(photo.derivative_ref), content_type="image/jpeg"
        )
    except ApiProblem as error:
        response = error.response()
    except (OperationalError, media.StorageUnavailable):
        response = ApiProblem(
            503, "MARKETPLACE_UNAVAILABLE", "Try again later.", retryable=True
        ).response()
    response["Cache-Control"] = "no-store"
    return response


@seller_api("POST")
def draft_submit(request, owner, draft_id):
    from ..publication import submit_draft

    body = json_body(request, required={"confirmed_revision_hash", "explicit_confirmation"})
    if not isinstance(body["confirmed_revision_hash"], str):
        raise ApiProblem(422, "INVALID_FIELDS", "Supply the current draft confirmation.")
    drafts.get_draft(owner, draft_id)
    _verify_publish(owner, draft_id)
    revision = submit_draft(
        owner,
        draft_id,
        request.headers.get("If-Match"),
        idempotency_key=idempotency_key(request),
        **body,
    )
    return JsonResponse(
        {
            "id": revision.pk,
            "resource_id": revision.pk,
            "state": "pending",
            "retryable": False,
            "status_url": f"/api/v1/moderation/cases/{revision.pk}",
        },
        status=202,
    )


def _withdrawal_data(row):
    return {
        "id": row.pk,
        "resource_id": row.listing_id,
        "state": "pending" if row.completed_at is None else "succeeded",
        "status_url": f"/api/v1/listings/{row.listing_id}/withdrawals/{row.pk}",
        "retryable": False,
    }


@seller_api("POST")
def listing_withdraw(request, owner, listing_id):
    from ..publication import withdraw_listing

    body = json_body(request, required={"reason"})
    row = withdraw_listing(
        owner,
        listing_id,
        request.headers.get("If-Match"),
        idempotency_key=idempotency_key(request),
        **body,
    )
    return JsonResponse(_withdrawal_data(row), status=202 if row.completed_at is None else 200)


@seller_api("GET")
def withdrawal_status(request, owner, listing_id, withdrawal_id):
    row = ListingWithdrawal.objects.filter(
        pk=withdrawal_id, listing_id=listing_id, listing__seller_id=owner
    ).first()
    if row is None:
        raise ApiProblem(404, "LISTING_NOT_FOUND", "This listing is unavailable.")
    return JsonResponse(_withdrawal_data(row))


def _own_listing(listing):
    current = listing.inventory_state
    state = (
        "sold"
        if current == InventoryState.SOLD
        else "withdrawn"
        if listing.visibility == Visibility.WITHDRAWN
        else "hidden"
        if listing.visibility == Visibility.HIDDEN
        else "pending_review"
        if listing.pending_revision_id
        else "published"
        if listing.visibility == Visibility.PUBLIC
        else "draft"
    )
    data = {"listing_id": listing.pk, "state": state, "version": listing.version}
    if hasattr(listing, "draft"):
        data["draft_id"] = listing.pk
    if listing.published_revision_id:
        data["published_revision_id"] = listing.published_revision_id
    return data


@seller_api("GET")
def own_listings(request, owner):
    from django.db.models import Case, CharField, Value, When

    state = request.GET.get("state")
    rows = (
        Listing.objects.filter(seller_id=owner)
        .select_related("draft")
        .order_by("-created_at", "pk")
    )
    if state:
        if state not in {"sold", "withdrawn", "hidden", "pending_review", "published", "draft"}:
            raise ApiProblem(422, "INVALID_LISTING_STATE", "Choose a supported listing state.")
        rows = rows.annotate(
            owner_state=Case(
                When(inventory_state=InventoryState.SOLD, then=Value("sold")),
                When(visibility=Visibility.WITHDRAWN, then=Value("withdrawn")),
                When(visibility=Visibility.HIDDEN, then=Value("hidden")),
                When(pending_revision__isnull=False, then=Value("pending_review")),
                When(visibility=Visibility.PUBLIC, then=Value("published")),
                default=Value("draft"),
                output_field=CharField(),
            )
        ).filter(owner_state=state)
    return _page(request, rows, f"seller-listings:{owner}:{state}", _own_listing)
