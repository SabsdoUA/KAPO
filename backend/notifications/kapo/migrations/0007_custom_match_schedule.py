import datetime

from django.db import migrations, models


def rename(old, new):
    def apply(apps, _schema_editor):
        apps.get_model("kapo", "NotificationPreferences").objects.filter(
            match_frequency=old
        ).update(match_frequency=new)

    return apply


class Migration(migrations.Migration):
    dependencies = [("kapo", "0006_match_delivery_preferences")]
    operations = [
        migrations.AlterField(
            model_name="notificationpreferences",
            name="match_frequency",
            field=models.CharField(
                choices=[
                    ("instant", "Instant"),
                    ("interval", "Custom interval"),
                    ("daily", "Once a day"),
                ],
                default="instant",
                max_length=8,
            ),
        ),
        migrations.AddField(
            model_name="notificationpreferences",
            name="match_interval_minutes",
            field=models.PositiveSmallIntegerField(default=60),
        ),
        migrations.AddField(
            model_name="notificationpreferences",
            name="match_time",
            field=models.TimeField(default=datetime.time(8, 0)),
        ),
        # "Every hour" becomes a custom interval with the default 60 minutes.
        migrations.RunPython(rename("hourly", "interval"), rename("interval", "hourly")),
    ]
