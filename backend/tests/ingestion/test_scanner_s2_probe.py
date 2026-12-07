"""AUTH-051 S2 probe pieces that need no database: guards, secret scan, authored definitions and the simulated launcher
through the real controller. Real subprocess is blocked in every test; no container is started. The database half of
the probe runs in the PostgreSQL smoke (backend/tests/test_postgres_integration.py, simulated mode)."""
import base64
import hashlib
import importlib.util
import json
import secrets
import shutil
import subprocess
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import pytest

from modules.ingestion.keyring import ALG_HMAC_SHA256, KeyEntry, key_fingerprint
from workers.parser.dispatch_deadline import DispatchDeadline
from workers.parser.dispatch_provisioner import RegistryBinding
from workers.parser.release_gate import SourceIdentity
from workers.parser.scan_result_envelope import binaries_digest, verify_scan_result
from workers.parser.scan_result_mapper import measure_definitions
from workers.parser.scanner_controller import ScanGrant, ScannerController, ScannerControllerError

ROOT = Path(__file__).resolve().parents[3]
_spec = importlib.util.spec_from_file_location('scanner_s2_probe_under_test', Path(__file__).with_name('scanner_s2_probe.py'))
probe = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(probe)
A3 = probe.A3
GOOD_ENV = {'GITHUB_ACTIONS': 'true', 'GITHUB_REF': probe.RESERVED_REF, 'GITHUB_RUN_ATTEMPT': '1'}
IMAGE = 'sha256:' + 'a' * 64


@pytest.fixture(autouse=True)
def _no_real_subprocess():
    with mock.patch.object(subprocess, 'run', side_effect=AssertionError('real subprocess.run')) as run, \
            mock.patch.object(subprocess, 'Popen', side_effect=AssertionError('real subprocess.Popen')) as popen:
        yield
    assert run.call_count == 0 and popen.call_count == 0


def test_real_mode_refuses_outside_the_reserved_first_attempt():
    assert probe.real_mode_refusal(GOOD_ENV, IMAGE) is None
    for env, code in (({**GOOD_ENV, 'GITHUB_ACTIONS': ''}, 'not_github_actions'),
                      ({**GOOD_ENV, 'GITHUB_REF': 'refs/heads/codex/s2-bound-launcher-prep-2026-12-07'}, 'wrong_ref'),
                      ({**GOOD_ENV, 'GITHUB_RUN_ATTEMPT': '2'}, 'not_first_attempt'),
                      ({k: v for k, v in GOOD_ENV.items() if k != 'GITHUB_RUN_ATTEMPT'}, 'not_first_attempt')):
        assert probe.real_mode_refusal(env, IMAGE) == code
    for bad in (None, 'sebaverse-scanner:candidate', 'sha256:' + 'A' * 64, 'repo@sha256:' + 'a' * 64):
        assert probe.real_mode_refusal(GOOD_ENV, bad) == 'image_id_invalid'


def test_real_mode_cli_refuses_before_django_or_docker(capsys, monkeypatch, tmp_path):
    for name in GOOD_ENV:
        monkeypatch.delenv(name, raising=False)
    with mock.patch.object(probe, 'run', side_effect=AssertionError('probe ran')):
        assert probe.main(['--mode', 'real', '--image-id', IMAGE, '--out-dir', str(tmp_path)]) == 2
    assert json.loads(capsys.readouterr().out) == {'authority': 'AUTH-051', 'mode': 'real', 'refused': 'not_github_actions'}
    assert list(tmp_path.iterdir()) == []


def test_simulated_mode_takes_no_image_id(tmp_path):
    with pytest.raises(SystemExit):
        probe.main(['--mode', 'simulated', '--image-id', IMAGE, '--out-dir', str(tmp_path)])


def test_secret_scan_finds_every_encoding(tmp_path):
    material = secrets.token_bytes(32)
    clean = tmp_path / 'clean.json'
    clean.write_text('{"ok": true}')
    for i, form in enumerate((material.hex(), material.hex().upper(), base64.b64encode(material).decode(),
                              base64.urlsafe_b64encode(material).decode().rstrip('='))):
        leaky = tmp_path / f'leak{i}.json'
        leaky.write_text(json.dumps({'x': form}))
        assert probe.find_secret_leaks([clean, leaky], {}, [material]) == [leaky.name]
    assert probe.find_secret_leaks([clean], {'summary': 'k=' + material.hex()}, [material]) == ['summary']
    assert probe.find_secret_leaks([clean], {'summary': '{}'}, [material]) == []


