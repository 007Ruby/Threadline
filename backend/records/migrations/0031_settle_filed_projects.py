"""Emails already filed under an event have a project, so they stop waiting in Choose a project."""
from django.db import migrations


def settle(apps, schema_editor):
    Item = apps.get_model("records", "Item")
    Link = apps.get_model("records", "ItemEventLink")
    filed = Link.objects.filter(unlinked_at__isnull=True).values("item_id")
    Item.objects.filter(project_unsure=True, pk__in=filed).update(project_unsure=False)


class Migration(migrations.Migration):
    dependencies = [("records", "0030_stays_event")]
    operations = [migrations.RunPython(settle, migrations.RunPython.noop)]
