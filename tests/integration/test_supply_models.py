"""Check Marketplace schema compatibility without modifying the active catalog."""

import os
import subprocess
import sys
from pathlib import Path


def test_supply_migration_preserves_catalog_and_enforces_revision_ownership():
    root = Path(__file__).resolve().parents[2]
    paths = (root / "backend/marketplace", root / "packages/service-support")
    result = subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), "sqlite"],
        env={**os.environ, "PYTHONPATH": os.pathsep.join(map(str, paths))},
        cwd=root,
        capture_output=True,
        text=True,
        timeout=45,
    )
    assert result.returncode == 0, result.stderr
    assert "supply schema passed" in result.stdout


def run_probe(engine: str) -> None:
    from uuid import uuid4

    import django
    from django.conf import settings
    from django.core.management import call_command
    from django.db import IntegrityError, connection, transaction
    from kapo_support.service import service_settings

    if engine == "postgresql":
        options = service_settings("marketplace", os.environ)
        target = options["DATABASES"]["default"]
        if os.environ["APP_ENV"] not in {"local", "test"} or target["HOST"] != "postgres":
            raise RuntimeError("The PostgreSQL migration probe requires the local owner database")
    elif engine == "sqlite":
        options = {
            "SECRET_KEY": "disposable-marketplace-migration-fixture",
            "INSTALLED_APPS": ["kapo", "kapo_support"],
            "DATABASES": {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}},
            "DEFAULT_AUTO_FIELD": "django.db.models.BigAutoField",
            "USE_TZ": True,
        }
    else:
        raise ValueError("Select a supported migration probe backend")
    settings.configure(**options)
    django.setup()

    schema = connection.ops.quote_name(f"supply_probe_{uuid4().hex}")
    if engine == "postgresql":
        with connection.cursor() as cursor:
            cursor.execute(f"CREATE SCHEMA {schema}")
            cursor.execute(f"SET search_path TO {schema}")
    try:
        verify_models(call_command, IntegrityError, transaction)
    finally:
        if engine == "postgresql":
            with connection.cursor() as cursor:
                cursor.execute("SET search_path TO public")
                cursor.execute(f"DROP SCHEMA {schema} CASCADE")
        connection.close()
    print("supply schema passed")


def verify_models(call_command, integrity_error, transaction) -> None:
    from uuid import uuid4

    from django.core.exceptions import ValidationError
    from django.utils import timezone
    from kapo.models import (
        AlphaPublication,
        Category,
        DemoCategory,
        DemoListing,
        InventoryState,
        Listing,
        ListingRevision,
        ModerationState,
        Visibility,
    )

    def denied(query):
        try:
            with transaction.atomic():
                query()
        except integrity_error:
            return
        raise AssertionError("Database accepted an invalid write")

    call_command("migrate", "kapo", "0004", verbosity=0)
    category = DemoCategory.objects.create(pk=uuid4(), labels={"en": "Tables", "sk": "Stoly"})
    listing = DemoListing.objects.create(
        pk=uuid4(),
        category=category,
        revision_id=uuid4(),
        title="Oak table",
        cents=30000,
        location="Bratislava",
        description="Alpha catalog example",
        image="/catalog/oak.webp",
        seller="Alpha",
        seller_id=uuid4(),
        created_at=timezone.now(),
        popularity=0,
        position=1,
    )
    AlphaPublication.objects.create(
        listing=listing,
        condition="used",
        attributes={"material": "oak"},
        pickup=True,
        shipping=False,
    )
    call_command("migrate", verbosity=0)
    call_command("makemigrations", "kapo", check=True, dry_run=True, verbosity=0)
    imported = Listing.objects.get(pk=listing.pk)
    archived = imported.revisions.get()
    assert imported.legacy_source_id == listing.pk and imported.seller_id is None
    assert imported.visibility == Visibility.HIDDEN
    assert imported.inventory_state == InventoryState.UNAVAILABLE
    assert imported.published_revision_id is None and imported.pending_revision_id is None
    assert archived.pk == listing.revision_id and archived.title == listing.title
    assert archived.moderation_state == ModerationState.UNREVIEWED
    assert archived.fulfillment_options == ["pickup"] and archived.attributes == {"material": "oak"}
    assert DemoListing.objects.get(pk=listing.pk).title == listing.title

    root = Category.objects.get(pk=category.pk)
    child = Category.objects.create(labels={"en": "Desks", "sk": "Písacie stoly"}, parent=root)
    denied(lambda: Category.objects.filter(pk=root.pk).update(parent=child))
    root.parent = child
    try:
        root.full_clean()
    except ValidationError as error:
        assert set(error.error_dict) == {"parent"}
    else:
        raise AssertionError("Category validation accepted a hierarchy cycle")

    owner_listing = Listing.objects.create(seller_id=uuid4(), category=root)
    foreign_listing = Listing.objects.create(seller_id=uuid4(), category=root)
    revision = ListingRevision.objects.create(
        listing=owner_listing,
        revision_number=1,
        title="New draft",
        description="Exact submitted content",
        price_cents=12000,
        condition="used",
        location="Bratislava",
        fulfillment_options=["pickup"],
    )
    denied(lambda: ListingRevision.objects.filter(pk=revision.pk).update(title="Rewritten"))
    denied(lambda: Listing.objects.filter(pk=foreign_listing.pk).update(pending_revision=revision))
    Listing.objects.filter(pk=owner_listing.pk).update(pending_revision=revision)
    ListingRevision.objects.filter(pk=revision.pk).update(moderation_state=ModerationState.APPROVED)
    revision.refresh_from_db()
    assert revision.title == "New draft" and revision.moderation_state == ModerationState.APPROVED

    call_command("migrate", "kapo", "0005", verbosity=0)
    call_command("migrate", verbosity=0)
    assert Listing.objects.filter(pk=imported.pk).count() == 1
    denied(lambda: ListingRevision.objects.filter(pk=revision.pk).update(title="Rewritten"))
    verify_publication(root)


def verify_publication(category):
    from uuid import uuid4

    from django.utils import timezone
    from kapo.drafts import create_draft, save_draft
    from kapo.models import DraftUpload, DraftUploadState
    from kapo.publication import apply_moderation, confirmation_hash, listing_state, submit_draft
    from kapo.supply_catalog import public_items, render_items

    seller = uuid4()
    draft = create_draft(seller, category_id=category.pk, description="Solid table")
    fields = {
        "title": "Fixture table",
        "location": "Bratislava",
        "price": {"currency": "EUR", "amount_cents": 30000},
        "condition": "used",
        "fulfillment_options": ["pickup"],
    }
    draft = save_draft(
        seller, draft.pk, str(draft.draft_version), fields=fields, confirmed_fields=["price"]
    )
    DraftUpload.objects.create(
        draft=draft,
        mime="image/png",
        size=64,
        checksum="a" * 64,
        position=0,
        state=DraftUploadState.VALIDATED,
        upload_deadline=timezone.now(),
    )
    revision = submit_draft(
        seller,
        draft.pk,
        str(draft.draft_version),
        confirmed_revision_hash=confirmation_hash(draft),
        explicit_confirmation=True,
    )
    assert listing_state(draft.pk).review_pending
    assert not listing_state(draft.pk).purchase_eligible
    assert apply_moderation(uuid4(), revision.pk, outcome="approved", version=1)
    state = listing_state(draft.pk)
    assert state.published_revision_id == revision.pk and state.purchase_eligible
    items = render_items(list(public_items(category.pk, "newest")))
    assert items[0]["id"] == str(draft.pk) and items[0]["title"] == "Fixture table"


if __name__ == "__main__":
    run_probe(sys.argv[1])