def test_definitions_are_authored_test_signatures_only():
    files = probe.definition_files()
    assert set(files) == {'s2.hdb', 's2.ndb'}
    assert all(not name.endswith(('.cvd', '.cld')) and not name.startswith(('main', 'daily', 'bytecode'))
               for name in files)
    assert b'Sebaverse.Canary.S2' in files['s2.hdb'] and b'Sebaverse.TestOnly.S2Marker' in files['s2.ndb']
    assert probe.MARKER not in probe.CLEAN_PDF and probe.MARKER in probe.HIT_PDF
    assert probe.CLEAN_PDF.startswith(b'%PDF-') and probe.HIT_PDF.startswith(b'%PDF-')
    assert len(probe.EXPECTED_OUTCOMES) == 17


class _Env:
    def __init__(self):
        self.dir = Path(tempfile.mkdtemp(prefix='s2-unit-'))
        self.source = self.dir / 'definitions'
        self.source.mkdir()
        files = probe.definition_files()
        for name, data in files.items():
            (self.source / name).write_bytes(data)
        self.pin = {'files': {n: hashlib.sha256(d).hexdigest() for n, d in files.items()},
                    'created_at': probe.definitions_created_at()}
        self.docker = probe.SimulatedDocker(len(files))
        clock = probe._Clock()
        self.patch = mock.patch.object(A3, 'load_expected_binaries', self.docker.expected_binaries)
        self.patch.start()
        self.launcher = A3.BoundScanLauncher(
            image_ref=self.docker.IMAGE_ID, pinned_image_id=self.docker.IMAGE_ID, definitions_source_dir=self.source,
            definitions_pin=self.pin, canary_bytes=probe.CANARY, canary_signature=probe.CANARY_SIGNATURE,
            runner=self.docker, popen=self.docker.popen, receipts_dir=self.dir / 'receipts',
            scan_timeout=probe.SCAN_TIMEOUT_SECONDS, sleep=clock.sleep, monotonic=clock.monotonic,
            receipt_authority=probe.AUTHORITY)
        self.prepared = self.launcher.prepare()
        self.rules = measure_definitions(self.source, scan_path='/sigs', created_at=self.pin['created_at']).files_sha256

    def close(self):
        self.patch.stop()
        shutil.rmtree(self.dir, ignore_errors=True)


@pytest.fixture
def env():
    e = _Env()
    yield e
    e.close()


def _key(environment=probe.KEY_ENVIRONMENT):
    material = secrets.token_bytes(32)
    return KeyEntry(scanner_id=probe.SCANNER_ID, key_id=key_fingerprint(ALG_HMAC_SHA256, material), alg=ALG_HMAC_SHA256,
                    status='active', environment=environment, not_after=int(time.time()) + 600, material=material)


def _attest(env, raw, key):
    issued = datetime.now(timezone.utc).replace(microsecond=0)  # scan_expires_at must be whole seconds
    issued_ns = time.monotonic_ns()
    sha = hashlib.sha256(raw).hexdigest()
    expected = {'object_id': '11111111-1111-4111-8111-111111111111', 'source_sha256': sha, 'generation': 1,
                'dispatch_id': '22222222-2222-4222-8222-222222222222', 'parser_id': probe.PARSER_ID,
                'media_type': 'application/pdf', 'byte_count': len(raw), 'scope_digest': 'a' * 64}
    grant = ScanGrant(
        supervisor_epoch=probe.EPOCH, expected=expected,
        source_identity=SourceIdentity(device=0, inode=0, byte_count=len(raw), sha256=sha),
        registry=RegistryBinding(registry_id=probe.REGISTRY_ID, scanner_id=probe.SCANNER_ID, parser_id=probe.PARSER_ID,
                                 policy_revision=probe.POLICY_REVISION),
        expected_rules_digest=env.rules,
        deadline=DispatchDeadline.issue(issued_at=issued, issued_monotonic_ns=issued_ns,
                                        authority_cutoff=issued + timedelta(seconds=60)),
        job_expires_at=issued + timedelta(seconds=50), scan_expires_at=issued + timedelta(seconds=45))
    controller = ScannerController(supervisor_epoch=probe.EPOCH, definitions_expected=env.launcher.definitions_expected(),
                                   launch_binding=env.launcher.controller_binding(),
                                   image_pin=env.launcher.controller_image_pin())
    runner = A3.make_scan_run_runner(env.launcher, source_reader=lambda: raw, expected_sha256=sha)
    signed = controller.attest_scan_run(
        supervisor_epoch=probe.EPOCH, grant=grant, scan_key=secrets.token_bytes(32), result_key=key,
        source_reader=lambda: raw, scan_run_runner=runner, now_before=datetime.now(timezone.utc),
        now_before_monotonic_ns=time.monotonic_ns(), now_after=datetime.now(timezone.utc),
        now_after_monotonic_ns=time.monotonic_ns())
    return signed, expected


