from django.db import migrations


def add_files(apps, schema_editor):
    """Give each payment made before files existed one of its own."""
    Event, Payment = apps.get_model("records", "Event"), apps.get_model("tracking", "Payment")
    for payment in Payment.objects.filter(file__isnull=True):
        payment.file = Event.objects.create(
            company_id=payment.company_id, project_id=payment.project_id, title=f"{payment.month:%B %Y} payment", is_payment=True,
        )
        payment.save(update_fields=["file"])


class Migration(migrations.Migration):

    dependencies = [("tracking", "0009_payment_file")]

    operations = [migrations.RunPython(add_files, migrations.RunPython.noop)]
