from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0005_microsoft_identity"),
        ("projects", "0006_mailbox_per_member"),
        ("records", "0020_remove_old_drafting"),
    ]

    operations = [
        migrations.AddIndex(
            model_name="emaildetail",
            index=models.Index(
                fields=["mailbox", "internet_message_id"],
                name="email_message_id_lookup",
            ),
        ),
    ]
