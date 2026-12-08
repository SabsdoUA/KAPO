"""Restore the revision-ownership guards that SQLite lost in 0014.

SQLite applies AddField on kapo_listing by rebuilding the table, which drops the triggers
that 0006 created on it. PostgreSQL keeps them, so this migration changes only SQLite.
"""

from django.db import migrations

POINTER_TRIGGER = "supply_listing_revision_ownership"


def restore_guards(apps, schema_editor):
    if schema_editor.connection.vendor != "sqlite":
        return
    foreign_revision = " OR ".join(
        f"(NEW.{column} IS NOT NULL AND NOT EXISTS ("
        f"SELECT 1 FROM kapo_listingrevision WHERE id = NEW.{column} AND listing_id = NEW.id))"
        for column in ("published_revision_id", "pending_revision_id")
    )
    for event in ("INSERT", "UPDATE"):
        schema_editor.execute(
            f"CREATE TRIGGER IF NOT EXISTS {POINTER_TRIGGER}_{event.lower()} "
            f"BEFORE {event} ON kapo_listing WHEN {foreign_revision} "
            "BEGIN SELECT RAISE(ABORT, 'Revision belongs to another listing'); END"
        )


class Migration(migrations.Migration):
    dependencies = [("kapo", "0015_listing_public_recent")]

    operations = [migrations.RunPython(restore_guards, migrations.RunPython.noop)]
