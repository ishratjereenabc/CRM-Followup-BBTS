from django.db import migrations


def copy(apps, schema_editor):
    FollowUp = apps.get_model("followups", "FollowUp")
    for f in FollowUp.objects.select_related("called_by"):
        FollowUp.objects.filter(pk=f.pk).update(caller_name=f.called_by.full_name or f.called_by.email)


class Migration(migrations.Migration):
    dependencies = [("followups", "0003_caller_and_work_log")]
    operations = [migrations.RunPython(copy, migrations.RunPython.noop)]
