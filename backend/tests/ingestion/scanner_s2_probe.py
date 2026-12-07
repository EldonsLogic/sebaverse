"""AUTH-051 S2 bound-launcher diagnostic probe (prepared; the real mode has never run).

Drives: bound launcher (`tools/proofs/scanner_a3.py` BoundScanLauncher) -> ScannerController.attest_scan_run ->
signed v3 result envelope -> SyntheticAuthorityBridge.record_clean_scan (durable ScanResultInvocation spend on the
real database) -> ReleaseGate -> parser-stage release. Synthetic fixtures and authored test signatures only.

Modes:
- `simulated` (ordinary CI, inside the PostgreSQL smoke): every docker call goes to an in-process fake that never
  starts a process; the expected binary digests are replaced by the fake's own. Proves the probe, bridge, spend and
  gate code paths on real PostgreSQL. It is NOT scanner evidence.
- `real` (only the held S2 workflow on its reserved ref, first attempt): real `docker` CLI against the image ID that
  the workflow built, scanned and verified. Refuses unless GITHUB_ACTIONS, GITHUB_REF and GITHUB_RUN_ATTEMPT match.

Keys: one result key (and scan keys) generated with `secrets` in this process, held only in memory, granted by
setting the server-owned module state for this process only. Never printed, logged, written or uploaded; every file in
the receipts directory and the printed summary are checked for every key encoding before exit.
Registry: an in-process RuntimeAssets row for this probe's scanner only; infra/scanner/approved-assets.json is never
read or written. The parser stage is released by the gate but no parser runs.

Output: one JSON summary on stdout and `s2-summary.json` plus bounded launcher receipts in --out-dir. Exit 0 only when
every case gave its expected outcome.
"""
import argparse
import base64
import hashlib
import importlib.util
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import MappingProxyType, SimpleNamespace
from unittest import mock
from uuid import UUID, uuid4

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'backend'))

AUTHORITY = 'AUTH-051'
RESERVED_REF = 'refs/heads/codex/scanner-s2-authorized-20261207'
SCANNER_ID = 's2-bound-clamav-diagnostic.v1'
# The registered parser identity the release gate binds; the S2 probe never runs a parser.
from workers.parser.digital_pdf import PARSER_ID  # noqa: E402
REGISTRY_ID = 'registry-s2-diagnostic'
POLICY_REVISION = 'policy-s2-2026-12-07'
KEY_ENVIRONMENT = 's2-diagnostic'
EPOCH = 1
SCAN_TIMEOUT_SECONDS = 60
CASE_BUDGET_SECONDS = 40  # a case must submit inside its 45 s grant window
CANARY = b'SEBAVERSE-S2-CANARY-authored-bytes-5d1c\n'
CANARY_SIGNATURE = 'Sebaverse.Canary.S2'
MARKER = b'SEBAVERSE-S2-AUTHORED-TEST-MARKER-not-malware'
CLEAN_PDF = (b'%PDF-1.4\n% Sebaverse S2 synthetic clean fixture (authored, no content)\n'
             b'1 0 obj << /Type /Catalog >> endobj\ntrailer << /Root 1 0 R >>\n%%EOF\n')
HIT_PDF = CLEAN_PDF[:-6] + b'% ' + MARKER + b'\n%%EOF\n'

EXPECTED_OUTCOMES = {
    'clean-accepted': 'accepted',
    'clean-parser-release': 'released',
    'replay-new-bridge-and-gate': 'invalid_argument',
    'replay-same-bridge': 'invalid_argument',
    'replay-fresh-invocation-same-dispatch': 'invalid_argument',
    'tampered-payload-field': 'invalid_argument',
    'tampered-signature': 'invalid_argument',
    'tampered-then-original-accepted': 'accepted',
    'wrong-key': 'invalid_argument',
    'wrong-key-environment': 'invalid_argument',
    'non-clean-controller-refuses': 'verdict_rejected:infected',
    'non-clean-unsigned-result': 'invalid_argument',
    'non-clean-parser-release': 'refused',
    'malformed-empty': 'invalid_argument',
    'malformed-no-signature': 'invalid_argument',
    'malformed-wrong-schema': 'invalid_argument',
    'malformed-not-a-dict': 'invalid_argument',
}
EXPECTED_LAUNCHES = 6  # clean, fresh-invocation replay, tamper, wrong key, wrong environment, non-clean


