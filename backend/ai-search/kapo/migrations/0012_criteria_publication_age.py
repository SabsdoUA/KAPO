from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("kapo", "0011_lexical_index")]
    operations = [
        migrations.AddField(
            model_name="searchcriteria",
            name="published_within_days",
            field=models.PositiveSmallIntegerField(blank=True, null=True),
        ),
        migrations.AddIndex(
            model_name="listingprojection",
            index=models.Index(fields=["eligible", "created_at"], name="search_recent_listings"),
        ),
    ]
