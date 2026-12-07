"""AUTH-042 P1: bound launcher -> ScannerController.attest_scan_run -> P3 result envelope, with a fake docker runner.

Synthetic only. subprocess.run/Popen are patched to raise for every test here; no Docker, clamscan or network.
"""
import hashlib
import importlib.util
import io
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest import mock

import pytest

from workers.parser import scanner_controller as scanner_controller_module
from workers.parser.scan_result_envelope import binaries_digest, verify_scan_result
from tests.ingestion.scan_result_fixture import keyring as _result_keyring
from workers.parser.scan_result_mapper import measure_definitions
from workers.parser.scanner_controller import (
    REASON_CODES,
    ScannerController,
    ScannerControllerError,
    ScanRunRecord,
    SignedScanResult,
)

from .test_scanner_controller import (
    CREATED,
    EPOCH_1,
    ISSUED_AT,
    ISSUED_MONOTONIC_NS,
    RESULT_KEY_A,
    SCAN_KEY_A,
    SECOND_NS,
    _clean_pdf_bytes,
    _make_grant,
)

ROOT = Path(__file__).resolve().parents[3]
NOW_BEFORE = ISSUED_AT.replace(second=2)
NOW_AFTER = ISSUED_AT.replace(second=5)
IMG = "sha256:" + "1" * 64
OTHER_IMG = "sha256:" + "2" * 64
CANARY = b"SEBAVERSE-P1-CANARY-authored-bytes-0b7e\n"
CANARY_SIG = "Sebaverse.Canary.P1"


