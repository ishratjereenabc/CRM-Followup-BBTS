from django.db import migrations


def rename(apps, schema_editor):
    apps.get_model("departments", "Department").objects.filter(name="System").update(name="Systems")


class Migration(migrations.Migration):
    dependencies = [("departments", "0002_seed")]
    operations = [migrations.RunPython(rename, migrations.RunPython.noop)]
