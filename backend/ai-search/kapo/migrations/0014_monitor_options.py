from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("kapo", "0013_listing_enrichment")]
    operations = [
        migrations.AddField(model_name="savedsearch", name=name, field=models.JSONField(null=True))
        for name in ("channels", "reference")
    ]
