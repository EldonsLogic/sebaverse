import uuid
from django.conf import settings
from django.db import models
from django.db.models import Q,F

from .contracts import MAX_BYTES, MIMES


class UploadQuota(models.Model):
    learner=models.ForeignKey('identity.Learner',on_delete=models.PROTECT)
    course=models.ForeignKey('access.Course',on_delete=models.PROTECT)
    limit_bytes=models.PositiveBigIntegerField()
    used_bytes=models.PositiveBigIntegerField(default=0)
    reserved_bytes=models.PositiveBigIntegerField(default=0)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['learner','course'],name='ingestion_unique_quota'),
                     models.CheckConstraint(condition=Q(limit_bytes__gte=F('used_bytes')+F('reserved_bytes')),name='ingestion_quota_conservation')]


class ReviewGrant(models.Model):
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    learner=models.ForeignKey('identity.Learner',on_delete=models.PROTECT)
    course=models.ForeignKey('access.Course',on_delete=models.PROTECT)
    active=models.BooleanField(default=False)
    rights=models.BooleanField(default=False)
    extraction=models.BooleanField(default=False)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['actor','learner','course'],name='ingestion_unique_reviewer')]


class Upload(models.Model):
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    resource=models.ForeignKey('access.ScopedResource',on_delete=models.PROTECT)
    quota=models.ForeignKey(UploadQuota,on_delete=models.PROTECT)
    command_key=models.CharField(max_length=96)
    request_digest=models.CharField(max_length=64)
    scope=models.JSONField()
    authorization_generation=models.PositiveIntegerField()
    generation=models.PositiveIntegerField(default=1)
    declared_bytes=models.PositiveIntegerField()
    held_bytes=models.PositiveIntegerField(default=0)
    writer_active=models.BooleanField(default=False)
    writer_binding=models.JSONField(null=True)
    attempts=models.PositiveIntegerField(default=0)
    stored_bytes=models.PositiveIntegerField(default=0)
    manifest_bytes=models.PositiveIntegerField(default=0)
    manifest_reserved_bytes=models.PositiveIntegerField(default=0)
    manifest_binding=models.JSONField(null=True)
    manifest_writer_active=models.BooleanField(default=False)
    purge_confirmed=models.BooleanField(default=False)
    media_type=models.CharField(max_length=32)
    rights_claim=models.CharField(max_length=2000)
    status=models.CharField(max_length=24,default='awaiting_bytes')
    source_sha256=models.CharField(max_length=64,blank=True)
    parser_id=models.CharField(max_length=96,blank=True)
    scan_id=models.CharField(max_length=96,blank=True)
    dispatch_id=models.UUIDField(null=True)
    manifest_sha256=models.CharField(max_length=64,blank=True)
    rights_evidence=models.CharField(max_length=96,blank=True)
    rights_expires=models.DateTimeField(null=True)
    rights_reviewer=models.ForeignKey(ReviewGrant,on_delete=models.PROTECT,null=True,related_name='+')
    extraction_reviewer=models.ForeignKey(ReviewGrant,on_delete=models.PROTECT,null=True,related_name='+')
    failure_code=models.CharField(max_length=32,blank=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['actor','command_key'],name='ingestion_idempotent_upload'),
                     models.CheckConstraint(condition=Q(generation__gte=1),name='ingestion_positive_generation'),
                     models.CheckConstraint(condition=Q(attempts__lte=3),name='ingestion_attempt_cap'),
                     models.CheckConstraint(condition=Q(status__in=['awaiting_bytes','receiving','quarantined','processing','needs_review','private_ready','failed','withdrawn','deleted']),name='ingestion_known_state'),
                     models.CheckConstraint(
                         condition=Q(writer_binding__isnull=True) | Q(
                             writer_active=True, status__in=['receiving', 'withdrawn'],
                         ),
                         name='ingestion_writer_binding_active',
                     ),
                     models.CheckConstraint(
                         condition=Q(manifest_binding__isnull=False) | Q(
                             manifest_reserved_bytes=0, manifest_writer_active=False,
                         ),
                         name='ingestion_manifest_binding_required',
                     ),
                     models.CheckConstraint(
                         condition=Q(manifest_writer_active=False) | Q(
                             manifest_binding__isnull=False, manifest_reserved_bytes__gt=0,
                         ),
                         name='ingestion_manifest_active_reserved',
                     ),
                     models.CheckConstraint(
                         condition=Q(purge_confirmed=False) | Q(
                             status='deleted', writer_active=False, writer_binding__isnull=True, held_bytes=0,
                             stored_bytes=0, manifest_bytes=0, manifest_reserved_bytes=0,
                             manifest_binding__isnull=True, manifest_writer_active=False,
                         ),
                         name='ingestion_confirmed_purge_terminal',
                     )]


