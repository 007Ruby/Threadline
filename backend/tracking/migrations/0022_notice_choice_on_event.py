"""Any event can need a notice now, so "Not needed" is kept on the event rather than on its variation."""
from django.db import migrations


def move(apps, schema_editor):
    Variation = apps.get_model("tracking", "Variation")
    events = Variation.objects.filter(notice_not_needed=True).values_list("event_id", flat=True)
    apps.get_model("records", "Event").objects.filter(pk__in=list(events)).update(notice_not_needed=True)


class Migration(migrations.Migration):
    dependencies = [("tracking", "0021_variation_details"), ("records", "0038_event_aware")]

    operations = [migrations.RunPython(move, migrations.RunPython.noop)]
