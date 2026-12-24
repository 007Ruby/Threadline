from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0004_company_email_domains"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="entra_tenant_id",
            field=models.CharField(blank=True, max_length=64, null=True),
        ),
        migrations.AlterField(
            model_name="user",
            name="entra_user_id",
            field=models.CharField(blank=True, max_length=64, null=True),
        ),
        migrations.AddConstraint(
            model_name="user",
            constraint=models.UniqueConstraint(
                condition=models.Q(("entra_user_id__isnull", False)),
                fields=("entra_tenant_id", "entra_user_id"),
                name="one_user_per_microsoft_account",
            ),
        ),
    ]
