"""Owner-scoped uploads, validation and cleanup for Marketplace draft photos."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from hashlib import sha256
from io import BytesIO
from typing import Protocol
from uuid import UUID

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone
from kapo_support.http import ApiProblem, require_version
from kapo_support.images import sanitize_image

from .drafts import get_draft
from .models import Draft, DraftUpload, ListingImage
from .models import DraftUploadState as UploadState

FORMATS = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}
MAX_PHOTOS = 10
MAX_BYTES = 10 * 1024 * 1024
UPLOAD_TTL = timedelta(minutes=5)
VALIDATION_LEASE = timedelta(minutes=2)
CLEANUP_GRACE = timedelta(minutes=15)


class StorageUnavailable(RuntimeError):
    """An object store or content scanner cannot provide a definitive result."""


class InvalidPhoto(ValueError):
    """The original does not meet the upload grant or image safety requirements."""


class MediaStore(Protocol):
    def sign_upload(self, key: str, *, mime: str, size: int, checksum: str, ttl: int) -> str: ...
    def read_original(self, key: str, *, size: int) -> tuple[str, bytes]: ...
    def write_derivative(self, key: str, data: bytes) -> None: ...
    def delete_upload(self, key: str, derivative: str) -> None: ...


@dataclass(frozen=True, slots=True)
class UploadGrant:
    image_id: UUID
    upload_url: str
    expires_at: datetime


def validate_upload_metadata(*, mime: str, size: int, checksum: str) -> None:
    if (
        not isinstance(mime, str)
        or mime not in FORMATS
        or type(size) is not int
        or not 1 <= size <= MAX_BYTES
        or not isinstance(checksum, str)
        or not re.fullmatch(r"[a-f0-9]{64}", checksum)
    ):
        raise ApiProblem(
            422,
            "INVALID_UPLOAD",
            "Choose a JPEG, PNG or WebP file up to 10 MiB with a valid digest.",
        )


def original_key(upload: DraftUpload) -> str:
    return f"drafts/{upload.draft_id}/{upload.pk}"


def derivative_key(upload: DraftUpload) -> str:
    return f"{original_key(upload)}.jpg"


def grant_upload(
    owner: UUID,
    draft_id: UUID,
    store: MediaStore,
    *,
    mime: str,
    size: int,
    checksum: str,
) -> UploadGrant:
    validate_upload_metadata(mime=mime, size=size, checksum=checksum)
    with transaction.atomic():
        draft = Draft.objects.select_for_update().filter(pk=draft_id, owner_id=owner).first()
        if draft is None:
            raise ApiProblem(404, "DRAFT_NOT_FOUND", "This draft is unavailable.")
        used = set(
            draft.uploads.exclude(state=UploadState.CLEANUP).values_list("position", flat=True)
        )
        position = next(
            (candidate for candidate in range(MAX_PHOTOS) if candidate not in used), None
        )
        if position is None:
            raise ApiProblem(422, "PHOTO_LIMIT", "A listing may contain up to ten images.")
        upload = DraftUpload.objects.create(
            draft=draft,
            mime=mime,
            size=size,
            checksum=checksum,
            position=position,
            upload_deadline=timezone.now() + UPLOAD_TTL,
        )
        url = store.sign_upload(
            original_key(upload),
            mime=mime,
            size=size,
            checksum=checksum,
            ttl=int(UPLOAD_TTL.total_seconds()),
        )
    return UploadGrant(upload.pk, url, upload.upload_deadline)


def complete_upload(owner: UUID, draft_id: UUID, image_id: UUID) -> DraftUpload:
    with transaction.atomic():
        upload = (
            DraftUpload.objects.select_for_update()
            .filter(pk=image_id, draft_id=draft_id, draft__owner_id=owner)
            .first()
        )
        if upload is None or upload.state == UploadState.CLEANUP:
            raise ApiProblem(404, "IMAGE_NOT_FOUND", "This upload is unavailable.")
        if upload.state == UploadState.AWAITING_UPLOAD:
            if upload.upload_deadline <= timezone.now():
                raise ApiProblem(410, "UPLOAD_EXPIRED", "Request a new upload.")
            upload.state = UploadState.PENDING
            upload.save(update_fields=["state"])
    return upload


def remove_upload(owner: UUID, draft_id: UUID, image_id: UUID, if_match: str | None) -> Draft:
    with transaction.atomic():
        draft = get_draft(owner, draft_id, lock=True)
        require_version(if_match, draft.draft_version)
        active = draft.uploads.exclude(state=UploadState.CLEANUP)
        upload = active.select_for_update().filter(pk=image_id).first()
        if upload is None:
            return draft
        upload.state = UploadState.CLEANUP
        # A validating worker may still be writing a derivative after removal.
        upload.upload_deadline = max(upload.upload_deadline, timezone.now())
        upload.save(update_fields=["state", "upload_deadline"])
        later = active.filter(position__gt=upload.position).order_by("position")
        for following in later:
            following.position -= 1
            following.save(update_fields=["position"])
        draft.draft_version += 1
        draft.updated_at = timezone.now()
        draft.save(update_fields=["draft_version", "updated_at"])
        return draft


def _derivative(upload: DraftUpload, store: MediaStore, scan: Callable[[bytes], bool]) -> bytes:
    from PIL import Image

    mime, data = store.read_original(original_key(upload), size=upload.size)
    if (
        mime != upload.mime
        or len(data) != upload.size
        or sha256(data).hexdigest() != upload.checksum
    ):
        raise InvalidPhoto("The object does not match its upload grant")
    try:
        if scan(data) is not True:
            raise InvalidPhoto("The scanner rejected the original")
    except OSError:
        raise StorageUnavailable("Image scanner unavailable") from None
    try:
        with Image.open(BytesIO(data), formats=(FORMATS[mime],)) as image:
            image.verify()
        return sanitize_image(SimpleUploadedFile("original", data, content_type=mime))
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise InvalidPhoto("Image decoding failed") from None


def validate_one(store: MediaStore, scan: Callable[[bytes], bool]) -> bool:
    now = timezone.now()
    lease = now + VALIDATION_LEASE
    with transaction.atomic():
        upload = (
            DraftUpload.objects.select_for_update()
            .filter(
                Q(state=UploadState.PENDING)
                | Q(state=UploadState.VALIDATING, validation_deadline__lte=now)
            )
            .order_by("upload_deadline", "pk")
            .first()
        )
        if upload is None:
            return False
        upload.state = UploadState.VALIDATING
        upload.validation_deadline = lease
        upload.save(update_fields=["state", "validation_deadline"])
    try:
        data = _derivative(upload, store, scan)
        store.write_derivative(derivative_key(upload), data)
        state = UploadState.VALIDATED
    except InvalidPhoto:
        state = UploadState.REJECTED
    with transaction.atomic():
        draft = Draft.objects.select_for_update().get(pk=upload.draft_id)
        applied = DraftUpload.objects.filter(
            pk=upload.pk, state=UploadState.VALIDATING, validation_deadline=lease
        ).update(state=state, validation_deadline=None)
        if applied and state == UploadState.VALIDATED:
            Draft.objects.filter(pk=draft.pk).update(
                draft_version=F("draft_version") + 1, updated_at=timezone.now()
            )
    return True


def clean_one_orphan(store: MediaStore) -> bool:
    """Remove rejected or never-completed uploads after their PUT grant is stale."""
    with transaction.atomic():
        upload = (
            DraftUpload.objects.select_for_update()
            .filter(
                state__in=[UploadState.AWAITING_UPLOAD, UploadState.REJECTED, UploadState.CLEANUP],
                upload_deadline__lte=timezone.now() - CLEANUP_GRACE,
            )
            .order_by("upload_deadline", "pk")
            .first()
        )
        if upload is None:
            return False
        upload.state = UploadState.CLEANUP
        upload.save(update_fields=["state"])
    # Submitted revisions own their snapshot, even after the seller edits the draft.
    if not ListingImage.objects.filter(
        revision__listing_id=upload.draft_id, original_ref=original_key(upload)
    ).exists():
        store.delete_upload(original_key(upload), derivative_key(upload))
    DraftUpload.objects.filter(pk=upload.pk, state=UploadState.CLEANUP).delete()
    return True
