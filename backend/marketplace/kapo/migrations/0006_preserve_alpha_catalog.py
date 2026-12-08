"""Copy Alpha catalog facts without granting transactional authority."""

from django.db import migrations

REVISION_CONTENT = (
    "id",
    "listing_id",
    "revision_number",
    "title",
    "description",
    "price_cents",
    "condition",
    "location",
    "attributes",
    "fulfillment_options",
)
REVISION_TRIGGER = "supply_revision_content_immutable"
POINTER_TRIGGER = "supply_listing_revision_ownership"
CATEGORY_TRIGGER = "supply_category_acyclic"


def copy_legacy_rows(apps, schema_editor):
    alias = schema_editor.connection.alias
    old_category = apps.get_model("kapo", "DemoCategory").objects.using(alias)
    old_listing = apps.get_model("kapo", "DemoListing").objects.using(alias)
    categories = apps.get_model("kapo", "Category").objects.using(alias)
    listings = apps.get_model("kapo", "Listing").objects.using(alias)
    revisions = apps.get_model("kapo", "ListingRevision").objects.using(alias)

    for category in old_category.iterator():
        categories.get_or_create(pk=category.pk, defaults={"labels": category.labels})
    for row in old_listing.select_related("alphapublication").iterator():
        publication = getattr(row, "alphapublication", None)
        listing, _ = listings.get_or_create(
            pk=row.pk,
            defaults={
                "legacy_source_id": row.pk,
                "category_id": row.category_id,
                "created_at": row.created_at,
                "visibility": "hidden",
                "inventory_state": "unavailable",
            },
        )
        if listing.legacy_source_id != row.pk:
            continue
        revisions.get_or_create(
            pk=row.revision_id,
            defaults={
                "listing_id": row.pk,
                "revision_number": 1,
                "title": row.title,
                "description": row.description,
                "price_cents": row.cents,
                "condition": publication.condition if publication is not None else None,
                "location": row.location,
                "attributes": publication.attributes if publication is not None else {},
                "fulfillment_options": [
                    mode for mode in ("pickup", "shipping") if getattr(publication, mode, False)
                ],
                "moderation_state": "unreviewed",
            },
        )


def add_guards(apps, schema_editor):
    vendor = schema_editor.connection.vendor
    foreign_revision = " OR ".join(
        f"(NEW.{column} IS NOT NULL AND NOT EXISTS ("
        f"SELECT 1 FROM kapo_listingrevision WHERE id = NEW.{column} AND listing_id = NEW.id))"
        for column in ("published_revision_id", "pending_revision_id")
    )
    category_cycle = """
        EXISTS (
            WITH RECURSIVE ancestors(id) AS (
                SELECT NEW.parent_id
                UNION
                SELECT category.parent_id FROM kapo_category AS category
                JOIN ancestors ON category.id = ancestors.id
                WHERE category.parent_id IS NOT NULL
            )
            SELECT 1 FROM ancestors WHERE id = NEW.id
        )
    """
    if vendor == "postgresql":
        changed = " OR ".join(f"NEW.{col} IS DISTINCT FROM OLD.{col}" for col in REVISION_CONTENT)
        for name, table, event, predicate, message in (
            (REVISION_TRIGGER, "kapo_listingrevision", "UPDATE", changed, "Immutable revision"),
            (
                POINTER_TRIGGER,
                "kapo_listing",
                "INSERT OR UPDATE",
                foreign_revision,
                "Revision belongs to another listing",
            ),
        ):
            schema_editor.execute(
                f"CREATE FUNCTION {name}() RETURNS trigger LANGUAGE plpgsql AS $$ "
                f"BEGIN IF {predicate} THEN RAISE EXCEPTION '{message}' USING ERRCODE = '23514'; "
                "END IF; RETURN NEW; END; $$"
            )
            schema_editor.execute(
                f"CREATE TRIGGER {name} BEFORE {event} ON {table} "
                f"FOR EACH ROW EXECUTE FUNCTION {name}()"
            )
        schema_editor.execute(
            f"CREATE FUNCTION {CATEGORY_TRIGGER}() RETURNS trigger LANGUAGE plpgsql AS $$ "
            "BEGIN IF NEW.parent_id IS NOT NULL THEN "
            "PERFORM pg_advisory_xact_lock(hashtext('kapo.marketplace.category-hierarchy')); "
            f"IF {category_cycle} THEN "
            "RAISE EXCEPTION 'Category hierarchy cycle' USING ERRCODE = '23514'; "
            "END IF; END IF; RETURN NEW; END; $$"
        )
        schema_editor.execute(
            f"CREATE TRIGGER {CATEGORY_TRIGGER} BEFORE INSERT OR UPDATE OF parent_id "
            f"ON kapo_category FOR EACH ROW EXECUTE FUNCTION {CATEGORY_TRIGGER}()"
        )
    elif vendor == "sqlite":
        changed = " OR ".join(f"NEW.{col} IS NOT OLD.{col}" for col in REVISION_CONTENT)
        schema_editor.execute(
            f"CREATE TRIGGER {REVISION_TRIGGER} BEFORE UPDATE ON kapo_listingrevision "
            f"WHEN {changed} BEGIN SELECT RAISE(ABORT, 'Immutable revision'); END"
        )
        for event in ("INSERT", "UPDATE"):
            schema_editor.execute(
                f"CREATE TRIGGER {POINTER_TRIGGER}_{event.lower()} BEFORE {event} ON kapo_listing "
                f"WHEN {foreign_revision} "
                "BEGIN SELECT RAISE(ABORT, 'Revision belongs to another listing'); END"
            )
            parent_event = "UPDATE OF parent_id" if event == "UPDATE" else event
            schema_editor.execute(
                f"CREATE TRIGGER {CATEGORY_TRIGGER}_{event.lower()} BEFORE {parent_event} "
                f"ON kapo_category WHEN NEW.parent_id IS NOT NULL AND {category_cycle} "
                "BEGIN SELECT RAISE(ABORT, 'Category hierarchy cycle'); END"
            )


def drop_guards(apps, schema_editor):
    vendor = schema_editor.connection.vendor
    if vendor == "postgresql":
        schema_editor.execute(f"DROP TRIGGER {REVISION_TRIGGER} ON kapo_listingrevision")
        schema_editor.execute(f"DROP TRIGGER {POINTER_TRIGGER} ON kapo_listing")
        schema_editor.execute(f"DROP TRIGGER {CATEGORY_TRIGGER} ON kapo_category")
        for name in (REVISION_TRIGGER, POINTER_TRIGGER, CATEGORY_TRIGGER):
            schema_editor.execute(f"DROP FUNCTION {name}()")
    elif vendor == "sqlite":
        for name in (
            REVISION_TRIGGER,
            f"{POINTER_TRIGGER}_update",
            f"{POINTER_TRIGGER}_insert",
            f"{CATEGORY_TRIGGER}_update",
            f"{CATEGORY_TRIGGER}_insert",
        ):
            # A later SQLite table rebuild can already have dropped the listing triggers.
            schema_editor.execute(f"DROP TRIGGER IF EXISTS {name}")


class Migration(migrations.Migration):
    dependencies = [("kapo", "0005_supply_listing_models")]

    operations = [
        # Older app code ignores the new tables. Keep copied facts on a code rollback.
        migrations.RunPython(copy_legacy_rows, migrations.RunPython.noop),
        migrations.RunPython(add_guards, drop_guards),
    ]
