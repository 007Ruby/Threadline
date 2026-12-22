from django.db import migrations, models


def delete_written_documents(apps, schema_editor):
    """Claims, RFIs and every other document the chatbot or a draft wrote go, drafts and published versions alike.

    The app has no real users yet, so nothing is converted. Facts, evidence checks and drafts go with their tables.
    """
    apps.get_model("records", "Item").objects.filter(type="document").delete()


class Migration(migrations.Migration):

    dependencies = [
        ("assistant", "0005_remove_chat_drafts"),
        ("records", "0019_drafts"),
    ]

    operations = [
        migrations.RunPython(delete_written_documents, migrations.RunPython.noop),
        migrations.RemoveConstraint(
            model_name="documentversion",
            name="unique_version_per_item",
        ),
        migrations.RemoveField(
            model_name="draft",
            name="author",
        ),
        migrations.RemoveField(
            model_name="draft",
            name="company",
        ),
        migrations.RemoveField(
            model_name="draft",
            name="document",
        ),
        migrations.RemoveField(
            model_name="draft",
            name="event",
        ),
        migrations.RemoveField(
            model_name="draft",
            name="project",
        ),
        migrations.RemoveField(
            model_name="evidencecheck",
            name="checked_by",
        ),
        migrations.RemoveField(
            model_name="evidencecheck",
            name="company",
        ),
        migrations.RemoveField(
            model_name="evidencecheck",
            name="event",
        ),
        migrations.RemoveField(
            model_name="evidencecheck",
            name="project",
        ),
        migrations.RemoveField(
            model_name="evidencenudge",
            name="evidence_check",
        ),
        migrations.RemoveField(
            model_name="evidencenudge",
            name="company",
        ),
        migrations.RemoveField(
            model_name="evidencenudge",
            name="item",
        ),
        migrations.RemoveField(
            model_name="evidencenudge",
            name="project",
        ),
        migrations.RemoveField(
            model_name="evidencenudge",
            name="user",
        ),
        migrations.RemoveField(
            model_name="fact",
            name="company",
        ),
        migrations.RemoveField(
            model_name="fact",
            name="decided_by",
        ),
        migrations.RemoveField(
            model_name="fact",
            name="event",
        ),
        migrations.RemoveField(
            model_name="fact",
            name="item",
        ),
        migrations.RemoveField(
            model_name="fact",
            name="project",
        ),
        migrations.RemoveConstraint(
            model_name="factscan",
            name="one_fact_scan_per_record_event",
        ),
        migrations.AlterField(
            model_name="item",
            name="type",
            field=models.CharField(
                choices=[
                    ("email", "Email"),
                    ("manual", "Manual record"),
                    ("action", "Action"),
                ],
                max_length=10,
            ),
        ),
        migrations.RemoveField(
            model_name="documentversion",
            name="company",
        ),
        migrations.RemoveField(
            model_name="documentversion",
            name="item",
        ),
        migrations.RemoveField(
            model_name="documentversion",
            name="published_by",
        ),
        migrations.RemoveField(
            model_name="documentversion",
            name="sent_email_item",
        ),
        migrations.RemoveField(
            model_name="documentversion",
            name="sources",
        ),
        migrations.DeleteModel(
            name="Draft",
        ),
        migrations.DeleteModel(
            name="EvidenceCheck",
        ),
        migrations.DeleteModel(
            name="EvidenceNudge",
        ),
        migrations.DeleteModel(
            name="Fact",
        ),
        migrations.RemoveField(
            model_name="factscan",
            name="company",
        ),
        migrations.RemoveField(
            model_name="factscan",
            name="event",
        ),
        migrations.RemoveField(
            model_name="factscan",
            name="item",
        ),
        migrations.RemoveField(
            model_name="factscan",
            name="project",
        ),
        migrations.DeleteModel(
            name="DocumentVersion",
        ),
        migrations.DeleteModel(
            name="FactScan",
        ),
    ]
