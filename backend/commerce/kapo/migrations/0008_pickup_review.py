import django.db.models.deletion
from django.db import migrations, models


def buyers(apps, schema_editor):
    Review = apps.get_model("kapo", "Review")
    for review in Review.objects.select_related("order"):
        review.buyer_id = review.order.buyer_id
        review.save(update_fields=["buyer_id"])


class Migration(migrations.Migration):
    dependencies = [
        ("kapo", "0007_shipment_optional_parcel"),
    ]

    operations = [
        migrations.AddField(
            model_name="review",
            name="buyer_id",
            field=models.UUIDField(null=True),
        ),
        migrations.RunPython(buyers, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="review",
            name="buyer_id",
            field=models.UUIDField(),
        ),
        migrations.AddField(
            model_name="review",
            name="buyer_name",
            field=models.CharField(blank=True, max_length=40),
        ),
        migrations.AddField(
            model_name="review",
            name="conversation_id",
            field=models.UUIDField(blank=True, null=True, unique=True),
        ),
        migrations.AlterField(
            model_name="review",
            name="order",
            field=models.OneToOneField(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="review",
                to="kapo.order",
            ),
        ),
        migrations.AddConstraint(
            model_name="review",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("conversation_id__isnull", True), ("order__isnull", False)),
                    models.Q(("conversation_id__isnull", False), ("order__isnull", True)),
                    _connector="OR",
                ),
                name="review_one_source",
            ),
        ),
    ]
