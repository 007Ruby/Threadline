from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0003_staff_flag"),
        ("assistant", "0004_private_sources"),
        ("contracts", "0002_contract_parts"),
        ("records", "0019_drafts"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="citation",
            name="citation_has_one_output",
        ),
        migrations.RemoveField(
            model_name="chatmessage",
            name="draft",
        ),
        migrations.AddConstraint(
            model_name="citation",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("chat_message__isnull", False), ("suggestion__isnull", True)
                    ),
                    models.Q(
                        ("chat_message__isnull", True), ("suggestion__isnull", False)
                    ),
                    _connector="OR",
                ),
                name="citation_has_one_output",
            ),
        ),
        migrations.RemoveField(
            model_name="citation",
            name="document_version",
        ),
    ]
