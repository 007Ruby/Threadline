"""Every file that was a variation is now an event with that type, so the mark for it goes."""
from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("records", "0035_event_types"), ("tracking", "0020_variations_are_events")]

    operations = [migrations.RemoveField("event", "is_variation")]
