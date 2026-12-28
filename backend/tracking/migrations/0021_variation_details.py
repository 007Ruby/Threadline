"""What the event already says is dropped from the variation, and its own link takes the name."""
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("records", "0035_event_types"), ("tracking", "0020_variations_are_events")]

    operations = [
        migrations.RemoveField("variation", "event"),
        migrations.RenameField("variation", "file", "event"),
        migrations.AlterField("variation", "event", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="variation", to="records.event")),
        migrations.RemoveField("variation", "title"),
        migrations.RemoveField("variation", "description"),
        migrations.RemoveField("variation", "closed_by"),
        migrations.RemoveField("variation", "closed_on"),
        migrations.AddField("variation", "settled_notice", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to="tracking.issue")),
    ]
