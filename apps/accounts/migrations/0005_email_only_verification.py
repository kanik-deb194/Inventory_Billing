# Email-only sign-up verification: the SMS code step was removed.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0004_phone_verification"),
    ]

    operations = [
        migrations.DeleteModel(name="PhoneVerification"),
        migrations.RemoveField(model_name="user", name="phone_verified"),
        migrations.AddField(
            model_name="user",
            name="verification_sent_at",
            field=models.DateTimeField(blank=True, editable=False, null=True),
        ),
    ]
