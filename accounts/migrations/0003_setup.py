from django.core.management import call_command
from django.db import migrations


def setup(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    User.objects.filter(is_superuser=True).update(role="prime_admin", status="approved")
    call_command("createcachetable", database=schema_editor.connection.alias)


class Migration(migrations.Migration):
    dependencies = [("accounts", "0002_profile")]
    operations = [migrations.RunPython(setup, migrations.RunPython.noop)]
