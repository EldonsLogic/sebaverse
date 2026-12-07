"""Private lifecycle broker. Unavailable/unreviewed adapters never publish content."""
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import datetime
from enum import Enum, auto
from functools import partial
from types import MappingProxyType
import copy,hashlib,json,os,re,time,uuid
from pathlib import Path
from django.db import connection,transaction
from django.utils import timezone
from modules.access.service import authorized_resource
from workers.parser.scan_result_envelope import ScanResultEnvelopeError, verify_scan_result
from modules.identity.models import Learner,Membership
from .models import Upload,UploadQuota,ReviewGrant
from . import keyring as _keyring
from .contracts import declaration,detect_type,canonical,validate_result,MAX_OUTPUT
from .stage_claims import record_parser_claim, record_scanner_claim
from .storage import WriterClosureUnavailable


class Denied(ValueError):pass
class Conflict(ValueError):pass
class QuotaExceeded(ValueError):pass


def scope(resource):
    return {'learner':str(resource.learner_id),'course':str(resource.course_id),'edition':resource.edition_id,
            'version':resource.edition_version,'purpose':resource.purpose}


def locked(upload_id):
    quota_id=Upload.objects.values_list('quota_id',flat=True).get(pk=upload_id)
    quota=UploadQuota.objects.select_for_update().get(pk=quota_id)
    upload=Upload.objects.select_for_update(of=('self',)).select_related('actor').get(pk=upload_id)
    Learner.objects.select_for_update().get(pk=quota.learner_id)
    return quota,upload


def _file_resource_matches(resource, upload):
    return (resource is not None and resource.kind == 'file'
            and scope(resource) == upload.scope
            and resource.learner.authorization_generation == upload.authorization_generation)


def live(upload):
    resource=authorized_resource(upload.actor,upload.resource_id)
    return resource if _file_resource_matches(resource, upload) else None


@transaction.atomic
def allocate(actor,resource_id,command_key,data):
    data=declaration(data)
    if not isinstance(command_key,str) or not re.fullmatch('[a-zA-Z0-9._-]{1,96}',command_key):raise ValueError('Invalid command key')
    resource=authorized_resource(actor,resource_id)
    if resource is None or resource.kind!='file' or resource.purpose!='tutoring':raise Denied('Upload scope denied')
    quota=UploadQuota.objects.select_for_update().get(learner=resource.learner,course=resource.course)
    Learner.objects.select_for_update().get(pk=quota.learner_id)
    resource=authorized_resource(actor,resource_id)
    if resource is None or resource.kind!='file' or resource.purpose!='tutoring' or resource.learner_id!=quota.learner_id or resource.course_id!=quota.course_id:raise Denied('Upload scope changed')
    digest=hashlib.sha256(canonical({'resource':str(resource_id),**data})).hexdigest()
    existing=Upload.objects.filter(actor=actor,command_key=command_key).first()
    if existing:
        if existing.request_digest!=digest:raise Conflict('Upload key body mismatch')
        return existing
    if quota.limit_bytes-quota.used_bytes-quota.reserved_bytes<data['byte_count']:raise QuotaExceeded('Upload quota exceeded')
    quota.reserved_bytes+=data['byte_count'];quota.save()
    return Upload.objects.create(actor=actor,resource=resource,quota=quota,command_key=command_key,
        request_digest=digest,scope=scope(resource),authorization_generation=resource.learner.authorization_generation,
        declared_bytes=data['byte_count'],held_bytes=data['byte_count'],media_type=data['media_type'],rights_claim=data['rights_claim'])


def accept_bytes(actor,upload_id,chunks,store):
    _require_autocommit_io()
    guard = nullcontext()
    if getattr(store, 'writer_recovery', False) is True:
        upload = Upload.objects.select_related('actor').get(pk=upload_id)
        _require_receiver(actor, upload)
        guard = store.source_writer(str(upload.id))
    with guard as source:
        current, failure = _receive_bytes(actor, upload_id, chunks, store, source)
    if failure is None:
        return current

    # Put has closed the source and the matching acknowledgment has committed.
    # Release the shared guard before acquiring an exclusive purge guard.
    _confirm_purge(store, current.id)
    with transaction.atomic():
        quota, current = locked(upload_id)
        if current.status == 'withdrawn' and not current.writer_active:
            settle_withdrawal(quota, current)
        elif current.status == 'failed' and not current.writer_active:
            quota.reserved_bytes -= current.held_bytes
            current.held_bytes = 0
            quota.save()
            current.save()
    raise failure


