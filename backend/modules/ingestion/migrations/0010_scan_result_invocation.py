"""Durable scan-result invocation spend (AUTH-048 S1).

Rollback limits (replay-design.md section 7):
- Reversing drops the table and loses all consumption history. The reverse guard refuses while any row has
  expires_at + RESULT_CLOCK_SKEW_SECONDS > now; after that the spent envelopes can no longer verify.
- Safe rollback means code and schema are rolled back together, at least MAX_TTL_SECONDS (120 s) +
  RESULT_CLOCK_SKEW_SECONDS (60 s) after the last spend, or after every signer is stopped and that drain elapsed.
- A supervisor-epoch change is NOT sufficient: the envelope does not bind the epoch and a new bridge/gate can
  re-register the same dispatch.
"""
from datetime import timedelta

from django.db import migrations, models
from django.utils import timezone

# Frozen copy of models.RESULT_CLOCK_SKEW_SECONDS (migrations must not import live app code); a test keeps them equal.
RESULT_CLOCK_SKEW_SECONDS = 60


def refuse_unexpired_reverse(apps, schema_editor):
    ScanResultInvocation = apps.get_model('ingestion', 'ScanResultInvocation')
    if schema_editor.connection.vendor == 'postgresql':
        # Hold the lock through the reverse migration so no spend can be inserted between the check and the drop.
        table = schema_editor.quote_name(ScanResultInvocation._meta.db_table)
        schema_editor.execute(f'LOCK TABLE {table} IN ACCESS EXCLUSIVE MODE')
    cutoff = timezone.now() - timedelta(seconds=RESULT_CLOCK_SKEW_SECONDS)
    if ScanResultInvocation.objects.using(schema_editor.connection.alias).filter(expires_at__gt=cutoff).exists():
        raise RuntimeError('Cannot reverse scan result invocation migration while unexpired spends remain')


class Migration(migrations.Migration):
    dependencies = [
        ('ingestion', '0009_dispatch_stage_claim'),
    ]

    operations = [
        migrations.CreateModel(
            name='ScanResultInvocation',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('invocation_id', models.CharField(max_length=32, unique=True)),
                ('dispatch_id', models.UUIDField(unique=True)),
                ('scanner_id', models.CharField(max_length=96)),
                ('key_id', models.CharField(max_length=32)),
                ('expires_at', models.DateTimeField()),
                ('spent_at', models.DateTimeField()),
            ],
            options={
                'db_table': 'ingestion_scan_result_invocation',
                'constraints': [
                    models.CheckConstraint(
                        condition=models.Q(invocation_id__regex='^[0-9a-f]{32}$'),
                        name='ingestion_scan_invocation_id_hex',
                    ),
                    models.CheckConstraint(
                        condition=models.Q(key_id__regex='^[0-9a-f]{32}$'),
                        name='ingestion_scan_invocation_key_id_hex',
                    ),
                    models.CheckConstraint(
                        condition=models.Q(('scanner_id', ''), _negated=True),
                        name='ingestion_scan_invocation_scanner_id',
                    ),
                ],
            },
        ),
        migrations.RunPython(migrations.RunPython.noop, refuse_unexpired_reverse),
    ]
