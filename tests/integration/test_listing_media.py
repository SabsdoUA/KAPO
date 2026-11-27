"""Check owner boundaries, image validation and cleanup with disposable objects."""

from test_listing_lifecycle import run_probe


def test_draft_uploads_require_matching_bytes_and_publish_only_clean_derivatives():
    run_probe(
        """
from datetime import timedelta
from hashlib import sha256
from io import BytesIO

from django.utils import timezone
from PIL import Image, PngImagePlugin
from kapo.media import (
    CLEANUP_GRACE, StorageUnavailable, clean_one_orphan, complete_upload, derivative_key,
    grant_upload, original_key, validate_one,
)
from kapo.models import Draft, DraftUpload, DraftUploadState as State, Listing


class MemoryStore:
    def __init__(self):
        self.originals = {}
        self.derivatives = {}
        self.grants = {}

    def sign_upload(self, key, **requirements):
        self.grants[key] = requirements
        return f"https://local.invalid/upload/{key}"

    def read_original(self, key, *, size):
        return self.originals[key]

    def write_derivative(self, key, data):
        self.derivatives[key] = data

    def delete_upload(self, key, derivative):
        self.originals.pop(key, None)
        self.derivatives.pop(derivative, None)


draft = Draft.objects.create(
    listing=Listing.objects.create(seller_id=seller, category_id=category.pk), owner_id=seller
)
store = MemoryStore()


def request(data, mime="image/png", owner=seller):
    return grant_upload(
        owner, draft.pk, store, mime=mime, size=len(data), checksum=sha256(data).hexdigest()
    )


buffer = BytesIO()
metadata = PngImagePlugin.PngInfo()
metadata.add_text("Comment", "fixture metadata must not survive")
Image.new("RGB", (20, 12), "blue").save(buffer, format="PNG", pnginfo=metadata)
data = buffer.getvalue()
problem(404, lambda: request(data, owner=uuid4()))
grant = request(data)
upload = DraftUpload.objects.get(pk=grant.image_id)
key = original_key(upload)
assert store.grants[key] == {
    "mime": "image/png", "size": len(data), "checksum": sha256(data).hexdigest(), "ttl": 300
}
store.originals[key] = ("image/png", data)
problem(404, lambda: complete_upload(uuid4(), draft.pk, upload.pk))
assert complete_upload(seller, draft.pk, upload.pk).state == State.PENDING


def offline_scanner(_):
    raise OSError("Scanner fixture unavailable")


try:
    validate_one(store, offline_scanner)
except StorageUnavailable:
    pass
else:
    raise AssertionError("A scanner outage must be retryable")
assert not store.derivatives
DraftUpload.objects.filter(pk=upload.pk).update(validation_deadline=timezone.now())
assert validate_one(store, lambda candidate: candidate == data)
upload.refresh_from_db()
assert upload.state == State.VALIDATED
draft.refresh_from_db()
assert draft.draft_version == 1
clean = store.derivatives[derivative_key(upload)]
assert b"fixture metadata" not in clean
with Image.open(BytesIO(clean)) as photo:
    assert photo.size == (20, 12) and photo.format == "JPEG"

for declared, stored, scanner in (
    (data, b"tampered", lambda _: True),
    (b"not a png", b"not a png", lambda _: True),
    (data, data, lambda _: False),
):
    rejected = DraftUpload.objects.get(pk=request(declared).image_id)
    store.originals[original_key(rejected)] = ("image/png", stored)
    complete_upload(seller, draft.pk, rejected.pk)
    assert validate_one(store, scanner)
    rejected.refresh_from_db()
    assert rejected.state == State.REJECTED
    assert derivative_key(rejected) not in store.derivatives

while DraftUpload.objects.count() < 10:
    request(data)
problem(422, lambda: request(data))
DraftUpload.objects.exclude(pk=upload.pk).update(
    upload_deadline=timezone.now() - CLEANUP_GRACE - timedelta(seconds=1)
)
while clean_one_orphan(store):
    pass
assert list(DraftUpload.objects.values_list("state", flat=True)) == [State.VALIDATED]
assert list(store.originals) == [key]
assert list(store.derivatives) == [derivative_key(upload)]
"""
    )