def _require_receiver(actor, upload):
    if upload.actor_id!=actor.pk or not actor.is_authenticated or not actor.is_active or live(upload) is None:
        raise Denied('Upload actor denied')
    if upload.status!='awaiting_bytes' or upload.writer_active:
        raise Conflict('Upload cannot receive bytes')


def _acknowledge_writer(upload, generation, binding):
    expected_generation = generation + 1 if upload.status == 'withdrawn' else generation
    if (upload.status not in ('receiving', 'withdrawn') or upload.generation != expected_generation
            or not upload.writer_active or getattr(upload, 'writer_binding', None) != binding):
        raise Conflict('Source writer changed while streaming')
    upload.writer_active = False
    upload.writer_binding = None


def _receive_bytes(actor, upload_id, chunks, store, source):
    with transaction.atomic():
        _,upload=locked(upload_id)
        _require_receiver(actor, upload)
        generation = upload.generation
        binding = source.binding(generation, uuid.uuid4()) if source is not None else None
        upload.status = 'receiving'
        upload.writer_active = True
        upload.writer_binding = binding
        upload.save()
    def checked_chunks():
        for chunk in chunks:
            current=Upload.objects.values('status','generation').get(pk=upload_id)
            if current['status']!='receiving' or current['generation']!=generation:raise Conflict('Upload cancelled while receiving')
            yield chunk
    try:
        if source is None:
            info = store.put(str(upload.id), checked_chunks(), upload.declared_bytes)
        else:
            info = source.put(checked_chunks(), upload.declared_bytes)
        detect_type(info['prefix'],upload.media_type)
    except Exception as failure:
        # PrivateObjects.put closes its descriptor before raising. Persist that fact
        # before fallible deletion; quota stays held until purge succeeds.
        with transaction.atomic():
            _,current=locked(upload_id)
            _acknowledge_writer(current, generation, binding)
            if current.status=='receiving':current.status='failed'
            current.failure_code='invalid_upload';current.save()
        return current, failure
    with transaction.atomic():
        quota,current=locked(upload_id)
        _acknowledge_writer(current, generation, binding)
        if current.status!='receiving' or current.generation!=generation or live(current) is None:
            if current.status=='receiving':current.status='withdrawn';current.generation+=1
            current.save()
            return current, Conflict('Upload changed while streaming')
        else:
            quota.reserved_bytes-=current.held_bytes;quota.used_bytes+=info['byte_count'];quota.save()
            current.held_bytes=0;current.stored_bytes=info['byte_count'];current.source_sha256=info['sha256'];current.status='quarantined';current.save()
    return current, None


@dataclass(frozen=True)
class RuntimeAssets:
    """Server-owned reviewed registry; caller/model cannot choose assets or flags."""
    records: tuple=()

    def permits(self,kind,asset_id,source_hash):
        return any(row.get('kind')==kind and row.get('id')==asset_id and row.get('reviewed') is True
                   and row.get('scope')=='authored_fixture_only' and source_hash in row.get('source_hashes',[]) for row in self.records)

    def scanner_digests(self,scanner_id,source_hash):
        """(definitions_sha256, scan_args_sha256, image_id, binaries_sha256, positive_control) of the one reviewed
        scanner row for this source, else None. A row missing the pinned image binding (AUTH-042 P1) fails closed."""
        try:
            found={(row.get('definitions_sha256'),row.get('scan_args_sha256'),row.get('image_id'),
                    row.get('binaries_sha256'),row.get('positive_control')) for row in self.records
                   if row.get('kind')=='scanner' and row.get('id')==scanner_id and row.get('reviewed') is True
                   and row.get('scope')=='authored_fixture_only' and source_hash in row.get('source_hashes',[])}
        except TypeError:  # unhashable (malformed) row values fail closed
            return None
        if len(found)!=1:return None
        digests=found.pop()
        ok=(all(type(d) is str and re.fullmatch('[0-9a-f]{64}',d) for d in (digests[0],digests[1],digests[3]))
            and type(digests[2]) is str and re.fullmatch('sha256:[0-9a-f]{64}',digests[2]) is not None
            and type(digests[4]) is bool)
        return digests if ok else None


