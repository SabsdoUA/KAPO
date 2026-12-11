from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("kapo", "0002_direct_chat_and_system_inbox"),
    ]

    operations = [
        migrations.AddField(
            model_name="message",
            name="moderation",
            field=models.JSONField(blank=True, default=dict),
        ),
    ]
