from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("tracking", "0022_notice_choice_on_event")]

    operations = [migrations.RemoveField("variation", "notice_not_needed")]