def _load_a3():
    spec = importlib.util.spec_from_file_location('scanner_a3_s2', ROOT / 'tools' / 'proofs' / 'scanner_a3.py')
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


A3 = _load_a3()


def definitions_created_at(now=None):
    """The authored definitions are written in-run, so they are dated now (the mapper refuses definitions over 24 h
    old). Whole seconds, a few seconds in the past so every grant issued afterwards sees them as already created."""
    now = now or datetime.now(timezone.utc)
    return (now.replace(microsecond=0) - timedelta(seconds=5)).isoformat()


def scan_args_digest():
    """Digest of the bound command shape (the canary target is the launcher's positive control, not the input)."""
    from workers.parser.scan_verdict import clamscan_args_digest
    return clamscan_args_digest(list(A3.BOUND_CLAMSCAN_ARGV[:-1]))


def definition_files():
    """Authored test signatures only: the canary hash signature and one body marker. No official definitions."""
    return {
        's2.hdb': A3.canary_hdb_line(CANARY, CANARY_SIGNATURE) + b'\n',
        's2.ndb': b'Sebaverse.TestOnly.S2Marker:0:*:' + MARKER.hex().encode('ascii') + b'\n',
    }


def secret_forms(material):
    """Every encoding of a key that must never appear in output."""
    return {material, material.hex().encode(), material.hex().upper().encode(),
            base64.b64encode(material), base64.urlsafe_b64encode(material),
            base64.b64encode(material).rstrip(b'='), base64.urlsafe_b64encode(material).rstrip(b'=')}


def find_secret_leaks(paths, texts, materials):
    """Return the names of files/texts containing any encoding of any key (names only, never content)."""
    forms = set()
    for material in materials:
        forms |= secret_forms(material)
    leaks = []
    for path in paths:
        data = Path(path).read_bytes()
        if any(form in data for form in forms):
            leaks.append(str(Path(path).name))
    for label, text in texts.items():
        data = text.encode('utf-8', 'surrogatepass')
        if any(form in data for form in forms):
            leaks.append(label)
    return leaks


# ------------------------------------------------------------------ simulated docker (no process is ever started)
class SimulatedProc:
    def __init__(self, args, returncode, stdout, stderr):
        import io
        self.args, self._rc, self.returncode = args, returncode, None
        self.stdout, self.stderr = io.BytesIO(stdout), io.BytesIO(stderr)

    def poll(self):
        self.returncode = self._rc
        return self.returncode

    def wait(self, timeout=None):
        return self.poll()

    def kill(self):
        pass


