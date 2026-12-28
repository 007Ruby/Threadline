from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("records", "0037_type_change_card")]

    operations = [
        migrations.AddField("event", "aware_on", models.DateField(blank=True, null=True)),
        migrations.AddField("event", "notice_not_needed", models.BooleanField(default=False)),
        migrations.AddField("event", "first_step_not_needed", models.BooleanField(default=False)),
    ]