# Server-owned registry (module state, not a same-process security boundary). No caller can pass a registry: process()/process_upload() read this module value, which is
# empty until a scanner and parser are independently qualified and cleared (infra/scanner/approved-assets.json is
# empty). Empty means every upload stays quarantined with scanner_unavailable. Tests grant fixture assets by
# monkeypatching this name, never through a parameter.
RUNTIME_ASSETS=RuntimeAssets()

# Server-owned controller result keyring (AUTH-048 S1; module state like RUNTIME_ASSETS, not a parameter): a read-only
# MappingProxyType {(scanner_id, key_id): modules.ingestion.keyring.KeyEntry}. Empty until a qualified controller's key
# is provisioned; tests monkeypatch it. SCAN_RESULT_KEY_ENVIRONMENT is the configured key-environment identifier
# (separate from SEBAVERSE_ENV); None refuses everything. A clean scan is accepted only as a v3 result envelope signed
# by ScannerController.attest_scan_run (workers/parser/scan_result_envelope) with an entry of this keyring.
#
# Startup wiring (default-disabled): with SEBAVERSE_SCAN_RESULT_KEYRING unset (all tests and CI) configured_keyring
# touches no filesystem and returns an empty keyring, so the environment stays None and everything refuses. A
# configured file inside the repository or backend tree is refused. Any refusal leaves empty/None; the loader logs
# only a fixed code. No private upload storage root is configured in settings today, so only these roots are passed.
_KEYRING_FORBIDDEN_ROOTS=(str(Path(__file__).resolve().parents[3]),str(Path(__file__).resolve().parents[2]))
_KEYRING_STATE=_keyring.configured_keyring(os.environ,forbidden_roots=_KEYRING_FORBIDDEN_ROOTS)
SCAN_RESULT_KEYS=_KEYRING_STATE[0]
SCAN_RESULT_KEY_ENVIRONMENT=_KEYRING_STATE[1] if _KEYRING_STATE[0] else None


def verified_scan_result(envelope,scanner_id,dispatch_id,source_sha256,byte_count,*,assets=None):
    """Verify a controller result envelope against broker-owned facts; return its payload or None.

    Expected values come only from the caller's broker state and the server registry/keyring, never the envelope;
    the key is selected by the broker's scanner_id and the envelope key_id, and its algorithm comes from the entry.
    `assets` lets _process pass the registry snapshot it already checked; default is the live RUNTIME_ASSETS. The
    keyring must be an exact MappingProxyType of KeyEntry values and the key environment must be configured;
    anything else refuses.
    """
    keyring=SCAN_RESULT_KEYS
    environment=SCAN_RESULT_KEY_ENVIRONMENT
    registry=RUNTIME_ASSETS if assets is None else assets
    if type(keyring) is not MappingProxyType or type(environment) is not str or type(scanner_id) is not str:
        return None
    digests=registry.scanner_digests(scanner_id,source_sha256) if type(registry) is RuntimeAssets else None
    if digests is None:
        return None
    expected={'dispatch_id':dispatch_id,'source_sha256':source_sha256,'byte_count':byte_count,'scanner_id':scanner_id,
              'definitions_sha256':digests[0],'scan_args_sha256':digests[1],'image_id':digests[2],
              'binaries_sha256':digests[3],'positive_control':digests[4]}
    payload=None
    try:
        payload=verify_scan_result(envelope,keyring,expected=expected,environment=environment,now=time.time())
    except ScanResultEnvelopeError:
        payload=None
    return payload


def _continue_dispatch(upload, generation, dispatch):
    """Check current authority under the caller's upload and learner locks."""
    if upload.status != 'processing' or upload.generation != generation or upload.dispatch_id != dispatch:
        return False
    if live(upload) is not None:
        return True
    upload.status = 'withdrawn'
    upload.generation += 1
    upload.save()
    return False


class _ProcessTransition(Enum):
    START_SCANNER = auto()
    CLAIM_PARSER = auto()
    FAIL_SCAN_OR_PARSE = auto()
    RESERVE_MANIFEST = auto()
    FAIL_MANIFEST_WRITE = auto()
    FINALIZE_MANIFEST = auto()


_PROCESS_RELEASES = {
    _ProcessTransition.CLAIM_PARSER: 'scanner',
    _ProcessTransition.RESERVE_MANIFEST: 'parser',
    _ProcessTransition.FINALIZE_MANIFEST: 'parser',
}


@dataclass(frozen=True)
class _ProcessAttempt:
    scanner_claim: object
    generation: int
    dispatch_id: uuid.UUID
    scope: tuple[object, bytes, int]
    quota_id: object


