from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("drafting", "0002_publication"),
    ]

    operations = [
        migrations.AddField(
            model_name="draft",
            name="writing_run",
            field=models.UUIDField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="draft",
            name="writing_since",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
