from django.db import migrations, models
from django.utils import timezone


class Migration(migrations.Migration):
    dependencies = [("kapo", "0004_saved_match_sources")]
    operations = [
        migrations.AddField(
            model_name="notification",
            name="created_at",
            field=models.DateTimeField(default=timezone.now),
        ),
    ]
