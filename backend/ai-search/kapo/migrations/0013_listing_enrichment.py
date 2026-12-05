import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("kapo", "0012_criteria_publication_age")]
    operations = [
        migrations.CreateModel(
            name="ListingEnrichment",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("revision_id", models.UUIDField()),
                ("model_version", models.CharField(max_length=160)),
                ("tags", models.JSONField(default=list)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "listing",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        to="kapo.listingprojection",
                    ),
                ),
            ],
        ),
    ]