def test_simulated_clean_scan_signs_an_envelope_the_registry_row_verifies(env):
    key = _key()
    signed, expected = _attest(env, probe.CLEAN_PDF, key)
    from types import MappingProxyType
    payload = verify_scan_result(signed.as_result_envelope_dict(), MappingProxyType({(probe.SCANNER_ID, key.key_id): key}),
                                 environment=probe.KEY_ENVIRONMENT, now=time.time(), expected={
        'dispatch_id': expected['dispatch_id'], 'source_sha256': expected['source_sha256'],
        'byte_count': expected['byte_count'], 'scanner_id': probe.SCANNER_ID, 'definitions_sha256': env.rules,
        'scan_args_sha256': probe.scan_args_digest(),
        'image_id': env.prepared['image_id'], 'binaries_sha256': binaries_digest(env.prepared['binary_sha256']),
        'positive_control': True})
    assert payload['status'] == 'clean'
    [receipt] = list((env.dir / 'receipts').glob('bound-launch-*.json'))
    record = json.loads(receipt.read_text())
    assert record['authority'] == 'AUTH-051' and record['scanner_qualified'] is False and record['launcher_errors'] == []
    assert probe.find_secret_leaks([receipt], {}, [key.material]) == []
    runs = [c for c in env.docker.calls if c[:2] == ['docker', 'run']]
    assert len(runs) == 1 and runs[0][-len(A3.BOUND_CLAMSCAN_ARGV):] == list(A3.BOUND_CLAMSCAN_ARGV)
    for flag in ('--network', 'none', '--read-only', '--cap-drop', 'ALL', '--pids-limit', '--memory', '--cpus'):
        assert flag in runs[0]


def test_simulated_marker_hit_is_never_signed(env):
    with pytest.raises(ScannerControllerError) as caught:
        _attest(env, probe.HIT_PDF, _key())
    assert (caught.value.code, caught.value.scan_status) == ('verdict_rejected', 'infected')


def test_launcher_refuses_an_unknown_receipt_authority(env):
    with pytest.raises(A3.ScanLaunchRefused) as caught:
        A3.BoundScanLauncher(
            image_ref=env.docker.IMAGE_ID, pinned_image_id=env.docker.IMAGE_ID, definitions_source_dir=env.source,
            definitions_pin=env.pin, canary_bytes=probe.CANARY, canary_signature=probe.CANARY_SIGNATURE,
            runner=env.docker, popen=env.docker.popen, receipts_dir=env.dir / 'r2', receipt_authority='AUTH-999')
    assert caught.value.code == 'invalid_config'


def test_write_summary_checks_every_receipt_and_drops_leaky_ones(tmp_path, capsys):
    material = secrets.token_bytes(32)
    receipts = tmp_path / 'receipts'
    receipts.mkdir()
    (receipts / 'bound-launch-1.json').write_text('{"ok": true}')
    (receipts / 'other-receipt.json').write_text(json.dumps({'x': base64.b64encode(material).decode()}))
    code = probe.write_summary(tmp_path, receipts, {'mode': 'real', 'problems': []}, [material])
    written = json.loads((tmp_path / 's2-summary.json').read_text())
    assert code == 1 and written['problems'] == ['secret_leak'] and written['leaked_in'] == ['other-receipt.json']
    assert sorted(p.name for p in receipts.iterdir()) == ['bound-launch-1.json']
    assert material.hex() not in capsys.readouterr().out


def test_write_summary_reports_problems_with_a_nonzero_exit(tmp_path):
    summary = {'mode': 'real', 'problems': ['exception:RuntimeError', 'launch_receipts:0']}
    assert probe.write_summary(tmp_path, tmp_path / 'receipts', summary, [secrets.token_bytes(32)]) == 1
    assert json.loads((tmp_path / 's2-summary.json').read_text())['problems'] == summary['problems']
    assert probe.write_summary(tmp_path, tmp_path / 'receipts', {'mode': 'real', 'problems': []}, []) == 0


def test_probe_never_reraises_past_the_summary_and_counts_launches():
    text = Path(probe.__file__).read_text()
    run_body = text[text.index('def run('):text.index('def write_summary(')]
    assert 'except Exception as error' in run_body and 'problems.append(failure)' in run_body
    assert "len(launch_receipts) != EXPECTED_LAUNCHES" in run_body and probe.EXPECTED_LAUNCHES == 6
    assert "launch.get('launcher_errors') == []" in run_body
