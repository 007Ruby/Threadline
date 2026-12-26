from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("tracking", "0013_claim_agreed"),
    ]

    operations = [
        migrations.AddField(
            model_name="sentrecord",
            name="chase_on",
            field=models.DateField(blank=True, null=True),
        ),
    ]
