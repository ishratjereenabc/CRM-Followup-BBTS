from django.db import migrations


def seed(apps, schema_editor):
    concerned = ["Network and Support", "System", "Sales and Marketing", "Accounts and Billing"]
    Department = apps.get_model("departments", "Department")
    for name in ["CRM", *concerned, *[f"Option {n}" for n in range(6, 11)]]:
        Department.objects.get_or_create(name=name, defaults={"is_concerned_dept": name in concerned})
    for model, label, count in (("Zone", "Zone", 6), ("ClientType", "Client Type", 4)):
        for n in range(1, count + 1):
            apps.get_model("departments", model).objects.get_or_create(name=f"{label} {n}")


class Migration(migrations.Migration):
    dependencies = [("departments", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
