from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [
        migrations.CreateModel(name='SavedAlphaSession', fields=[
            ('cookie_hash', models.CharField(max_length=64, primary_key=True, serialize=False)),
            ('payload', models.BinaryField(max_length=524288)),
            ('expires_at', models.DateTimeField(db_index=True)),
        ]),
        migrations.CreateModel(name='AlphaProgressCounter', fields=[
            ('id', models.PositiveSmallIntegerField(default=1, primary_key=True, serialize=False)),
            ('next_revision', models.PositiveBigIntegerField(default=64)),
        ], options={'constraints': [models.CheckConstraint(condition=models.Q(id=1), name='alpha_single_counter')]}),
    ]
