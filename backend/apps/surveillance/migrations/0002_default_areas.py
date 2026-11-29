from django.db import migrations

# Broad starting areas. Admins rename these or add real hostel names in the admin page.
DEFAULTS = ["On-campus hostel", "Off-campus housing (Ondo town)", "Staff quarters"]


def add_defaults(apps, schema_editor):
    CampusArea = apps.get_model("surveillance", "CampusArea")
    if CampusArea.objects.exists():
        return
    for i, name in enumerate(DEFAULTS):
        CampusArea.objects.create(name=name, order=i)


class Migration(migrations.Migration):
    dependencies = [("surveillance", "0001_initial")]
    operations = [migrations.RunPython(add_defaults, migrations.RunPython.noop)]
