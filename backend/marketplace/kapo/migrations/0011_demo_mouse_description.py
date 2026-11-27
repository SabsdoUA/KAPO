"""Make the existing Alpha mouse description searchable in both catalog languages."""

from django.db import migrations

ORIGINAL = (
    "Kompaktné telo s dvoma bočnými tlačidlami. "
    "Citlivosť môžeš meniť samostatným tlačidlom za kolieskom."
)
DESCRIPTION = "Bezdrôtová herná myš / Wireless gaming mouse. " + ORIGINAL


def update_demo_description(apps, schema_editor):
    demo = apps.get_model("kapo", "DemoListing")
    demo.objects.using(schema_editor.connection.alias).filter(
        pk="6a6801b2-896d-5767-9c89-5880366ae890",
        description=ORIGINAL,
    ).update(description=DESCRIPTION)


class Migration(migrations.Migration):
    dependencies = [("kapo", "0010_favorite_owner_ids")]
    operations = [migrations.RunPython(update_demo_description, migrations.RunPython.noop)]