class SimulatedDocker:
    """Fake docker CLI for the simulated mode. Emulates clamscan's summary for the authored definitions."""

    IMAGE_ID = 'sha256:' + '5' * 64

    def __init__(self, known):
        self.known = known
        self.binaries = {rel: f'simulated-{rel}'.encode() for rel in A3.EXPECTED_BINARY_SHA256}
        self.calls = []

    def expected_binaries(self, *_args, **_kwargs):
        return {rel: hashlib.sha256(data).hexdigest() for rel, data in self.binaries.items()}

    def __call__(self, cmd, **_kwargs):
        self.calls.append(list(cmd))
        if cmd[:3] == ['docker', 'image', 'inspect']:
            return subprocess.CompletedProcess(cmd, 0, (self.IMAGE_ID + '\n').encode(), b'')
        if cmd[:2] == ['docker', 'create']:
            return subprocess.CompletedProcess(cmd, 0, 'simulated-cid\n', '')
        if cmd[:2] == ['docker', 'cp']:
            Path(cmd[3]).write_bytes(self.binaries[cmd[2].split(':/', 1)[1]])
            return subprocess.CompletedProcess(cmd, 0, '', '')
        if cmd[:2] == ['docker', 'run']:
            raise AssertionError('docker run must go through popen')
        return subprocess.CompletedProcess(cmd, 0, '', '')  # rm, ps (empty: nothing left)

    def popen(self, cmd, **_kwargs):
        self.calls.append(list(cmd))
        mounts = {cmd[i + 1].rsplit(':', 2)[1]: cmd[i + 1].rsplit(':', 2)[0] for i, a in enumerate(cmd) if a == '-v'}
        data = (Path(mounts['/in']) / A3.BOUND_INPUT_NAME).read_bytes()
        hit = MARKER in data
        target = 'Sebaverse.TestOnly.S2Marker.UNOFFICIAL FOUND' if hit else 'OK'
        out = (f'{A3.BOUND_EXPECTED_PATH}: {target}\n{A3.BOUND_CANARY_PATH}: {CANARY_SIGNATURE}.UNOFFICIAL FOUND\n\n'
               f'----------- SCAN SUMMARY -----------\nKnown viruses: {self.known}\nEngine version: 1.4.7\n'
               f'Scanned directories: 0\nScanned files: 2\nInfected files: {2 if hit else 1}\n'
               'Data scanned: 0.00 MB\nTime: 0.010 sec (0 m 0 s)\n').encode()
        return SimulatedProc(list(cmd), 1, out, b'')


class _Clock:
    def __init__(self):
        self.t = 0.0

    def sleep(self, seconds):
        self.t += seconds

    def monotonic(self):
        return self.t


# ------------------------------------------------------------------ guards
def real_mode_refusal(environ, image_id):
    """Fixed refusal code, or None when the real mode may run."""
    if environ.get('GITHUB_ACTIONS') != 'true':
        return 'not_github_actions'
    if environ.get('GITHUB_REF') != RESERVED_REF:
        return 'wrong_ref'
    if environ.get('GITHUB_RUN_ATTEMPT') != '1':
        return 'not_first_attempt'
    if type(image_id) is not str or A3.IMAGE_ID_RE.fullmatch(image_id) is None:
        return 'image_id_invalid'
    return None


