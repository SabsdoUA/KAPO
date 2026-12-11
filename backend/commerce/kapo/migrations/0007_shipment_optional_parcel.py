from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("kapo", "0006_review"),
    ]

    operations = [
        migrations.AlterField(
            model_name="shipment",
            name=name,
            field=models.PositiveIntegerField(blank=True, null=True),
        )
        for name in ("weight_g", "length_cm", "width_cm", "height_cm")
    ]
