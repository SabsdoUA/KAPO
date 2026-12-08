from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("kapo", "0012_bounded_moderation")]
    operations = [
        migrations.RemoveConstraint(
            model_name="draftupload",
            name="draft_upload_unique_position",
        ),
        migrations.AddConstraint(
            model_name="draftupload",
            constraint=models.UniqueConstraint(
                fields=("draft", "position"),
                condition=~models.Q(state="cleanup"),
                name="draft_upload_unique_position",
            ),
        ),
    ]