# ------------------------------------------------------------------ probe
def run(mode, out_dir, image_id=None):
    import django
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    django.setup()
    from django.contrib.auth import get_user_model
    from django.core.management import call_command
    from django.db import transaction
    from django.utils import timezone as dj_timezone
    from modules.access.models import Course, Enrollment, Entitlement, ScopedResource
    from modules.identity.models import ConsentRecord, GuardianRelationship, Learner, Membership, Tenant
    from modules.ingestion import service as service_module
    from modules.ingestion.authority_bridge import SyntheticAuthorityBridge
    from modules.ingestion.keyring import ALG_HMAC_SHA256, KeyEntry, key_fingerprint
    from modules.ingestion.models import DispatchStageClaim, ScanResultInvocation, UploadQuota
    from modules.ingestion.service import RuntimeAssets, accept_bytes, allocate
    from modules.ingestion.stage_claims import record_parser_claim, record_scanner_claim
    from modules.ingestion.storage import PrivateObjects
    from workers.parser.dispatch_deadline import DispatchDeadline
    from workers.parser.dispatch_provisioner import RegistryBinding
    from workers.parser.release_gate import ReleaseGate, ReleaseGateError, SourceIdentity
    from workers.parser.scan_result_mapper import measure_definitions
    from workers.parser.scanner_controller import ScanGrant, ScannerController, ScannerControllerError

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    receipts = out_dir / 'receipts'
    work = Path(tempfile.mkdtemp(prefix='sebaverse-s2-'))
    materials = []

    def key_entry(environment=KEY_ENVIRONMENT):
        material = secrets.token_bytes(32)
        materials.append(material)
        return KeyEntry(scanner_id=SCANNER_ID, key_id=key_fingerprint(ALG_HMAC_SHA256, material),
                        alg=ALG_HMAC_SHA256, status='active', environment=environment,
                        not_after=int(time.time()) + 3600, material=material)

    def scan_key():
        material = secrets.token_bytes(32)
        materials.append(material)
        return material

    result_key = key_entry()
    unknown_key = key_entry()
    other_environment_key = key_entry(environment='s2-other-environment')
    cases = []
    patches = []
    pin = None
    failure = None
    try:
        call_command('migrate', '--noinput', verbosity=0)
        source = work / 'definitions'
        source.mkdir(mode=0o700)
        files = definition_files()
        for name, data in files.items():
            (source / name).write_bytes(data)
        pin = {'files': {n: hashlib.sha256(d).hexdigest() for n, d in files.items()},
               'created_at': definitions_created_at()}
        if mode == 'simulated':
            known = len(files)
            docker = SimulatedDocker(known)
            patches.append(mock.patch.object(A3, 'load_expected_binaries', docker.expected_binaries))
            patches.append(mock.patch.object(subprocess, 'run', side_effect=AssertionError('real subprocess.run')))
            patches.append(mock.patch.object(subprocess, 'Popen', side_effect=AssertionError('real subprocess.Popen')))
            for p in patches:
                p.start()
            clock = _Clock()
            image_id = SimulatedDocker.IMAGE_ID
            launcher = A3.BoundScanLauncher(
                image_ref=image_id, pinned_image_id=image_id, definitions_source_dir=source, definitions_pin=pin,
                canary_bytes=CANARY, canary_signature=CANARY_SIGNATURE, runner=docker, popen=docker.popen,
                receipts_dir=receipts, scan_timeout=SCAN_TIMEOUT_SECONDS, sleep=clock.sleep,
                monotonic=clock.monotonic, receipt_authority=AUTHORITY)
        else:
            launcher = A3.BoundScanLauncher(
                image_ref=image_id, pinned_image_id=image_id, definitions_source_dir=source, definitions_pin=pin,
                canary_bytes=CANARY, canary_signature=CANARY_SIGNATURE, runner=subprocess.run,
                popen=subprocess.Popen, receipts_dir=receipts, scan_timeout=SCAN_TIMEOUT_SECONDS,
                receipt_authority=AUTHORITY)
        prepared = launcher.prepare()  # resolves the image ID and verifies binaries before any scan
        rules_digest = measure_definitions(source, scan_path=A3.BOUND_SIGS_MOUNT,
                                           created_at=pin['created_at']).files_sha256
        from workers.parser.scan_result_envelope import binaries_digest
        assets = RuntimeAssets(({
            'kind': 'scanner', 'id': SCANNER_ID, 'reviewed': True, 'scope': 'authored_fixture_only',
            'source_hashes': [hashlib.sha256(CLEAN_PDF).hexdigest(), hashlib.sha256(HIT_PDF).hexdigest()],
            'definitions_sha256': rules_digest, 'scan_args_sha256': scan_args_digest(),
            'image_id': prepared['image_id'], 'binaries_sha256': binaries_digest(prepared['binary_sha256']),
            'positive_control': True},))
        # Server-owned module state for this process only (never a parameter, never a file).
        service_module.RUNTIME_ASSETS = assets
        service_module.SCAN_RESULT_KEYS = MappingProxyType({(SCANNER_ID, result_key.key_id): result_key})
        service_module.SCAN_RESULT_KEY_ENVIRONMENT = KEY_ENVIRONMENT
        store = PrivateObjects(work / 'private')

        def record(name, outcome, **extra):
            cases.append({'case': name, 'outcome': outcome, 'expected': EXPECTED_OUTCOMES[name], **extra})

        def world(payload):
            token = uuid4().hex
            users = get_user_model()
            actor = users.objects.create_user(username='s2-learner-' + token)
            guardian = users.objects.create_user(username='s2-guardian-' + token)
            tenant = Tenant.objects.create()
            Membership.objects.create(tenant=tenant, actor=actor, role='learner')
            Membership.objects.create(tenant=tenant, actor=guardian, role='guardian')
            learner = Learner.objects.create(tenant=tenant, actor=actor)
            now = dj_timezone.now()
            started = now - timedelta(minutes=5)
            relation = GuardianRelationship.objects.create(guardian=guardian, learner=learner, verified_at=started,
                                                           verification_ref='fixture.s2')
            ConsentRecord.objects.create(relationship=relation, purpose='tutoring', notice_version='fixture.v1',
                                         notice_locale='ar-EG', evidence_ref='fixture.s2', granted_at=started,
                                         expires_at=now + timedelta(hours=1))
            course = Course.objects.create(tenant=tenant, edition_id='fixture.s2', edition_version=1)
            enrollment = Enrollment.objects.create(learner=learner, course=course)
            Entitlement.objects.create(enrollment=enrollment, purpose='tutoring', starts_at=started,
                                       expires_at=now + timedelta(hours=1), remaining_units=99)
            resource = ScopedResource.objects.create(learner=learner, course=course, kind='file', purpose='tutoring',
                                                     edition_id=course.edition_id, edition_version=1)
            UploadQuota.objects.create(learner=learner, course=course, limit_bytes=100000)
            upload = allocate(actor, resource.pk, token, {'byte_count': len(payload), 'media_type': 'application/pdf',
                                                          'rights_claim': 'Authored synthetic fixture only.'})
            accept_bytes(actor, upload.pk, [payload], store)
            return upload

        def dispatch(payload, authority):
            """Committed scanner claim, bridge registration and scanner-stage release; returns the captured bytes."""
            upload = world(payload)
            with transaction.atomic():
                _, locked = service_module.locked(upload.pk)
                locked.status = 'processing'
                locked.dispatch_id = uuid4()
                locked.save()
                claim = record_scanner_claim(locked, uuid4(), SCANNER_ID)
            register(authority, claim, payload)
            captured = []

            def capture():
                captured.append(bytes(payload))
                return True
            authority.release_stage(claim.pk, authority._registrations[claim.dispatch_id].source_identity, capture)
            assert captured == [payload]
            return SimpleNamespace(upload=upload, claim=claim, data=captured[0])

        def register(authority, claim, payload):
            now = dj_timezone.now()
            source_identity = SourceIdentity(device=0, inode=0, byte_count=len(payload),
                                             sha256=hashlib.sha256(payload).hexdigest())
            deadline = DispatchDeadline.issue(issued_at=now, issued_monotonic_ns=time.monotonic_ns(),
                                              authority_cutoff=now + timedelta(seconds=120))
            authority.register_claim(claim.pk, PARSER_ID, source_identity, deadline, now + timedelta(seconds=90))

        def attest(authority, job, *, key=result_key):
            """One real (or simulated) bound scan through the controller. Returns (signed result, grant)."""
            registration = authority._registrations[job.claim.dispatch_id]
            issued = datetime.now(timezone.utc).replace(microsecond=0)  # scan_expires_at must be whole seconds
            issued_ns = time.monotonic_ns()
            grant = ScanGrant(
                supervisor_epoch=EPOCH, expected=dict(registration.expected),
                source_identity=registration.source_identity,
                registry=RegistryBinding(registry_id=REGISTRY_ID, scanner_id=SCANNER_ID,
                                         parser_id=registration.expected['parser_id'], policy_revision=POLICY_REVISION),
                expected_rules_digest=rules_digest,
                deadline=DispatchDeadline.issue(issued_at=issued, issued_monotonic_ns=issued_ns,
                                                authority_cutoff=issued + timedelta(seconds=60)),
                job_expires_at=issued + timedelta(seconds=50), scan_expires_at=issued + timedelta(seconds=45))
            controller = ScannerController(supervisor_epoch=EPOCH, definitions_expected=launcher.definitions_expected(),
                                           launch_binding=launcher.controller_binding(),
                                           image_pin=launcher.controller_image_pin())
            runner = A3.make_scan_run_runner(launcher, source_reader=lambda: job.data,
                                             expected_sha256=registration.expected['source_sha256'])
            before, before_ns = datetime.now(timezone.utc), time.monotonic_ns()
            signed = controller.attest_scan_run(
                supervisor_epoch=EPOCH, grant=grant, scan_key=scan_key(), result_key=key,
                source_reader=lambda: job.data, scan_run_runner=lambda inv: runner(inv),
                now_before=before, now_before_monotonic_ns=before_ns,
                now_after=datetime.now(timezone.utc), now_after_monotonic_ns=time.monotonic_ns())
            if time.monotonic_ns() - issued_ns > CASE_BUDGET_SECONDS * 10**9:
                raise RuntimeError('case_budget_exceeded')
            return signed, grant

        def present(authority, job, envelope, grant):
            try:
                authority.record_clean_scan(job.claim.pk, envelope, grant.scan_expires_at)
                return 'accepted'
            except ReleaseGateError as error:
                return error.code

        def spends(job):
            return ScanResultInvocation.objects.filter(dispatch_id=job.claim.dispatch_id).count()

        def clean_recorded(gate, job):
            state = gate._dispatches.get(str(job.claim.dispatch_id))
            return state is not None and state.clean_scan is not None

        def parser_release(authority, job):
            parser_claim = record_parser_claim(DispatchStageClaim.objects.get(pk=job.claim.pk).upload, job.claim,
                                               PARSER_ID)
            captured = []
            try:
                authority.release_stage(parser_claim.pk, authority._registrations[job.claim.dispatch_id].source_identity,
                                        lambda: captured.append(True) or True)
            except ReleaseGateError:
                return 'refused'
            return 'released' if captured == [True] else 'not_captured'

        # 1. Clean: accepted once, gate records it, parser stage can be released.
        gate, authority = ReleaseGate(supervisor_epoch=EPOCH), None
        authority = SyntheticAuthorityBridge(gate, EPOCH)
        clean = dispatch(CLEAN_PDF, authority)
        signed, grant = attest(authority, clean)
        envelope = signed.as_result_envelope_dict()
        record('clean-accepted', present(authority, clean, envelope, grant),
               spends=spends(clean), gate_clean=clean_recorded(gate, clean))
        record('clean-parser-release', parser_release(authority, clean))

        # 2. Replay: same envelope on the same bridge, then on a new bridge and gate (restart); fresh invocation.
        record('replay-same-bridge', present(authority, clean, envelope, grant), spends=spends(clean))
        gate_b = ReleaseGate(supervisor_epoch=EPOCH)
        authority_b = SyntheticAuthorityBridge(gate_b, EPOCH)
        register(authority_b, clean.claim, CLEAN_PDF)
        authority_b.release_stage(clean.claim.pk, authority_b._registrations[clean.claim.dispatch_id].source_identity,
                                  lambda: True)
        record('replay-new-bridge-and-gate', present(authority_b, clean, envelope, grant), spends=spends(clean),
               gate_clean=clean_recorded(gate_b, clean))
        fresh, fresh_grant = attest(authority_b, clean)
        record('replay-fresh-invocation-same-dispatch',
               present(authority_b, clean, fresh.as_result_envelope_dict(), fresh_grant), spends=spends(clean),
               gate_clean=clean_recorded(gate_b, clean))

        # 3. Tampered: field changed under the same signature; signature changed; then the original is accepted.
        gate_t = ReleaseGate(supervisor_epoch=EPOCH)
        authority_t = SyntheticAuthorityBridge(gate_t, EPOCH)
        job_t = dispatch(CLEAN_PDF, authority_t)
        signed_t, grant_t = attest(authority_t, job_t)
        original = signed_t.as_result_envelope_dict()
        field_tamper = {'payload': {**original['payload'], 'byte_count': original['payload']['byte_count'] + 1},
                        'signature': original['signature']}
        record('tampered-payload-field', present(authority_t, job_t, field_tamper, grant_t), spends=spends(job_t))
        sig = original['signature']
        flipped = ('0' if sig[-1] != '0' else '1') if type(sig) is str else sig
        sig_tamper = {'payload': dict(original['payload']), 'signature': sig[:-1] + flipped}
        record('tampered-signature', present(authority_t, job_t, sig_tamper, grant_t), spends=spends(job_t))
        record('tampered-then-original-accepted', present(authority_t, job_t, original, grant_t),
               spends=spends(job_t), gate_clean=clean_recorded(gate_t, job_t))

        # 4. Wrong key (not in the keyring) and wrong key environment: refused before any spend.
        gate_k = ReleaseGate(supervisor_epoch=EPOCH)
        authority_k = SyntheticAuthorityBridge(gate_k, EPOCH)
        job_k = dispatch(CLEAN_PDF, authority_k)
        signed_k, grant_k = attest(authority_k, job_k, key=unknown_key)
        record('wrong-key', present(authority_k, job_k, signed_k.as_result_envelope_dict(), grant_k),
               spends=spends(job_k))
        service_module.SCAN_RESULT_KEYS = MappingProxyType({(SCANNER_ID, result_key.key_id): result_key,
                                                            (SCANNER_ID, other_environment_key.key_id): other_environment_key})
        signed_e, grant_e = attest(authority_k, job_k, key=other_environment_key)
        record('wrong-key-environment', present(authority_k, job_k, signed_e.as_result_envelope_dict(), grant_e),
               spends=spends(job_k), gate_clean=clean_recorded(gate_k, job_k))
        service_module.SCAN_RESULT_KEYS = MappingProxyType({(SCANNER_ID, result_key.key_id): result_key})

        # 5. Non-clean: the authored marker is found; the controller signs nothing; unsigned results are refused.
        gate_n = ReleaseGate(supervisor_epoch=EPOCH)
        authority_n = SyntheticAuthorityBridge(gate_n, EPOCH)
        job_n = dispatch(HIT_PDF, authority_n)
        try:
            attest(authority_n, job_n)
            outcome = 'signed'
        except ScannerControllerError as error:
            outcome = f'{error.code}:{error.scan_status}'
        record('non-clean-controller-refuses', outcome, spends=spends(job_n))
        record('non-clean-unsigned-result', present(authority_n, job_n, {'status': 'infected'}, SimpleNamespace(
            scan_expires_at=datetime.now(timezone.utc) + timedelta(seconds=30))), spends=spends(job_n))
        record('non-clean-parser-release', parser_release(authority_n, job_n), gate_clean=clean_recorded(gate_n, job_n))

        # 6. Malformed envelopes: refused before any spend.
        soon = SimpleNamespace(scan_expires_at=datetime.now(timezone.utc) + timedelta(seconds=30))
        for name, bad in (('malformed-empty', {}), ('malformed-no-signature', {'payload': dict(original['payload'])}),
                          ('malformed-wrong-schema', {'payload': {**original['payload'], 'schema': 'sebaverse.scan-result.v0'},
                                                      'signature': original['signature']}),
                          ('malformed-not-a-dict', ['payload'])):
            record(name, present(authority_n, job_n, bad, soon), spends=spends(job_n))
    except Exception as error:  # noqa: BLE001 - recorded as a fixed class name; the leak check and summary still run
        failure = 'exception:' + (type(error).__name__ if re.fullmatch(r'\w{1,60}', type(error).__name__) else 'other')
        if isinstance(error, ScannerControllerError):
            failure += ':' + str(error.code)[:40]
    finally:
        for p in reversed(patches):
            p.stop()
        service_module.RUNTIME_ASSETS = RuntimeAssets()
        service_module.SCAN_RESULT_KEYS = MappingProxyType({})
        service_module.SCAN_RESULT_KEY_ENVIRONMENT = None
        shutil.rmtree(work, ignore_errors=True)

    problems = [c['case'] for c in cases if c['outcome'] != c['expected']]
    problems += [name for name in EXPECTED_OUTCOMES if name not in {c['case'] for c in cases}]
    spend_rules = {'clean-accepted': 1, 'replay-same-bridge': 1, 'replay-new-bridge-and-gate': 1,
                   'replay-fresh-invocation-same-dispatch': 1, 'tampered-payload-field': 0, 'tampered-signature': 0,
                   'tampered-then-original-accepted': 1, 'wrong-key': 0, 'wrong-key-environment': 0,
                   'non-clean-controller-refuses': 0, 'non-clean-unsigned-result': 0}
    spend_rules.update({name: 0 for name in EXPECTED_OUTCOMES if name.startswith('malformed-')})
    gate_rules = {'clean-accepted': True, 'replay-new-bridge-and-gate': False,
                  'replay-fresh-invocation-same-dispatch': False, 'tampered-then-original-accepted': True,
                  'wrong-key-environment': False, 'non-clean-parser-release': False}
    for c in cases:
        if c['case'] in spend_rules and c.get('spends') != spend_rules[c['case']]:
            problems.append(c['case'] + ':spends')
        if c['case'] in gate_rules and c.get('gate_clean') != gate_rules[c['case']]:
            problems.append(c['case'] + ':gate')
    if failure is not None:
        problems.append(failure)
    launch_receipts = sorted(receipts.glob('bound-launch-*.json')) if receipts.exists() else []
    if len(launch_receipts) != EXPECTED_LAUNCHES:
        problems.append(f'launch_receipts:{len(launch_receipts)}')
    for path in launch_receipts:
        try:
            launch = json.loads(path.read_text(encoding='utf-8'))
        except ValueError:
            launch = {}
        if not (type(launch) is dict and launch.get('authority') == AUTHORITY and launch.get('launcher_errors') == []):
            problems.append('launch_receipt_not_clean:' + path.name[:80])
    summary = {
        'schema_version': 1, 'authority': AUTHORITY, 'mode': mode, 'github_sha': os.environ.get('GITHUB_SHA'),
        'scanner_qualified': False,
        'note': ('S2 diagnostic. Simulated mode starts no container and is not scanner evidence. Real mode is one '
                 'diagnostic run on authored signatures and synthetic fixtures; it qualifies nothing.'),
        'image_id': image_id, 'scanner_id': SCANNER_ID, 'definitions_files': pin['files'] if pin else None,
        'definitions_created_at': pin['created_at'] if pin else None, 'canary_sha256': hashlib.sha256(CANARY).hexdigest(),
        'fixtures_sha256': {'clean': hashlib.sha256(CLEAN_PDF).hexdigest(), 'hit': hashlib.sha256(HIT_PDF).hexdigest()},
        'cases': cases, 'launch_receipts': [p.name for p in launch_receipts], 'problems': problems,
        'parser_executed': False, 'keys': 'generated in process memory; never written; checked absent from output',
    }
    return write_summary(out_dir, receipts, summary, materials)