# TEST-ONLY seam: there is deliberately no public process(). The ungated orchestration below is exposed to tests
# only through backend/tests/ingestion/legacy_runner.py (an AST guard stops repo code from importing it or calling
# _process outside this module and the bridge; it cannot stop dynamic access in-process). Production goes through
# SyntheticAuthorityBridge.process_upload, which gates every transition on the release gate.
def _legacy_process_transition(upload_id, transition, mutation, *, attempt=None, parser_id=None):
    with transaction.atomic():
        quota, current = locked(upload_id)
        if transition in _PROCESS_RELEASES and not _continue_dispatch(
            current, attempt.generation, attempt.dispatch_id,
        ):
            return current
        return mutation(quota, current)


def _process(upload_id, store, scanner, parser, run_transition, *, abort_errors=()):
    """Orchestrate storage and engines outside the broker transaction runner."""
    assets = RUNTIME_ASSETS
    scanner_id = scanner.asset_id
    transition = _ProcessTransition

    def start_scanner(_quota, upload):
        if (upload.status!='quarantined' or upload.attempts>=3 or live(upload) is None
                or getattr(upload, 'manifest_binding', None) is not None
                or getattr(upload, 'manifest_reserved_bytes', 0)
                or getattr(upload, 'manifest_writer_active', False)
                or upload.writer_active or getattr(upload, 'writer_binding', None) is not None):
            raise Conflict('Upload cannot be processed')
        if not assets.permits('scanner',scanner_id,upload.source_sha256):
            upload.failure_code = 'scanner_unavailable'
            upload.save()
            return upload, None
        upload.status='processing';upload.attempts+=1;upload.dispatch_id=uuid.uuid4();upload.save()
        scanner_claim = record_scanner_claim(upload, uuid.uuid4(), scanner_id)
        return upload, _ProcessAttempt(
            scanner_claim, upload.generation, upload.dispatch_id,
            _manifest_scope(upload), getattr(upload, 'quota_id', None),
        )

    upload, attempt = run_transition(transition.START_SCANNER, start_scanner)
    if attempt is None:
        return upload
    generation, dispatch = attempt.generation, attempt.dispatch_id

    def claim_parser(_quota, current):
        record_parser_claim(current, attempt.scanner_claim, parser_id)

    def fail_scan_or_parse(_quota, current):
        if _continue_dispatch(current, generation, dispatch):
            current.status = 'quarantined'
            current.failure_code = 'scan_or_parse_failed'
            current.save()
        return current
    try:
        data=store.read(str(upload.id))
        if len(data) != attempt.scanner_claim.stored_bytes or hashlib.sha256(data).hexdigest() != upload.source_sha256:
            raise ValueError('Original source drift')
        # The scanner gets a copy of the dispatch facts; the expected binding is rebuilt from broker state.
        scan_binding={'dispatch_id':str(dispatch),'source_sha256':upload.source_sha256,
                      'byte_count':attempt.scanner_claim.stored_bytes}
        envelope=scanner.scan(data,dict(scan_binding))
        if verified_scan_result(envelope,scanner_id,str(dispatch),upload.source_sha256,
                                attempt.scanner_claim.stored_bytes,assets=assets) is None:raise ValueError('Scan did not clear')
        parser_id = parser.asset_id
        if not assets.permits('parser',parser_id,upload.source_sha256):raise ValueError('Parser not reviewed/available')
        expected={'object_id':str(upload.id),'source_sha256':upload.source_sha256,'generation':generation,
                  'dispatch_id':str(dispatch),'parser_id':parser_id,'media_type':upload.media_type}
        current = run_transition(transition.CLAIM_PARSER, claim_parser, attempt=attempt, parser_id=parser_id)
        if current is not None:
            return current
        # The parser receives a copy of the primitive fields, so it cannot
        # modify the broker binding used to validate its result.
        result=validate_result(parser.parse(data,dict(expected)),expected)
        output=canonical(result)
    except abort_errors:
        raise
    except Exception:
        return run_transition(transition.FAIL_SCAN_OR_PARSE, fail_scan_or_parse, attempt=attempt)
    # Storage ownership precedes lifecycle locks and survives both commits.
    # No output write is permitted until the reservation transaction has committed.
    with store.manifest_writer(str(upload_id)) as writer:
        binding = writer.binding(generation, dispatch)
        output_bytes = len(output)

        def reserve_manifest(quota, current):
            if (getattr(current, 'manifest_binding', None) is not None
                    or getattr(current, 'manifest_reserved_bytes', 0)
                    or getattr(current, 'manifest_writer_active', False)
                    or current.writer_active or getattr(current, 'writer_binding', None) is not None):
                raise Conflict('Manifest obligation already exists')
            if (_manifest_scope(current) != attempt.scope
                    or getattr(current, 'quota_id', None) != attempt.quota_id
                    or current.source_sha256 != expected['source_sha256']
                    or current.media_type != expected['media_type']):
                raise Conflict('Source binding changed')
            if quota.limit_bytes-quota.used_bytes-quota.reserved_bytes<output_bytes:
                current.status='quarantined';current.failure_code='output_quota_exceeded';current.save();return current
            current.manifest_binding = copy.deepcopy(binding)
            current.manifest_reserved_bytes = output_bytes
            current.manifest_writer_active = True
            quota.reserved_bytes += output_bytes
            quota.save()
            current.save()

        current = run_transition(transition.RESERVE_MANIFEST, reserve_manifest, attempt=attempt, parser_id=parser_id)
        if current is not None:
            return current

        def fail_manifest_write(_quota, current):
            # Even absence is not a durable removal receipt. Keep the committed
            # obligation and deny retries until exclusive closure and purge.
            if (current.manifest_binding == binding and current.manifest_reserved_bytes == output_bytes
                    and _continue_dispatch(current, generation, dispatch)):
                current.status = 'failed'
                current.failure_code = 'manifest_write_failed'
                current.save()
            return current

        try:
            writer.put(output)
        except abort_errors:
            raise
        except Exception:
            return run_transition(transition.FAIL_MANIFEST_WRITE, fail_manifest_write, attempt=attempt)

        output_digest = hashlib.sha256(output).hexdigest()

        def finalize_manifest(quota, current):
            if (current.manifest_binding != binding or current.manifest_reserved_bytes != output_bytes
                    or not current.manifest_writer_active or current.writer_active
                    or getattr(current, 'writer_binding', None) is not None
                    or current.source_sha256 != expected['source_sha256']
                    or current.media_type != expected['media_type']
                    or _manifest_scope(current) != attempt.scope
                    or getattr(current, 'quota_id', None) != attempt.quota_id):
                raise Conflict('Manifest obligation changed')
            quota.reserved_bytes -= output_bytes
            quota.used_bytes += output_bytes
            current.manifest_reserved_bytes = 0
            current.manifest_writer_active = False
            current.manifest_bytes=output_bytes
            current.scan_id=scanner_id;current.parser_id=parser_id
            current.manifest_sha256 = output_digest
            current.status='needs_review';current.failure_code=''
            quota.save()
            current.save()
            return current

        return run_transition(transition.FINALIZE_MANIFEST, finalize_manifest, attempt=attempt, parser_id=parser_id)