class DispatchStageClaim(models.Model):
    """Spent broker attempt record for an authored scanner or parser invocation."""

    class Stage(models.TextChoices):
        SCANNER = 'scanner'
        PARSER = 'parser'

    dispatch_id = models.UUIDField()
    stage = models.CharField(max_length=7, choices=Stage.choices)
    owner_id = models.UUIDField(editable=False)
    upload = models.ForeignKey(Upload, on_delete=models.PROTECT, related_name='stage_claims')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    resource_id = models.UUIDField()
    quota_id = models.PositiveBigIntegerField()
    generation = models.PositiveIntegerField()
    authorization_generation = models.PositiveIntegerField()
    source_sha256 = models.CharField(max_length=64)
    media_type = models.CharField(max_length=32)
    declared_bytes = models.PositiveIntegerField()
    stored_bytes = models.PositiveIntegerField()
    scope = models.JSONField()
    asset_id = models.CharField(max_length=96)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['dispatch_id', 'stage'], name='ingestion_dispatch_stage_once'),
            models.CheckConstraint(
                condition=Q(stage__in=['scanner', 'parser']), name='ingestion_dispatch_stage_known',
            ),
            models.CheckConstraint(
                condition=Q(generation__gte=1), name='ingestion_dispatch_claim_generation',
            ),
            models.CheckConstraint(
                condition=Q(stored_bytes__range=(1, MAX_BYTES), declared_bytes=F('stored_bytes')),
                name='ingestion_dispatch_claim_size',
            ),
            models.CheckConstraint(
                condition=Q(media_type__in=tuple(sorted(MIMES)), source_sha256__regex=r'^[0-9a-f]{64}$')
                & ~Q(asset_id=''),
                name='ingestion_dispatch_claim_source',
            ),
        ]


# AUTH-048 S1 decision (README "Root decisions" 3): clock skew allowance for the migration-reverse guard and any future
# pruning. Not a security threshold under the existing gates; a larger value only delays rollback.
RESULT_CLOCK_SKEW_SECONDS = 60


class ScanResultInvocation(models.Model):
    """Durable spend of one controller-signed clean-scan result (AUTH-048 S1 replay design).

    Row existence is the spend: a row is never updated or deleted to allow reuse. `dispatch_id` is unique, so a
    dispatch has at most one spent clean-scan result. No foreign keys (design section 1: FK checks would take
    FOR KEY SHARE locks that conflict with gate-callback FOR UPDATE locks). No outcome column.
    """

    invocation_id = models.CharField(max_length=32, unique=True)
    dispatch_id = models.UUIDField(unique=True)
    scanner_id = models.CharField(max_length=96)
    key_id = models.CharField(max_length=32)
    expires_at = models.DateTimeField()
    spent_at = models.DateTimeField()

    class Meta:
        db_table = 'ingestion_scan_result_invocation'
        constraints = [
            models.CheckConstraint(
                condition=Q(invocation_id__regex=r'^[0-9a-f]{32}$'), name='ingestion_scan_invocation_id_hex',
            ),
            models.CheckConstraint(
                condition=Q(key_id__regex=r'^[0-9a-f]{32}$'), name='ingestion_scan_invocation_key_id_hex',
            ),
            models.CheckConstraint(condition=~Q(scanner_id=''), name='ingestion_scan_invocation_scanner_id'),
        ]
