"""A variation's file becomes the event itself."""
from django.db import migrations


def files_become_events(apps, schema_editor):
    Event, Variation = apps.get_model("records", "Event"), apps.get_model("tracking", "Variation")
    Event.objects.filter(is_variation=True).update(type="variation")
    Event.objects.filter(pk__in=Variation.objects.exclude(closed_on=None).values("file_id")).update(status="closed")
    Variation.objects.filter(file=None).delete()


class Migration(migrations.Migration):
    dependencies = [("records", "0035_event_types"), ("tracking", "0019_dispute_ended")]

    operations = [migrations.RunPython(files_become_events, migrations.RunPython.noop)]
