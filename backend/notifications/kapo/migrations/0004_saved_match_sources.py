from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("kapo", "0003_chat_delivery")]

    operations = [
        migrations.AddField(
            model_name="savedmatchorigin",
            name="source_searches",
            field=models.JSONField(default=list),
        ),
    ]
