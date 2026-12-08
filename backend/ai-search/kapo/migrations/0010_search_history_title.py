from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("kapo", "0009_search_history"),
    ]

    operations = [
        migrations.AddField(
            model_name="searchsession",
            name="history_title",
            field=models.CharField(blank=True, default="", max_length=120),
        ),
    ]