def _load_a3():
    sys.path.insert(0, str(ROOT))
    spec = importlib.util.spec_from_file_location("scanner_a3_p1_binding", ROOT / "tools" / "proofs" / "scanner_a3.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


A3 = _load_a3()
BIN_DATA = {rel: f"bin-{rel}".encode() for rel in A3.EXPECTED_BINARY_SHA256}
BIN_HASHES = {rel: hashlib.sha256(b).hexdigest() for rel, b in BIN_DATA.items()}


@pytest.fixture(autouse=True)
def _no_real_subprocess():
    with mock.patch.object(subprocess, "run", side_effect=AssertionError("real subprocess.run")) as run, \
            mock.patch.object(subprocess, "Popen", side_effect=AssertionError("real subprocess.Popen")) as popen, \
            mock.patch.object(A3, "load_expected_binaries", return_value=dict(BIN_HASHES)):
        yield
    assert run.call_count == 0 and popen.call_count == 0


def _sig_files():
    return {"p1.hdb": A3.canary_hdb_line(CANARY, CANARY_SIG) + b"\n" + b"0" * 32 + b":5:Sebaverse.TestOnly.Other\n",
            "p1.ndb": b"Sebaverse.TestOnly.Marker:0:*:414243\n"}


def _stdout(target="OK", canary=f"{CANARY_SIG}.UNOFFICIAL FOUND", known=3, target_path="/in/input.bin"):
    return (f"{target_path}: {target}\n/in/canary.bin: {canary}\n\n----------- SCAN SUMMARY -----------\n"
            f"Known viruses: {known}\nEngine version: 1.4.7\nScanned directories: 0\nScanned files: 2\n"
            "Infected files: 1\nData scanned: 0.00 MB\nTime: 0.010 sec (0 m 0 s)\n").encode()


class FakeProc:
    """Popen-protocol fake; `hang=True` never exits until killed."""

    def __init__(self, args, returncode, stdout, stderr, hang=False):
        self.args, self._rc, self.returncode, self.hang, self.killed = args, returncode, None, hang, False
        self.stdout = stdout if hasattr(stdout, "read") else io.BytesIO(stdout or b"")
        self.stderr = stderr if hasattr(stderr, "read") else io.BytesIO(stderr or b"")

    def poll(self):
        if self.hang and not self.killed:
            return None
        self.returncode = -9 if self.killed else self._rc
        return self.returncode

    def wait(self, timeout=None):
        if self.poll() is None:
            raise subprocess.TimeoutExpired(self.args, timeout)
        return self.returncode

    def kill(self):
        self.killed = True


class FakeDocker:
    def popen(self, cmd, **kw):
        self.calls.append(list(cmd))
        try:
            out = self.scan(cmd, kw)
        except subprocess.TimeoutExpired:
            return FakeProc(cmd, None, b"", b"", hang=True)
        return FakeProc(out.args, out.returncode, out.stdout, out.stderr)

    def __init__(self, scan=None, ids=None):
        self.scan = scan or (lambda cmd, kw: subprocess.CompletedProcess(cmd, 1, _stdout(), b""))
        self.ids = list(ids or [])
        self.calls = []

    def __call__(self, cmd, **kw):
        self.calls.append(list(cmd))
        if cmd[:3] == ["docker", "image", "inspect"]:
            return subprocess.CompletedProcess(cmd, 0, ((self.ids.pop(0) if self.ids else IMG) + "\n").encode(), b"")
        if cmd[:2] == ["docker", "create"]:
            return subprocess.CompletedProcess(cmd, 0, "cid1\n", "")
        if cmd[:2] == ["docker", "cp"]:
            Path(cmd[3]).write_bytes(BIN_DATA[cmd[2].split(":/", 1)[1]])
            return subprocess.CompletedProcess(cmd, 0, "", "")
        if cmd[:2] == ["docker", "run"]:
            raise AssertionError("docker run must go through popen")
        return subprocess.CompletedProcess(cmd, 0, "", "")


class Clock:
    def __init__(self):
        self.t = 0.0

    def sleep(self, s):
        self.t += s

    def monotonic(self):
        return self.t


@pytest.fixture
def env():
    tmp = Path(tempfile.mkdtemp(prefix="p1-e2e-"))
    src = tmp / "pinned"
    src.mkdir()
    for name, data in _sig_files().items():
        (src / name).write_bytes(data)
    pin = {"files": {n: hashlib.sha256(d).hexdigest() for n, d in _sig_files().items()}, "created_at": CREATED}
    yield tmp, src, pin
    shutil.rmtree(tmp, ignore_errors=True)


def _setup(env, docker, *, binding_over=None, prepare=True, image_pin=None):
    tmp, src, pin = env
    clock = Clock()
    launcher = A3.BoundScanLauncher(image_ref="repo@sha256:" + "9" * 64, pinned_image_id=IMG,
                                    definitions_source_dir=src, definitions_pin=pin, canary_bytes=CANARY,
                                    canary_signature=CANARY_SIG, runner=docker, popen=docker.popen,
                                    receipts_dir=tmp / "receipts", scan_timeout=0.3, sleep=clock.sleep,
                                    monotonic=clock.monotonic)
    if prepare:
        launcher.prepare()
    raw = _clean_pdf_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    rules = measure_definitions(src, scan_path="/sigs", created_at=CREATED).files_sha256
    grant = _make_grant(raw, expected_rules_digest=rules)
    binding = {**launcher.controller_binding(), **(binding_over or {})}
    ctrl = ScannerController(supervisor_epoch=EPOCH_1, definitions_expected=launcher.definitions_expected(),
                             launch_binding=binding,
                             image_pin=launcher.controller_image_pin() if image_pin is None else image_pin)
    return launcher, ctrl, grant, raw, sha


def _attest(ctrl, grant, raw, runner):
    return ctrl.attest_scan_run(
        supervisor_epoch=EPOCH_1, grant=grant, scan_key=SCAN_KEY_A, result_key=RESULT_KEY_A, source_reader=lambda: raw,
        scan_run_runner=runner, now_before=NOW_BEFORE, now_before_monotonic_ns=ISSUED_MONOTONIC_NS + 2 * SECOND_NS,
        now_after=NOW_AFTER, now_after_monotonic_ns=ISSUED_MONOTONIC_NS + 5 * SECOND_NS)


def test_end_to_end_clean_path_signs_verifiable_result_envelope(env):
    docker = FakeDocker()
    launcher, ctrl, grant, raw, sha = _setup(env, docker)
    runs, mapped_argv = [], []
    real_launch, real_map = launcher.launch, scanner_controller_module.map_scan_run

    def spy_launch(*a, **kw):
        runs.append(real_launch(*a, **kw))
        return runs[-1]

    def spy_map(**kw):
        mapped_argv.append(kw["argv"])
        return real_map(**kw)

    runner = A3.make_scan_run_runner(launcher, source_reader=lambda: raw, expected_sha256=sha)
    with mock.patch.object(launcher, "launch", spy_launch), \
            mock.patch.object(scanner_controller_module, "map_scan_run", spy_map):
        result = _attest(ctrl, grant, raw, runner)
    assert type(result) is SignedScanResult
    [run] = runs
    # The argv the launcher executed is the exact list object the controller handed to the mapper.
    assert mapped_argv[0] is run.clamscan_argv
    assert list(run.docker_argv[-len(run.clamscan_argv):]) == run.clamscan_argv
    assert run.image_id == IMG and run.binary_sha256 == BIN_HASHES
    assert [c for c in docker.calls if c[:2] == ["docker", "run"]] == [list(run.docker_argv)]
    assert f"sebaverse-p1-{result.invocation_id}" in run.docker_argv
    payload = verify_scan_result(result.as_result_envelope_dict(), _result_keyring(RESULT_KEY_A),
                                 environment="synthetic", expected={
        "dispatch_id": grant.dispatch_id, "source_sha256": sha, "byte_count": len(raw),
        "scanner_id": grant.registry.scanner_id, "definitions_sha256": grant.expected_rules_digest,
        "scan_args_sha256": A3_SCAN_ARGS_DIGEST(), "image_id": IMG,
        "binaries_sha256": binaries_digest(BIN_HASHES), "positive_control": True,
    }, now=NOW_AFTER.timestamp())
    assert payload["invocation_id"] == result.invocation_id and payload["status"] == "clean"
    assert payload["schema"] == "sebaverse.scan-result.v3" and payload["key_id"] == RESULT_KEY_A.key_id


def A3_SCAN_ARGS_DIGEST():
    from workers.parser.scan_verdict import clamscan_args_digest
    return clamscan_args_digest(list(A3.BOUND_CLAMSCAN_ARGV[:-1]))


def _scan(stdout, code=1, stderr=b""):
    return lambda cmd, kw: subprocess.CompletedProcess(cmd, code, stdout, stderr)


def _swap_input(cmd, kw):
    src = next(Path(cmd[i + 1].rsplit(":", 2)[0]) for i, a in enumerate(cmd) if a == "-v" and ":/in:" in cmd[i + 1])
    src.chmod(0o755)
    (src / "input.bin").unlink()
    (src / "input.bin").write_bytes(b"swapped")
    return subprocess.CompletedProcess(cmd, 1, _stdout(), b"")


def _timeout(cmd, kw):
    raise subprocess.TimeoutExpired(cmd, kw["timeout"])


MAPPER_REJECTIONS = {
    "canary_missing": (_scan(_stdout().replace(f"/in/canary.bin: {CANARY_SIG}.UNOFFICIAL FOUND\n".encode(), b"")),
                       "canary_not_reported"),
    "canary_wrong_signature": (_scan(_stdout(canary="Sebaverse.Canary.P2 FOUND")), "canary_signature_mismatch"),
    "known_viruses_mismatch": (_scan(_stdout(known=4)), "known_signatures_mismatch"),
    "scanned_path_differs": (_scan(_stdout(target_path="/in/other.bin")), "file_line_path_mismatch"),
    "target_infected": (_scan(_stdout(target="Eicar.Test FOUND").replace(b"Infected files: 1", b"Infected files: 2")),
                        "signature_found"),
    "stderr_text": (_scan(_stdout(), stderr=b"LibClamAV Warning: something"), "stderr_not_empty"),
}


@pytest.mark.parametrize("name", sorted(MAPPER_REJECTIONS))
def test_mapper_rejections_through_controller(env, name):
    scan, reason = MAPPER_REJECTIONS[name]
    launcher, ctrl, grant, raw, sha = _setup(env, FakeDocker(scan))
    with pytest.raises(ScannerControllerError) as exc:
        _attest(ctrl, grant, raw, A3.make_scan_run_runner(launcher, source_reader=lambda: raw, expected_sha256=sha))
    assert exc.value.code == "verdict_rejected"
    assert reason in exc.value.scan_reasons
    assert exc.value.scan_status != "clean"
    assert ctrl.is_dispatch_consumed(grant.dispatch_id)


LAUNCHER_FAILURES = {
    "timeout": _timeout,
    "docker_125": _scan(b"", code=125),
    "docker_126": _scan(b"", code=126),
    "docker_127": _scan(b"", code=127),
    "truncated": _scan(_stdout() + b"x" * (A3.BOUND_MAX_OUTPUT_BYTES + 1)),
    "input_swapped": _swap_input,
    "args_injected": lambda cmd, kw: subprocess.CompletedProcess(cmd + ["--database=/x"], 1, _stdout(), b""),
}


@pytest.mark.parametrize("name", sorted(LAUNCHER_FAILURES))
def test_launcher_errors_never_reach_signing(env, name):
    launcher, ctrl, grant, raw, sha = _setup(env, FakeDocker(LAUNCHER_FAILURES[name]))
    with pytest.raises(ScannerControllerError) as exc:
        _attest(ctrl, grant, raw, A3.make_scan_run_runner(launcher, source_reader=lambda: raw, expected_sha256=sha))
    assert exc.value.code == "runner_failed"
    assert ctrl.is_dispatch_consumed(grant.dispatch_id)


def test_image_id_changed_is_refused_before_run(env):
    docker = FakeDocker(ids=[IMG, OTHER_IMG])
    launcher, ctrl, grant, raw, sha = _setup(env, docker)
    with pytest.raises(ScannerControllerError) as exc:
        _attest(ctrl, grant, raw, A3.make_scan_run_runner(launcher, source_reader=lambda: raw, expected_sha256=sha))
    assert exc.value.code == "runner_failed"
    assert not [c for c in docker.calls if c[:2] == ["docker", "run"]]


def test_unprepared_launcher_and_source_mismatch_refused(env):
    docker = FakeDocker()
    launcher, ctrl, grant, raw, sha = _setup(env, docker, prepare=False)
    with pytest.raises(ScannerControllerError) as exc:
        _attest(ctrl, grant, raw, A3.make_scan_run_runner(launcher, source_reader=lambda: raw, expected_sha256=sha))
    assert exc.value.code == "runner_failed"
    launcher, ctrl, grant, raw, sha = _setup(env, docker)
    with pytest.raises(ScannerControllerError) as exc:
        _attest(ctrl, grant, raw, A3.make_scan_run_runner(launcher, source_reader=lambda: raw + b"x",
                                                          expected_sha256=sha))
    assert exc.value.code == "runner_failed"
    assert not [c for c in docker.calls if c[:2] == ["docker", "run"]]


def test_canary_path_equal_to_target_in_binding_is_rejected(env):
    launcher, ctrl, grant, raw, sha = _setup(env, FakeDocker(), binding_over={"canary_path": "/in/input.bin"})
    with pytest.raises(ScannerControllerError) as exc:
        _attest(ctrl, grant, raw, A3.make_scan_run_runner(launcher, source_reader=lambda: raw, expected_sha256=sha))
    assert exc.value.code == "verdict_rejected"
    assert "canary_path_conflict" in exc.value.scan_reasons
    assert "definitions_identity_unknown" in exc.value.scan_reasons


def test_known_count_comes_from_controller_binding(env):
    launcher, ctrl, grant, raw, sha = _setup(env, FakeDocker(), binding_over={"expected_known_signatures": 4})
    with pytest.raises(ScannerControllerError) as exc:
        _attest(ctrl, grant, raw, A3.make_scan_run_runner(launcher, source_reader=lambda: raw, expected_sha256=sha))
    assert "known_signatures_mismatch" in exc.value.scan_reasons


def _record_from_launch(launcher, raw, sha, inv, **over):
    run = launcher.launch(raw, expected_sha256=sha, invocation_id=inv)
    base = dict(invocation_id=inv, exit_code=run.exit_code, stdout=run.stdout, stderr=run.stderr,
                timed_out=run.timed_out, argv=run.clamscan_argv, expected_path="/in/input.bin",
                input_size=len(raw), sha256_before=run.sha256_before, sha256_after=run.sha256_after,
                claimed_sha256=sha, definitions_before=run.definitions_before, definitions_after=run.definitions_after,
                image_id=run.image_id, binary_sha256=dict(run.binary_sha256))
    base.update(over)
    return ScanRunRecord(**base)


def test_runner_cannot_choose_expected_path(env):
    scan = _scan(_stdout(target_path="/in/other.bin"))
    launcher, ctrl, grant, raw, sha = _setup(env, FakeDocker(scan))
    argv = [a if a != "/in/input.bin" else "/in/other.bin" for a in A3.BOUND_CLAMSCAN_ARGV]
    with pytest.raises(ScannerControllerError) as exc:
        _attest(ctrl, grant, raw, lambda inv: _record_from_launch(
            launcher, raw, sha, inv, expected_path="/in/other.bin", argv=argv))
    assert exc.value.code == "verdict_rejected"
    assert "argv_target_mismatch" in exc.value.scan_reasons


def test_definitions_created_at_must_equal_pinned_record(env):
    tmp, src, pin = env
    launcher, ctrl, grant, raw, sha = _setup(env, FakeDocker())
    other = (ISSUED_AT.replace(second=3)).isoformat()
    snap = measure_definitions(src, scan_path="/sigs", created_at=other)
    with pytest.raises(ScannerControllerError) as exc:
        _attest(ctrl, grant, raw, lambda inv: _record_from_launch(
            launcher, raw, sha, inv, definitions_before=snap, definitions_after=snap))
    assert exc.value.code == "verdict_rejected"
    assert exc.value.scan_reasons == ("definitions_created_at_unbound",)


def test_hand_built_record_matching_binding_is_clean(env):
    """Control for the two tests above: the same hand path with launcher facts signs."""
    launcher, ctrl, grant, raw, sha = _setup(env, FakeDocker())
    result = _attest(ctrl, grant, raw, lambda inv: _record_from_launch(launcher, raw, sha, inv))
    assert type(result) is SignedScanResult


@pytest.mark.parametrize("binding", [
    {"expected_path": "/in/input.bin"},
    "not a mapping",
    {"expected_path": "/in/input.bin", "canary_path": "/in/canary.bin", "canary_signature": CANARY_SIG,
     "expected_known_signatures": True, "definitions_created_at": CREATED},
    {"expected_path": "/in/input.bin", "canary_path": "/in/canary.bin", "canary_signature": CANARY_SIG,
     "expected_known_signatures": 0, "definitions_created_at": CREATED},
    {"expected_path": "", "canary_path": "/in/canary.bin", "canary_signature": CANARY_SIG,
     "expected_known_signatures": 3, "definitions_created_at": CREATED},
    {"expected_path": "/in/input.bin", "canary_path": "/in/canary.bin", "canary_signature": CANARY_SIG,
     "expected_known_signatures": 3, "definitions_created_at": CREATED, "extra": 1},
])
def test_invalid_launch_binding_refused(binding):
    with pytest.raises(ScannerControllerError) as exc:
        ScannerController(supervisor_epoch=EPOCH_1, definitions_expected={"files": {"a": "a" * 64}},
                          launch_binding=binding)
    assert exc.value.code == "invalid_argument" and exc.value.code in REASON_CODES


def test_runner_factory_rejects_bad_inputs(env):
    launcher, *_ = _setup(env, FakeDocker(), prepare=False)
    for args in ((object(), lambda: b"", "a" * 64), (launcher, None, "a" * 64), (launcher, lambda: b"", "x")):
        with pytest.raises(TypeError):
            A3.make_scan_run_runner(args[0], source_reader=args[1], expected_sha256=args[2])


# ---------------------------------------------------------------- AUTH-042 P1 review corrections


def test_only_definitions_after_created_at_differs(env):
    tmp, src, pin = env
    launcher, ctrl, grant, raw, sha = _setup(env, FakeDocker())
    other = measure_definitions(src, scan_path="/sigs", created_at=ISSUED_AT.replace(second=3).isoformat())
    with pytest.raises(ScannerControllerError) as exc:
        _attest(ctrl, grant, raw, lambda inv: _record_from_launch(launcher, raw, sha, inv, definitions_after=other))
    assert exc.value.code == "verdict_rejected"
    assert exc.value.scan_reasons == ("definitions_created_at_unbound",)


IMAGE_MISMATCHES = {
    "other_image_id": {"image_id": OTHER_IMG},
    "tag_image": {"image_id": "sebaverse-scanner-a3:candidate"},
    "missing_image": {"image_id": None},
    "binary_changed": {"binary_sha256": {**BIN_HASHES, "usr/bin/clamscan": "0" * 64}},
    "binary_missing": {"binary_sha256": {k: v for k, v in BIN_HASHES.items() if k != "usr/bin/sigtool"}},
    "binary_extra": {"binary_sha256": {**BIN_HASHES, "usr/bin/extra": "0" * 64}},
    "binaries_none": {"binary_sha256": None},
    "binaries_digest_only": {"binary_sha256": binaries_digest(BIN_HASHES)},
}


@pytest.mark.parametrize("name", sorted(IMAGE_MISMATCHES))
def test_record_image_must_equal_controller_pin(env, name):
    launcher, ctrl, grant, raw, sha = _setup(env, FakeDocker())
    with pytest.raises(ScannerControllerError) as exc:
        _attest(ctrl, grant, raw, lambda inv: _record_from_launch(launcher, raw, sha, inv, **IMAGE_MISMATCHES[name]))
    assert exc.value.code == "verdict_rejected"
    assert exc.value.scan_reasons == ("image_binding_mismatch",)
    assert ctrl.is_dispatch_consumed(grant.dispatch_id)


def test_controller_pin_differs_from_launcher_verified_image(env):
    launcher, ctrl, grant, raw, sha = _setup(env, FakeDocker(), image_pin={"image_id": OTHER_IMG,
                                                                           "binary_sha256": dict(BIN_HASHES)})
    with pytest.raises(ScannerControllerError) as exc:
        _attest(ctrl, grant, raw, A3.make_scan_run_runner(launcher, source_reader=lambda: raw, expected_sha256=sha))
    assert exc.value.scan_reasons == ("image_binding_mismatch",)


def test_no_image_pin_means_nothing_is_signed(env):
    tmp, src, pin = env
    launcher, _, grant, raw, sha = _setup(env, FakeDocker())
    ctrl = ScannerController(supervisor_epoch=EPOCH_1, definitions_expected=launcher.definitions_expected(),
                             launch_binding=launcher.controller_binding())
    with pytest.raises(ScannerControllerError) as exc:
        _attest(ctrl, grant, raw, A3.make_scan_run_runner(launcher, source_reader=lambda: raw, expected_sha256=sha))
    assert exc.value.scan_reasons == ("image_binding_mismatch",)


@pytest.mark.parametrize("pin", [
    "x", {"image_id": IMG}, {"image_id": IMG, "binary_sha256": BIN_HASHES, "extra": 1},
    {"image_id": "sebaverse-scanner-a3:candidate", "binary_sha256": BIN_HASHES},
    {"image_id": IMG, "binary_sha256": {}}, {"image_id": IMG, "binary_sha256": {"a": "A" * 64}},
    {"image_id": IMG, "binary_sha256": binaries_digest(BIN_HASHES)},
])
def test_invalid_image_pin_refused(pin):
    with pytest.raises(ScannerControllerError) as exc:
        ScannerController(supervisor_epoch=EPOCH_1, definitions_expected={"files": {"a": "a" * 64}}, image_pin=pin)
    assert exc.value.code == "invalid_argument"


def test_positive_control_false_without_launch_binding(env):
    tmp, src, pin = env
    launcher, _, grant, raw, sha = _setup(env, FakeDocker())
    ctrl = ScannerController(supervisor_epoch=EPOCH_1, definitions_expected=launcher.definitions_expected(),
                             image_pin=launcher.controller_image_pin())
    # Without the canary config a two-target run is refused by the mapper (shape), so nothing is signed.
    with pytest.raises(ScannerControllerError) as exc:
        _attest(ctrl, grant, raw, A3.make_scan_run_runner(launcher, source_reader=lambda: raw, expected_sha256=sha))
    assert "invalid_command" in exc.value.scan_reasons