def _review_grant(actor,quota):
    grant=ReviewGrant.objects.filter(actor=actor,learner_id=quota.learner_id,course_id=quota.course_id,
        active=True,rights=True,extraction=True).first()
    member=Membership.objects.filter(actor=actor,actor__is_active=True,tenant_id=quota.learner.tenant_id,active=True,role__in=['staff','teacher']).exists()
    if grant is None or not member:raise Denied('Explicit scoped review grant required')
    return grant


def _reviewable_upload(actor,upload_id):
    upload=Upload.objects.select_related('actor','quota').get(pk=upload_id)
    if not actor.is_authenticated or not actor.is_active or live(upload) is None:raise Denied('Reviewer denied')
    _review_grant(actor,upload.quota)
    if upload.status!='needs_review':raise Conflict('Extraction is not awaiting review')
    return upload


def _manifest_provenance(upload):
    return {'object_id':str(upload.id),'source_sha256':upload.source_sha256,
            'generation':upload.generation,'dispatch_id':str(upload.dispatch_id),
            'parser_id':upload.parser_id,'media_type':upload.media_type}


def _manifest_scope(upload):
    return upload.resource_id,canonical(upload.scope),upload.authorization_generation


def _read_manifest(actor,upload_id,store,get_authorized_upload):
    upload=get_authorized_upload(actor,upload_id)
    saved_scope=_manifest_scope(upload)
    manifest_hash=upload.manifest_sha256
    expected=_manifest_provenance(upload)
    binding=copy.deepcopy(getattr(upload, 'manifest_binding', None))
    data=(store.read(expected['object_id'],'manifest',MAX_OUTPUT) if binding is None
          else store.read_bound_manifest(binding, maximum=MAX_OUTPUT))
    if hashlib.sha256(data).hexdigest()!=manifest_hash:raise ValueError('Manifest hash drift')
    result=validate_result(json.loads(data),expected)

    # Refresh authority and the saved binding after I/O before releasing bytes.
    current=get_authorized_upload(actor,upload_id)
    if (_manifest_scope(current) != saved_scope or current.manifest_sha256 != manifest_hash
            or _manifest_provenance(current) != expected
            or getattr(current, 'manifest_binding', None) != binding):
        raise Conflict('Extraction changed during read')
    return result


