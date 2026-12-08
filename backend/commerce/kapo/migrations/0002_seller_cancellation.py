from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("kapo", "0001_initial")]

    operations = [
        migrations.AddField(
            model_name="order",
            name="hold_release_pending",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="shipment",
            name="last_tracked_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name="order",
            name="status",
            field=models.CharField(
                choices=[
                    ("awaiting_seller", "Awaiting seller confirmation"),
                    ("accepted", "Accepted by seller"),
                    ("declined", "Declined by seller"),
                    ("unavailable", "Item no longer available"),
                    ("cancelled", "Cancelled by seller after acceptance"),
                ],
                default="awaiting_seller",
                max_length=16,
            ),
        ),
        migrations.AlterField(
            model_name="shipment",
            name="registration",
            field=models.CharField(
                choices=[
                    ("not_started", "Not started"),
                    ("submitting", "Submitting to the carrier"),
                    ("registered", "Registered with the carrier"),
                    ("failed", "Rejected by the carrier"),
                    ("unknown", "Carrier outcome unknown"),
                    ("cancelled", "Withdrawn from the carrier"),
                ],
                default="not_started",
                max_length=12,
            ),
        ),
        migrations.RemoveConstraint(model_name="order", name="order_known_states"),
        migrations.AddConstraint(
            model_name="order",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "status__in",
                        ["awaiting_seller", "accepted", "declined", "unavailable", "cancelled"],
                    ),
                    ("carrier__in", ["packeta", "gls"]),
                    ("service__in", ["pickup_point", "locker", "address"]),
                ),
                name="order_known_states",
            ),
        ),
        migrations.RemoveConstraint(model_name="shipment", name="shipment_known_states"),
        migrations.AddConstraint(
            model_name="shipment",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "registration__in",
                        [
                            "not_started",
                            "submitting",
                            "registered",
                            "failed",
                            "unknown",
                            "cancelled",
                        ],
                    ),
                    (
                        "handover__in",
                        ["not_ready", "awaiting_handover", "seller_reported", "carrier_confirmed"],
                    ),
                ),
                name="shipment_known_states",
            ),
        ),
    ]
