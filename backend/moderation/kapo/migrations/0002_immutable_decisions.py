from django.db import migrations


def add_guard(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute(
            "CREATE FUNCTION moderation_decision_immutable() RETURNS trigger LANGUAGE plpgsql "
            "AS $$ BEGIN RAISE EXCEPTION 'Immutable moderation decision' USING ERRCODE = '23514'; "
            "END; $$"
        )
        schema_editor.execute(
            "CREATE TRIGGER moderation_decision_immutable BEFORE UPDATE OR DELETE ON kapo_decision "
            "FOR EACH ROW EXECUTE FUNCTION moderation_decision_immutable()"
        )
    elif schema_editor.connection.vendor == "sqlite":
        for action in ("UPDATE", "DELETE"):
            schema_editor.execute(
                f"CREATE TRIGGER moderation_decision_immutable_{action.lower()} "
                f"BEFORE {action} ON kapo_decision "
                "BEGIN SELECT RAISE(ABORT, 'Immutable moderation decision'); END"
            )


def drop_guard(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute("DROP TRIGGER moderation_decision_immutable ON kapo_decision")
        schema_editor.execute("DROP FUNCTION moderation_decision_immutable()")
    elif schema_editor.connection.vendor == "sqlite":
        for action in ("update", "delete"):
            schema_editor.execute(f"DROP TRIGGER moderation_decision_immutable_{action}")


class Migration(migrations.Migration):
    dependencies = [("kapo", "0001_moderation_cases")]
    operations = [migrations.RunPython(add_guard, drop_guard)]
