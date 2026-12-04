from django.db import migrations


def seed(apps, schema_editor):
    db = schema_editor.connection.alias
    for table, entries in (
        ('Country', [('DE', 'Germany'), ('LU', 'Luxembourg')]),
        ('BiddingZone', [('DE_LU', 'Germany–Luxembourg')]),
        ('EnergySource', [('SOLAR', 'Solar'), ('WIND', 'Wind'), ('HYDRO', 'Hydro'), ('GAS', 'Natural gas'), ('OTHER', 'Other')]),
    ):
        model = apps.get_model('energy', table)
        for code, name in entries:
            model.objects.using(db).get_or_create(code=code, defaults={'name': name})


class Migration(migrations.Migration):
    dependencies = [('energy', '0001_initial')]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