def review_manifest(actor,upload_id,store):
    return _read_manifest(actor,upload_id,store,_reviewable_upload)


@transaction.atomic
def approve(actor,upload_id,generation,source_hash,rights_evidence,rights_expires):
    quota,upload=locked(upload_id)
    if not actor.is_authenticated or not actor.is_active or live(upload) is None:raise Denied('Reviewer denied')
    grant=_review_grant(actor,quota)
    if upload.status!='needs_review' or upload.generation!=generation or upload.source_sha256!=source_hash:raise Conflict('Review is stale')
    if not isinstance(rights_evidence,str) or not re.fullmatch('[a-zA-Z0-9._-]{1,96}',rights_evidence) or not isinstance(rights_expires,datetime) or timezone.is_naive(rights_expires) or rights_expires<=timezone.now():raise ValueError('Reviewed rights reference/expiry required')
    upload.rights_evidence=rights_evidence;upload.rights_expires=rights_expires
    upload.rights_reviewer=grant;upload.extraction_reviewer=grant;upload.status='private_ready';upload.save()
    return upload


def _resolvable_upload(actor,upload_id):
    upload=Upload.objects.select_related('actor').get(pk=upload_id)
    resource=authorized_resource(actor,upload.resource_id)
    if not _file_resource_matches(resource, upload) or upload.status!='private_ready' or not upload.rights_evidence or upload.rights_expires is None or upload.rights_expires<=timezone.now():raise Denied('Private source unavailable')
    return upload


def resolve(actor,upload_id,store):
    return _read_manifest(actor,upload_id,store,_resolvable_upload)


def _require_autocommit_io():
    if connection.in_atomic_block or not transaction.get_autocommit():
        raise Conflict('Storage cleanup requires an outer autocommit boundary')


def _confirm_purge(store,upload_id,source=None):
    _require_autocommit_io()
    confirmed = source.purge_confirmed() if source is not None else store.purge_confirmed(str(upload_id))
    if confirmed is not True:
        raise Conflict('Deletion could not be confirmed')


def matches_protected_writer(upload, generation, binding):
    """Match the receiver attempt across exactly one withdrawal generation bump."""
    return (
        isinstance(binding, dict) and type(binding.get('generation')) is int
        and upload.status == 'withdrawn' and upload.generation == generation == binding['generation'] + 1
        and upload.writer_active and getattr(upload, 'writer_binding', None) == binding
    )


def settle_withdrawal(quota, upload):
    quota.used_bytes -= upload.stored_bytes + upload.manifest_bytes
    quota.reserved_bytes -= upload.held_bytes + getattr(upload, 'manifest_reserved_bytes', 0)
    quota.save(update_fields=['used_bytes', 'reserved_bytes'])
    upload.stored_bytes = upload.manifest_bytes = upload.held_bytes = 0
    upload.writer_active = False
    upload.writer_binding = None
    upload.manifest_reserved_bytes = 0
    upload.manifest_binding = None
    upload.manifest_writer_active = False
    upload.status = 'deleted'
    upload.purge_confirmed = True
    upload.save(update_fields=['stored_bytes', 'manifest_bytes', 'held_bytes', 'writer_active',
                               'writer_binding', 'manifest_reserved_bytes', 'manifest_binding',
                               'manifest_writer_active', 'status', 'purge_confirmed'])


