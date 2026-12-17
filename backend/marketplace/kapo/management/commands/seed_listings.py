"""Seed recognized synthetic submissions through the local Marketplace workflow."""

import os
from datetime import timedelta
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from PIL import Image

from ...drafts import save_draft
from ...media import derivative_key, original_key
from ...media_store import ORIGINALS, configured_store
from ...models import Category, Draft, DraftUpload, DraftUploadState, Listing
from ...publication import confirmation_hash, submit_draft


class Command(BaseCommand):
    help = "Create approved, rejected and pending candidates for local testing."

    def handle(self, *args, **options):
        if (
            os.environ.get("APP_ENV") != "local"
            or os.environ.get("PROVIDER_MODE") != "fake"
            or os.environ.get("KAPO_TEST_FIXTURES") != "1"
        ):
            raise CommandError("Supply fixtures require the isolated TestStack profile.")
        store = configured_store()
        seller = uuid5(NAMESPACE_URL, "https://kapo.invalid/fixtures/identity/seller-one")
        category, _ = Category.objects.get_or_create(
            pk=uuid5(NAMESPACE_URL, "https://kapo.invalid/fixtures/supply/category"),
            defaults={"labels": {"en": "Test furniture", "sk": "Testovací nábytok"}},
        )
        # The offer used by the two demo scenarios in README.md: sold with delivery.
        demo_photo = Path(__file__).resolve().parents[2] / "fixtures/demo_backpack.webp"
        demo = {
            "title": "Turistický batoh s výbavou",
            "description": "Batoh 60 l, turistické topánky a karimatka. Ukážkový inzerát.",
            "category_id": "7bbb0dc2-99e3-544b-9694-335a1a694b1d",
            "location": "Košice",
            "price": {"currency": "EUR", "amount_cents": 4500},
            "fulfillment_options": ["shipping"],
        }
        for label, photo, content in (
            ("approved", "#8d623d", {"title": "Fixture · wooden desk"}),
            ("rejected", "#613945", {"title": "Fixture · mismatched item"}),
            ("pending", "#4c6859", {"title": "Fixture · reading chair"}),
            ("demo", demo_photo, demo),
        ):
            fixture = f"https://kapo.invalid/fixtures/supply/{label}"
            listing_id = uuid5(NAMESPACE_URL, fixture)
            with transaction.atomic():
                listing, _ = Listing.objects.get_or_create(
                    pk=listing_id,
                    defaults={
                        "seller_id": seller,
                        "category_id": content.get("category_id", category.pk),
                    },
                )
                if listing.seller_id != seller:
                    raise CommandError("The fixture identifier is already occupied.")
                if listing.revisions.exists():
                    continue
                draft, _ = Draft.objects.get_or_create(
                    listing=listing, defaults={"owner_id": seller, "proposed_content": {}}
                )
                draft = save_draft(
                    seller,
                    draft.pk,
                    str(draft.draft_version),
                    fields={
                        "description": "Synthetic local moderation fixture.",
                        "category_id": str(category.pk),
                        "location": "Bratislava",
                        "price": {"currency": "EUR", "amount_cents": 3000},
                        "condition": "used",
                        "fulfillment_options": ["pickup"],
                        **content,
                    },
                    confirmed_fields=["price"],
                )
                buffer = BytesIO()
                image = (
                    Image.open(photo).convert("RGB")
                    if isinstance(photo, Path)
                    else Image.new("RGB", (320, 240), photo)
                )
                image.save(buffer, format="JPEG")
                data = buffer.getvalue()
                upload, _ = DraftUpload.objects.get_or_create(
                    pk=uuid5(NAMESPACE_URL, f"{fixture}/photo"),
                    defaults={
                        "draft": draft,
                        "mime": "image/jpeg",
                        "size": len(data),
                        "checksum": sha256(data).hexdigest(),
                        "position": 0,
                        "state": DraftUploadState.VALIDATED,
                        "upload_deadline": timezone.now() + timedelta(minutes=5),
                    },
                )
                store.objects.put_object(
                    Bucket=ORIGINALS, Key=original_key(upload), Body=data, ContentType="image/jpeg"
                )
                store.write_derivative(derivative_key(upload), data)
                submit_draft(
                    seller,
                    draft.pk,
                    str(draft.draft_version),
                    confirmed_revision_hash=confirmation_hash(draft),
                    explicit_confirmation=True,
                    idempotency_key=f"seed-{label}",
                )
