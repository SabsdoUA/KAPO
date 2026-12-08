import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("kapo", "0013_draft_photo_removal")]
    operations = [
        migrations.AddField(
            model_name="listing",
            name="seller_marked_sold",
            field=models.BooleanField(default=False),
        ),
        migrations.CreateModel(
            name="ListingView",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("day", models.DateField()),
                ("viewer", models.CharField(max_length=64)),
                (
                    "listing",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="views",
                        to="kapo.listing",
                    ),
                ),
            ],
            options={
                "indexes": [models.Index(fields=["listing", "day"], name="listing_view_daily")],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("listing", "day", "viewer"),
                        name="listing_view_unique_daily_viewer",
                    )
                ],
            },
        ),
    ]
