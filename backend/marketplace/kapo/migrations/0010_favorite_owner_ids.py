from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("kapo", "0009_favorite_identity_account")]

    operations = [
        migrations.RemoveConstraint("favorite", "favorite_has_one_owner"),
        migrations.RemoveConstraint("favorite", "favorite_owner_listing"),
        migrations.RemoveConstraint("favorite", "favorite_account_listing"),
        migrations.RemoveIndex("favorite", "favorite_owner_recent"),
        migrations.RemoveIndex("favorite", "favorite_account_recent"),
        migrations.RenameField("favorite", "user_id", "legacy_user_id"),
        migrations.RenameField("favorite", "account_id", "user_id"),
        migrations.AddConstraint(
            "favorite",
            models.UniqueConstraint(
                fields=["legacy_user_id", "listing_id"], name="favorite_owner_listing"
            ),
        ),
        migrations.AddConstraint(
            "favorite",
            models.UniqueConstraint(
                fields=["user_id", "listing_id"], name="favorite_account_listing"
            ),
        ),
        migrations.AddConstraint(
            "favorite",
            models.CheckConstraint(
                condition=models.Q(legacy_user_id__isnull=False, user_id__isnull=True)
                | models.Q(legacy_user_id__isnull=True, user_id__isnull=False),
                name="favorite_has_one_owner",
            ),
        ),
        migrations.AddIndex(
            "favorite",
            models.Index(fields=["legacy_user_id", "-id"], name="favorite_owner_recent"),
        ),
        migrations.AddIndex(
            "favorite",
            models.Index(fields=["user_id", "-id"], name="favorite_account_recent"),
        ),
    ]
