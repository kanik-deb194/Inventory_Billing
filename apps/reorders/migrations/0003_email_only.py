# Supplier notifications are email only now (SMS and the dev inbox were removed).

from django.db import migrations, models


def drop_sms_notifications(apps, schema_editor):
    SupplierNotification = apps.get_model("reorders", "SupplierNotification")
    SupplierNotification.objects.filter(channel="sms").delete()


class Migration(migrations.Migration):

    dependencies = [
        ("reorders", "0002_suppliernotification_delivered_and_more"),
    ]

    operations = [
        migrations.RunPython(drop_sms_notifications, migrations.RunPython.noop),
        migrations.RemoveField(model_name="suppliernotification", name="channel"),
        migrations.RemoveField(model_name="suppliernotification", name="simulated"),
        migrations.AlterField(
            model_name="suppliernotification",
            name="delivered",
            field=models.BooleanField(default=False, help_text="Accepted by the mail server."),
        ),
    ]
