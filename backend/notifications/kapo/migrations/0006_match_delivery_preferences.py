from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("kapo", "0005_notification_created_at")]
    operations = [
        migrations.AddField(
            model_name="notificationpreferences",
            name="match_frequency",
            field=models.CharField(
                choices=[
                    ("instant", "Instant"),
                    ("hourly", "Every hour"),
                    ("daily", "Once a day"),
                ],
                default="instant",
                max_length=7,
            ),
        ),
        migrations.AddField(
            model_name="notificationpreferences",
            name="in_app_enabled",
            field=models.BooleanField(default=True),
        ),
    ]
