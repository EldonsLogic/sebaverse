import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def refuse_spent_claim_reverse(apps, schema_editor):
    DispatchStageClaim = apps.get_model('ingestion', 'DispatchStageClaim')
    if schema_editor.connection.vendor == 'postgresql':
        # Hold the lock through the reverse migration so no claim can be
        # inserted between checking the history and dropping its table.
        table = schema_editor.quote_name(DispatchStageClaim._meta.db_table)
        schema_editor.execute(f'LOCK TABLE {table} IN ACCESS EXCLUSIVE MODE')
    if DispatchStageClaim.objects.using(schema_editor.connection.alias).exists():
        raise RuntimeError('Cannot reverse dispatch stage claim migration while spent claims remain')


class Migration(migrations.Migration):
    dependencies = [
        ('ingestion', '0008_manifest_obligation'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='DispatchStageClaim',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('dispatch_id', models.UUIDField()),
                ('stage', models.CharField(choices=[('scanner', 'Scanner'), ('parser', 'Parser')], max_length=7)),
                ('owner_id', models.UUIDField(editable=False)),
                ('resource_id', models.UUIDField()),
                ('quota_id', models.PositiveBigIntegerField()),
                ('generation', models.PositiveIntegerField()),
                ('authorization_generation', models.PositiveIntegerField()),
                ('source_sha256', models.CharField(max_length=64)),
                ('media_type', models.CharField(max_length=32)),
                ('declared_bytes', models.PositiveIntegerField()),
                ('stored_bytes', models.PositiveIntegerField()),
                ('scope', models.JSONField()),
                ('asset_id', models.CharField(max_length=96)),
                ('actor', models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL,
                )),
                ('upload', models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT, related_name='stage_claims', to='ingestion.upload',
                )),
            ],
            options={
                'constraints': [
                    models.UniqueConstraint(fields=['dispatch_id', 'stage'], name='ingestion_dispatch_stage_once'),
                    models.CheckConstraint(
                        condition=models.Q(stage__in=['scanner', 'parser']), name='ingestion_dispatch_stage_known',
                    ),
                    models.CheckConstraint(
                        condition=models.Q(generation__gte=1), name='ingestion_dispatch_claim_generation',
                    ),
                    models.CheckConstraint(
                        condition=models.Q(stored_bytes__range=(1, 8388608), declared_bytes=models.F('stored_bytes')),
                        name='ingestion_dispatch_claim_size',
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            media_type__in=('application/pdf', 'image/jpeg', 'image/png'),
                            source_sha256__regex=r'^[0-9a-f]{64}$',
                        ) & ~models.Q(asset_id=''),
                        name='ingestion_dispatch_claim_source',
                    ),
                ],
            },
        ),
        migrations.RunPython(migrations.RunPython.noop, refuse_spent_claim_reverse),
    ]