def write_summary(out_dir, receipts, summary, materials):
    """Leak-check every receipt the workflow uploads and the summary, then write s2-summary.json (the workflow keeps
    receipts only when this file exists). Returns the exit code."""
    text = json.dumps(summary, indent=2, sort_keys=True)
    every_receipt = sorted(Path(receipts).glob('*.json')) if Path(receipts).exists() else []
    leaks = find_secret_leaks(every_receipt, {'summary': text}, materials)
    if leaks:
        for name in leaks:  # never keep a file that might hold key material
            (Path(receipts) / name).unlink(missing_ok=True)
        summary = {'schema_version': 1, 'authority': AUTHORITY, 'mode': summary.get('mode'),
                   'problems': ['secret_leak'], 'leaked_in': leaks}
        text = json.dumps(summary, indent=2, sort_keys=True)
    (Path(out_dir) / 's2-summary.json').write_text(text + '\n', encoding='utf-8')
    print(text)
    return 0 if not summary['problems'] else 1

def main(argv=None):
    parser = argparse.ArgumentParser(description='AUTH-051 S2 bound-launcher diagnostic probe.')
    parser.add_argument('--mode', choices=('simulated', 'real'), required=True)
    parser.add_argument('--out-dir', type=Path, required=True)
    parser.add_argument('--image-id', default=None)
    args = parser.parse_args(argv)
    if args.mode == 'real':
        refusal = real_mode_refusal(os.environ, args.image_id)
        if refusal:
            print(json.dumps({'authority': AUTHORITY, 'mode': 'real', 'refused': refusal}))
            return 2
    elif args.image_id is not None:
        parser.error('--image-id is only for the real mode')
    return run(args.mode, args.out_dir, args.image_id)


if __name__ == '__main__':
    raise SystemExit(main())