def matches_manifest_obligation(upload, generation, binding):
    """Match the exact output obligation across the withdrawal generation bump."""
    return (
        isinstance(binding, dict) and type(binding.get('generation')) is int
        and binding['generation'] >= 1 and upload.status == 'withdrawn'
        and upload.generation == generation == binding['generation'] + 1
        and binding.get('object') == str(upload.id)
        and binding.get('dispatch') == str(upload.dispatch_id)
        and getattr(upload, 'manifest_binding', None) == binding
        and not upload.writer_active and getattr(upload, 'writer_binding', None) is None
    )


def _withdraw_manifest(actor, upload, generation, binding, store):
    if not matches_manifest_obligation(upload, generation, binding):
        raise Conflict('Manifest obligation cannot be reconciled')
    try:
        with store.closed_manifest_writer(str(upload.id), binding) as closure:
            with transaction.atomic():
                _, current = locked(upload.id)
                if not _owns_upload(actor, current) or not matches_manifest_obligation(current, generation, binding):
                    return current
            _confirm_purge(store, upload.id, closure)
            with transaction.atomic():
                quota, current = locked(upload.id)
                if _owns_upload(actor, current) and matches_manifest_obligation(current, generation, binding):
                    settle_withdrawal(quota, current)
                return current
    except WriterClosureUnavailable:
        return upload


def _owns_upload(actor, upload):
    return actor.is_authenticated and actor.is_active and upload.actor_id == actor.pk


def _withdraw_protected_writer(actor, upload, generation, binding, store):
    if (getattr(store, 'writer_recovery', False) is not True
            or not matches_protected_writer(upload, generation, binding)):
        return upload
    try:
        with store.closed_writer(str(upload.id), binding) as closure:
            with transaction.atomic():
                _, current = locked(upload.id)
                if not _owns_upload(actor, current) or not matches_protected_writer(current, generation, binding):
                    return current
            _confirm_purge(store, upload.id, closure)
            with transaction.atomic():
                quota, current = locked(upload.id)
                if _owns_upload(actor, current) and matches_protected_writer(current, generation, binding):
                    settle_withdrawal(quota, current)
                return current
    except WriterClosureUnavailable:
        return upload


@dataclass(frozen=True)
class WithdrawalFence:
    upload: object
    generation: int
    active: bool
    binding: object
    manifest_binding: object
    already_settled: bool


def fence_withdrawal_in_tx(actor, upload_id):
    _, upload = locked(upload_id)
    if not _owns_upload(actor, upload):
        raise Denied('Cannot withdraw another actor upload')
    if upload.status == 'deleted' and getattr(upload, 'purge_confirmed', False) is True:
        return WithdrawalFence(upload, upload.generation, False, None, None, True)
    old = upload.status
    if old not in ['withdrawn', 'deleted']:
        upload.status = 'withdrawn'
        upload.generation += 1
    upload.save()
    active = upload.writer_active
    generation = upload.generation
    binding = getattr(upload, 'writer_binding', None)
    manifest_binding = copy.deepcopy(getattr(upload, 'manifest_binding', None))
    if manifest_binding is not None and (active or binding is not None):
        raise Conflict('Overlapping source and manifest obligations')
    if manifest_binding is None and (getattr(upload, 'manifest_reserved_bytes', 0)
                                     or getattr(upload, 'manifest_writer_active', False)):
        raise Conflict('Unbound manifest obligation')
    return WithdrawalFence(upload, generation, active, binding, manifest_binding, False)


def complete_withdrawal(actor, fence, store):
    if fence.already_settled:
        return fence.upload
    if fence.manifest_binding is not None:
        return _withdraw_manifest(actor, fence.upload, fence.generation, fence.manifest_binding, store)
    if fence.active:
        return _withdraw_protected_writer(actor, fence.upload, fence.generation, fence.binding, store)
    # Access is denied before I/O. Failed purge retains charged bytes until retry.
    _confirm_purge(store, fence.upload.id)
    with transaction.atomic():
        quota, current = locked(fence.upload.id)
        if current.status in ['withdrawn', 'deleted']:
            if (current.writer_active or getattr(current, 'writer_binding', None) is not None
                    or getattr(current, 'manifest_binding', None) is not None
                    or getattr(current, 'manifest_reserved_bytes', 0)
                    or getattr(current, 'manifest_writer_active', False)):
                raise Conflict('Writer closure not confirmed')
            settle_withdrawal(quota, current)
        return current


def withdraw(actor, upload_id, store):
    _require_autocommit_io()
    with transaction.atomic():
        fence = fence_withdrawal_in_tx(actor, upload_id)
    return complete_withdrawal(actor, fence, store)
