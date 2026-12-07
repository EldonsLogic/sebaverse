"""Adversarial unit and composition tests for the trusted scanner controller seam (attest_scan_run only)."""

import atexit
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
import hashlib
import io
from pathlib import Path
import re
import secrets
import shutil
import tempfile
import threading
from types import MappingProxyType

import pytest

from infra.scanner.synthetic_fixtures import (
    CLEAN_CANDIDATE_FILENAME,
    build_synthetic_fixture_bundle,
)
from modules.ingestion.contracts import MAX_BYTES, sign_manifest, verify_manifest
from workers.parser.digital_pdf import PARSER_ID, _same_signing_key
from workers.parser.dispatch_deadline import DispatchDeadline
from workers.parser.dispatch_provisioner import (
    DispatchProvisioner,
    PeerIdentity,
    RegistryBinding,
)
from workers.parser.keyless_transport import read_request
from workers.parser.launcher_preflight import prepare_request
from workers.parser import scanner_controller as scanner_controller_module
from workers.parser.release_gate import ReleaseGate, ScanAttestation, SourceIdentity
from workers.parser.scan_result_envelope import binaries_digest
from workers.parser.scan_result_mapper import ScanRunResult, measure_definitions
from workers.parser.scan_verdict import ScanVerdict
from tests.ingestion.scan_result_fixture import keyring as _result_keyring, result_entry as _result_entry
from workers.parser.scanner_controller import (
    REASON_CODES,
    ScanGrant,
    ScannerController,
    ScannerControllerError,
    ScanRunRecord,
    SignedScanResult,
)


ISSUED_AT = datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc)
ISSUED_MONOTONIC_NS = 5_000_000_000
SECOND_NS = 1_000_000_000

EPOCH_1 = 1
EPOCH_2 = 2

OBJECT_ID_A = "11111111-1111-4111-8111-111111111111"
DISPATCH_ID_A = "22222222-2222-4222-8222-222222222222"
DISPATCH_ID_B = "33333333-3333-4333-8333-333333333333"
DISPATCH_ID_C = "44444444-4444-4444-8444-444444444444"

SCOPE_DIGEST_A = "a" * 64

# Synthetic signature directories measured with the real measure_definitions (no real scanner, no real definitions).
_TMP = Path(tempfile.mkdtemp(prefix="ctrl-defs-"))
atexit.register(shutil.rmtree, _TMP, ignore_errors=True)
SIGS_BYTES = {"a.hdb": b"hdb\n", "a.ndb": b"ndb\n"}


def _mk(name, files=SIGS_BYTES):
    d = _TMP / name
    d.mkdir()
    for n, b in files.items():
        (d / n).write_bytes(b)
    return d


SIGS = _mk("sigs")
OTHER_SIGS = _mk("other-sigs", {"a.hdb": b"drifted\n", "a.ndb": b"ndb\n"})
CREATED = (ISSUED_AT + timedelta(seconds=1)).isoformat()
PIN = {"files": {n: hashlib.sha256(b).hexdigest() for n, b in SIGS_BYTES.items()}}
ARGV = ["--database=/sigs", "--max-filesize=1M", "--max-scansize=1M", "--max-scantime=5000",
        "--alert-exceeds-max=yes", "--stdout", "/in/clean.pdf"]


def _snap(directory=SIGS):
    return measure_definitions(directory, scan_path="/sigs", created_at=CREATED)


def _ok(path="/in/clean.pdf"):
    return (f"{path}: OK\n\n----------- SCAN SUMMARY -----------\nKnown viruses: 3\nEngine version: 1.4.7\n"
            "Scanned directories: 0\nScanned files: 1\nInfected files: 0\nData scanned: 0.00 MB\n"
            "Time: 0.010 sec (0 m 0 s)\n")


def _record(raw, inv=None, **over):
    h = hashlib.sha256(raw).hexdigest()
    base = dict(invocation_id=inv, exit_code=0, stdout=_ok(), stderr="", timed_out=False, argv=list(ARGV),
                expected_path="/in/clean.pdf", input_size=len(raw), sha256_before=h, sha256_after=h,
                claimed_sha256=h, definitions_before=_snap(), definitions_after=_snap(), image_id=IMAGE_ID_A,
                binary_sha256=dict(BINARIES_A))
    base.update(over)
    return ScanRunRecord(**base)


def _hashes(data: bytes) -> dict[str, str]:
    h = hashlib.sha256(data).hexdigest()
    return {"sha256_before": h, "sha256_after": h, "claimed_sha256": h}


def _infected_stdout() -> str:
    return _ok().replace("clean.pdf: OK", "clean.pdf: Eicar.Test FOUND").replace(
        "Infected files: 0", "Infected files: 1"
    )


# The grant's rules digest is the measured digest of the pinned synthetic definitions directory.
RULES_DIGEST_A = _snap().files_sha256
RULES_DIGEST_DRIFTED = _snap(OTHER_SIGS).files_sha256

REGISTRY_ID_A = "registry-scanner-v1"
SCANNER_ID_A = "authored-test-scanner.v1"
SCANNER_ID_OTHER = "authored-other-scanner.v2"
POLICY_REV_A = "policy-2026-12-01-r1"

OWNER_ID_A = "owner-student-001"
BROKER_ENDPOINT = "uds://sebaverse/broker-primary-01"
LAUNCHER_ENDPOINT = "uds://sebaverse/launcher-primary-01"
SCANNER_ENDPOINT = "uds://sebaverse/scanner-controller-01"
BROKER_CRED = "1" * 64
LAUNCHER_CRED = "2" * 64
SCANNER_CRED = "3" * 64

SCAN_KEY_A = b"S" * 32
# AUTH-048 S1: the result key is a keyring entry with in-process random material (no literal key committed).
RESULT_KEY_A_MATERIAL = secrets.token_bytes(32)
RESULT_KEY_A = _result_entry(SCANNER_ID_A, material=RESULT_KEY_A_MATERIAL)
JOB_KEY_A = b"J" * 32

# AUTH-042 P1: synthetic pinned scanner image; every signed run must report exactly this image and binary set.
IMAGE_ID_A = "sha256:" + "7" * 64
BINARIES_A = {"usr/bin/clamscan": "8" * 64, "usr/lib/libclamav.so.12.0.3": "9" * 64}
IMAGE_PIN = {"image_id": IMAGE_ID_A, "binary_sha256": dict(BINARIES_A)}
IMAGE_ROW_FIELDS = {"image_id": IMAGE_ID_A, "binaries_sha256": binaries_digest(BINARIES_A), "positive_control": False}

EXPECTED_REASON_CODES = frozenset(
    {
        "invalid_argument",
        "epoch_mismatch",
        "duplicate_dispatch",
        "source_measurement_mismatch",
        "deadline_denied",
        "runner_failed",
        "verdict_rejected",
    }
)


class _StrSub(str):
    pass


class _BytesSub(bytes):
    pass


class _IntSub(int):
    pass


class _DatetimeSub(datetime):
    pass


class _DeadlineSub(DispatchDeadline):
    pass


class _SourceIdentitySub(SourceIdentity):
    pass


class _RegistryBindingSub(RegistryBinding):
    pass


class _ScanGrantSub(ScanGrant):
    pass


class _ScanRunRecordSub(ScanRunRecord):
    pass


def _clean_pdf_bytes() -> bytes:
    bundle = build_synthetic_fixture_bundle()
    for artifact in bundle.artifacts:
        if artifact.filename == CLEAN_CANDIDATE_FILENAME:
            return artifact.content
    raise AssertionError("Clean candidate PDF missing from synthetic fixture bundle")


def _make_deadline(
    *,
    issued_at: datetime = ISSUED_AT,
    issued_monotonic_ns: int = ISSUED_MONOTONIC_NS,
    lifetime_seconds: int = 60,
) -> DispatchDeadline:
    return DispatchDeadline.issue(
        issued_at=issued_at,
        issued_monotonic_ns=issued_monotonic_ns,
        authority_cutoff=issued_at + timedelta(seconds=lifetime_seconds),
    )


def _make_registry(
    *,
    registry_id: str = REGISTRY_ID_A,
    scanner_id: str = SCANNER_ID_A,
    parser_id: str = PARSER_ID,
    policy_revision: str = POLICY_REV_A,
) -> RegistryBinding:
    return RegistryBinding(
        registry_id=registry_id,
        scanner_id=scanner_id,
        parser_id=parser_id,
        policy_revision=policy_revision,
    )


def _make_expected(
    raw: bytes,
    *,
    dispatch_id: str = DISPATCH_ID_A,
    object_id: str = OBJECT_ID_A,
    generation: int = 1,
    scope_digest: str = SCOPE_DIGEST_A,
    parser_id: str = PARSER_ID,
) -> dict[str, object]:
    return {
        "object_id": object_id,
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "generation": generation,
        "dispatch_id": dispatch_id,
        "parser_id": parser_id,
        "media_type": "application/pdf",
        "byte_count": len(raw),
        "scope_digest": scope_digest,
    }


def _make_source_identity(raw: bytes, *, device: int = 7, inode: int = 1001) -> SourceIdentity:
    return SourceIdentity(
        device=device,
        inode=inode,
        byte_count=len(raw),
        sha256=hashlib.sha256(raw).hexdigest(),
    )


def _make_grant(
    raw: bytes,
    *,
    supervisor_epoch: int = EPOCH_1,
    dispatch_id: str = DISPATCH_ID_A,
    expected: dict[str, object] | None = None,
    source_identity: SourceIdentity | None = None,
    registry: RegistryBinding | None = None,
    expected_rules_digest: str = RULES_DIGEST_A,
    deadline: DispatchDeadline | None = None,
    job_expires_at: datetime | None = None,
    scan_expires_at: datetime | None = None,
) -> ScanGrant:
    resolved_deadline = _make_deadline() if deadline is None else deadline
    return ScanGrant(
        supervisor_epoch=supervisor_epoch,
        expected=_make_expected(raw, dispatch_id=dispatch_id) if expected is None else expected,
        source_identity=_make_source_identity(raw) if source_identity is None else source_identity,
        registry=_make_registry() if registry is None else registry,
        expected_rules_digest=expected_rules_digest,
        deadline=resolved_deadline,
        job_expires_at=(
            ISSUED_AT + timedelta(seconds=50) if job_expires_at is None else job_expires_at
        ),
        scan_expires_at=(
            ISSUED_AT + timedelta(seconds=45) if scan_expires_at is None else scan_expires_at
        ),
    )


def _controller(supervisor_epoch: int = EPOCH_1) -> ScannerController:
    return ScannerController(supervisor_epoch=supervisor_epoch, definitions_expected=PIN, image_pin=IMAGE_PIN)


def _clean_runner(raw: bytes):
    return lambda inv_id: _record(raw, inv_id)


def _attest(
    controller: ScannerController,
    grant: object,
    raw: bytes,
    *,
    before_s: int,
    after_s: int,
    before_ns_s: int | None = None,
    after_ns_s: int | None = None,
    supervisor_epoch: int = EPOCH_1,
    scan_key: object = SCAN_KEY_A,
    result_key: object = RESULT_KEY_A,
    reader: object = None,
    runner: object = None,
) -> SignedScanResult:
    """Call attest_scan_run with wall/monotonic samples expressed as whole seconds after issue."""
    return controller.attest_scan_run(
        supervisor_epoch=supervisor_epoch,
        grant=grant,  # type: ignore[arg-type]
        scan_key=scan_key,  # type: ignore[arg-type]
        result_key=result_key,  # type: ignore[arg-type]
        source_reader=(lambda: raw) if reader is None else reader,  # type: ignore[arg-type]
        scan_run_runner=_clean_runner(raw) if runner is None else runner,  # type: ignore[arg-type]
        now_before=ISSUED_AT + timedelta(seconds=before_s),
        now_before_monotonic_ns=ISSUED_MONOTONIC_NS
        + (before_s if before_ns_s is None else before_ns_s) * SECOND_NS,
        now_after=ISSUED_AT + timedelta(seconds=after_s),
        now_after_monotonic_ns=ISSUED_MONOTONIC_NS
        + (after_s if after_ns_s is None else after_ns_s) * SECOND_NS,
    )


def _assert_private_error(
    exc: ScannerControllerError,
    expected_code: str,
    *,
    forbidden_substrings: tuple[str, ...] = (),
) -> None:
    assert type(exc) is ScannerControllerError
    assert isinstance(exc, ValueError)
    assert exc.code == expected_code
    assert exc.code in REASON_CODES
    assert str(exc) == expected_code
    assert exc.__cause__ is None
    assert exc.__context__ is None
    rendered = f"{exc} {exc!r}"
    for secret in forbidden_substrings:
        assert secret not in rendered


# ---------------------------------------------------------------------------
# 1. Contract reason codes, error type, and frozen/slotted value types
# ---------------------------------------------------------------------------


def test_reason_codes_exact_set_and_error_validation() -> None:
    assert REASON_CODES == EXPECTED_REASON_CODES
    assert isinstance(REASON_CODES, frozenset)

    err = ScannerControllerError("verdict_rejected")
    _assert_private_error(err, "verdict_rejected")

    for bad_code in ("unknown_code", "", _StrSub("verdict_rejected"), 123, None):
        with pytest.raises(ValueError):
            ScannerControllerError(bad_code)  # type: ignore[arg-type]


def test_value_types_are_frozen_slotted_and_snapshot_immutable() -> None:
    raw = _clean_pdf_bytes()
    original_expected = _make_expected(raw)
    grant = _make_grant(raw, expected=original_expected)

    # Mutating caller dict must not affect snapshotted grant.expected
    original_expected["generation"] = 999
    assert grant.expected["generation"] == 1
    assert isinstance(grant.expected, MappingProxyType)
    assert grant.dispatch_id == DISPATCH_ID_A
    assert not hasattr(grant, "__dict__")

    with pytest.raises(TypeError):
        grant.expected["generation"] = 2  # type: ignore[index]
    with pytest.raises(FrozenInstanceError):
        grant.supervisor_epoch = 2  # type: ignore[misc]

    record = _record(raw, "inv-001")
    assert not hasattr(record, "__dict__")
    with pytest.raises(FrozenInstanceError):
        record.exit_code = 1  # type: ignore[misc]

    controller = _controller()
    result = _attest(controller, grant, raw, before_s=1, after_s=2)

    assert type(result) is SignedScanResult
    assert not hasattr(result, "__dict__")
    with pytest.raises(FrozenInstanceError):
        result.scanner_id = SCANNER_ID_OTHER  # type: ignore[misc]

    # Envelope on SignedScanResult must be immutable (top-level and payload)
    with pytest.raises(TypeError):
        result.envelope["signature"] = "0" * 64  # type: ignore[index]
    with pytest.raises(TypeError):
        result.envelope["payload"]["status"] = "dirty"  # type: ignore[index]

    # as_envelope_dict() returns a fresh deep copy each call
    copy1 = result.as_envelope_dict()
    copy2 = result.as_envelope_dict()
    assert type(copy1) is dict
    assert type(copy1["payload"]) is dict
    assert copy1 == copy2
    assert copy1 is not copy2
    assert copy1["payload"] is not copy2["payload"]

    copy1["signature"] = "0" * 64
    copy1["payload"]["status"] = "dirty"
    assert result.envelope["signature"] != "0" * 64
    assert result.envelope["payload"]["status"] == "clean"
    assert result.as_envelope_dict() == copy2


def test_scan_grant_validation_rejects_mismatches_and_bad_types() -> None:
    raw = _clean_pdf_bytes()
    other_raw = raw + b"\n"
    deadline = _make_deadline()

    # Source identity byte_count / sha256 mismatch against expected
    with pytest.raises(ScannerControllerError) as exc_info:
        _make_grant(raw, source_identity=_make_source_identity(other_raw))
    _assert_private_error(exc_info.value, "invalid_argument")

    # Registry parser_id mismatch against expected["parser_id"]
    with pytest.raises(ScannerControllerError) as exc_info:
        _make_grant(raw, registry=_make_registry(parser_id="different-parser-v1"))
    _assert_private_error(exc_info.value, "invalid_argument")

    # Invalid expected_rules_digest
    for bad_digest in ("", "A" * 64, "g" * 64, "a" * 63, _StrSub(RULES_DIGEST_A)):
        with pytest.raises(ScannerControllerError) as exc_info:
            _make_grant(raw, expected_rules_digest=bad_digest)  # type: ignore[arg-type]
        _assert_private_error(exc_info.value, "invalid_argument")

    # Non-exact DispatchDeadline subclass
    sub_deadline = _DeadlineSub(
        issued_at=ISSUED_AT,
        issued_monotonic_ns=ISSUED_MONOTONIC_NS,
        authority_cutoff=ISSUED_AT + timedelta(seconds=60),
    )
    with pytest.raises(ScannerControllerError) as exc_info:
        _make_grant(raw, deadline=sub_deadline)
    _assert_private_error(exc_info.value, "invalid_argument")

    # Non-exact SourceIdentity / RegistryBinding subclasses
    sub_src = _SourceIdentitySub(
        device=1,
        inode=2,
        byte_count=len(raw),
        sha256=hashlib.sha256(raw).hexdigest(),
    )
    with pytest.raises(ScannerControllerError) as exc_info:
        _make_grant(raw, source_identity=sub_src)
    _assert_private_error(exc_info.value, "invalid_argument")

    sub_reg = _RegistryBindingSub(
        registry_id=REGISTRY_ID_A,
        scanner_id=SCANNER_ID_A,
        parser_id=PARSER_ID,
        policy_revision=POLICY_REV_A,
    )
    with pytest.raises(ScannerControllerError) as exc_info:
        _make_grant(raw, registry=sub_reg)
    _assert_private_error(exc_info.value, "invalid_argument")

    # Non-UTC, folded, subclass, or non-zero-microsecond scan_expires_at
    bad_scan_expiries = (
        datetime(2026, 12, 1, 10, 0, 45),  # naive
        datetime(2026, 12, 1, 10, 0, 45, tzinfo=timezone(timedelta(hours=2))),  # non-UTC
        datetime(2026, 12, 1, 10, 0, 45, tzinfo=timezone.utc, fold=1),  # folded
        datetime(2026, 12, 1, 10, 0, 45, microsecond=1, tzinfo=timezone.utc),  # sub-second
        _DatetimeSub(2026, 12, 1, 10, 0, 45, tzinfo=timezone.utc),  # subclass
    )
    for bad_expiry in bad_scan_expiries:
        with pytest.raises(ScannerControllerError) as exc_info:
            _make_grant(raw, deadline=deadline, scan_expires_at=bad_expiry)
        _assert_private_error(exc_info.value, "invalid_argument")

    # Non-UTC / folded / subclass job_expires_at
    for bad_job_expiry in (
        datetime(2026, 12, 1, 10, 0, 50),
        datetime(2026, 12, 1, 10, 0, 50, tzinfo=timezone.utc, fold=1),
        _DatetimeSub(2026, 12, 1, 10, 0, 50, tzinfo=timezone.utc),
    ):
        with pytest.raises(ScannerControllerError) as exc_info:
            _make_grant(raw, deadline=deadline, job_expires_at=bad_job_expiry)
        _assert_private_error(exc_info.value, "invalid_argument")


_MALFORMED_RECORD_FIELDS: dict[str, tuple[dict[str, object], str]] = {
    "exit_code_bool": ({"exit_code": True}, "malformed_input"),
    "exit_code_str": ({"exit_code": "0"}, "malformed_input"),
    "exit_code_int_subclass": ({"exit_code": _IntSub(0)}, "malformed_input"),
    "stdout_bytes": ({"stdout": b"x"}, "malformed_input"),
    "stdout_str_subclass": ({"stdout": _StrSub(_ok())}, "malformed_input"),
    "stderr_none": ({"stderr": None}, "malformed_input"),
    "timed_out_int": ({"timed_out": 0}, "malformed_input"),
    "expected_path_empty": ({"expected_path": ""}, "malformed_input"),
    "expected_path_other": ({"expected_path": "/in/other.pdf"}, "argv_target_mismatch"),
    "argv_none": ({"argv": None}, "invalid_command"),
    "argv_extra_flag": ({"argv": ARGV + ["--no-summary"]}, "invalid_command"),
    "sha256_uppercase": ({"claimed_sha256": "A" * 64}, "input_hash_missing_or_malformed"),
    "sha256_none": ({"sha256_after": None}, "input_hash_missing_or_malformed"),
    "definitions_none": ({"definitions_before": None}, "definitions_not_measured"),
}


@pytest.mark.parametrize("case_name", sorted(_MALFORMED_RECORD_FIELDS))
def test_malformed_scan_run_record_fields_fail_closed(case_name: str) -> None:
    """Runner-reported run facts are never type-trusted: malformed fields reject without signing."""
    raw = _clean_pdf_bytes()
    overrides, reason = _MALFORMED_RECORD_FIELDS[case_name]
    controller = _controller()
    grant = _make_grant(raw)
    with pytest.raises(ScannerControllerError) as exc_info:
        _attest(controller, grant, raw, before_s=1, after_s=2,
                runner=lambda inv_id: _record(raw, inv_id, **overrides))
    _assert_private_error(exc_info.value, "verdict_rejected")
    assert reason in exc_info.value.scan_reasons
    assert controller.is_dispatch_consumed(grant.dispatch_id) is True


# ---------------------------------------------------------------------------
# 2. Happy path attest_scan_run
# ---------------------------------------------------------------------------


def test_happy_path_attest_scan_run_emits_verified_envelope_and_attestation() -> None:
    raw = _clean_pdf_bytes()
    grant = _make_grant(raw)
    controller = _controller()
    assert controller.is_dispatch_consumed(grant.dispatch_id) is False

    seen_invocations: list[str] = []

    def runner(invocation_id: str) -> ScanRunRecord:
        seen_invocations.append(invocation_id)
        # input_size is runner-reported but controller-owned: the measured size is used instead.
        return _record(raw, invocation_id, input_size=0)

    now_after = ISSUED_AT + timedelta(seconds=5)
    result = _attest(controller, grant, raw, before_s=2, after_s=5, runner=runner)

    assert len(seen_invocations) == 1
    assert re.fullmatch(r"[0-9a-f]{32}", seen_invocations[0]) is not None
    assert controller.is_dispatch_consumed(grant.dispatch_id) is True

    assert result.dispatch_id == grant.dispatch_id
    assert result.invocation_id == seen_invocations[0]
    assert result.scanner_id == SCANNER_ID_A
    assert result.rules_digest == RULES_DIGEST_A == _snap().files_sha256
    assert result.measured_bytes == len(raw)
    assert result.measured_sha256 == hashlib.sha256(raw).hexdigest()

    # Exact ScanAttestation matching grant
    assert type(result.attestation) is ScanAttestation
    assert result.attestation.dispatch_id == grant.dispatch_id
    assert result.attestation.scanner_id == SCANNER_ID_A
    assert dict(result.attestation.expected) == dict(grant.expected)
    assert result.attestation.source_identity == grant.source_identity
    assert result.attestation.scan_expires_at == grant.scan_expires_at
    assert result.attestation.status == "clean"

    # Envelope verifies cleanly under modules.ingestion.contracts.verify_manifest
    expected_scan_binding = {
        **dict(grant.expected),
        "scanner_id": SCANNER_ID_A,
        "status": "clean",
    }
    verified_payload = verify_manifest(
        result.as_envelope_dict(),
        SCAN_KEY_A,
        expected_scan_binding,
        now=int(now_after.timestamp()),
    )
    assert verified_payload["expires_at"] == int(grant.scan_expires_at.timestamp())


# ---------------------------------------------------------------------------
# 3. End-to-end pure-stdlib composition test
# ---------------------------------------------------------------------------


def test_end_to_end_pure_stdlib_composition_provisioner_gate_controller_preflight() -> None:
    raw = _clean_pdf_bytes()
    expected = _make_expected(raw, dispatch_id=DISPATCH_ID_A)
    source_identity = _make_source_identity(raw)
    registry = _make_registry()
    deadline = _make_deadline(lifetime_seconds=60)
    job_expires_at = ISSUED_AT + timedelta(seconds=55)
    scan_expires_at = ISSUED_AT + timedelta(seconds=45)

    broker_peer = PeerIdentity(
        role="broker", endpoint_id=BROKER_ENDPOINT, credential_digest=BROKER_CRED
    )
    launcher_peer = PeerIdentity(
        role="launcher", endpoint_id=LAUNCHER_ENDPOINT, credential_digest=LAUNCHER_CRED
    )
    scanner_peer = PeerIdentity(
        role="scanner_controller",
        endpoint_id=SCANNER_ENDPOINT,
        credential_digest=SCANNER_CRED,
    )

    # 1. Provision job_key and scan_key via DispatchProvisioner
    provisioner = DispatchProvisioner(
        supervisor_epoch=EPOCH_1,
        peers=(broker_peer, launcher_peer, scanner_peer),
        registries=(registry,),
    )
    provisioner.provision_dispatch(
        supervisor_epoch=EPOCH_1,
        dispatch_id=DISPATCH_ID_A,
        scope_digest=SCOPE_DIGEST_A,
        registry_id=registry.registry_id,
        deadline=deadline,
        job_expires_at=job_expires_at,
        scan_expires_at=scan_expires_at,
        now=ISSUED_AT + timedelta(seconds=1),
        now_monotonic_ns=ISSUED_MONOTONIC_NS + 1 * SECOND_NS,
    )

    broker_job_delivery = provisioner.fetch_key(
        supervisor_epoch=EPOCH_1,
        dispatch_id=DISPATCH_ID_A,
        scope_digest=SCOPE_DIGEST_A,
        registry_id=registry.registry_id,
        key_role="job",
        peer=broker_peer,
        now=ISSUED_AT + timedelta(seconds=2),
        now_monotonic_ns=ISSUED_MONOTONIC_NS + 2 * SECOND_NS,
    )
    launcher_job_delivery = provisioner.fetch_key(
        supervisor_epoch=EPOCH_1,
        dispatch_id=DISPATCH_ID_A,
        scope_digest=SCOPE_DIGEST_A,
        registry_id=registry.registry_id,
        key_role="job",
        peer=launcher_peer,
        now=ISSUED_AT + timedelta(seconds=3),
        now_monotonic_ns=ISSUED_MONOTONIC_NS + 3 * SECOND_NS,
    )
    scanner_scan_delivery = provisioner.fetch_key(
        supervisor_epoch=EPOCH_1,
        dispatch_id=DISPATCH_ID_A,
        scope_digest=SCOPE_DIGEST_A,
        registry_id=registry.registry_id,
        key_role="scan",
        peer=scanner_peer,
        now=ISSUED_AT + timedelta(seconds=4),
        now_monotonic_ns=ISSUED_MONOTONIC_NS + 4 * SECOND_NS,
    )
    broker_scan_delivery = provisioner.fetch_key(
        supervisor_epoch=EPOCH_1,
        dispatch_id=DISPATCH_ID_A,
        scope_digest=SCOPE_DIGEST_A,
        registry_id=registry.registry_id,
        key_role="scan",
        peer=broker_peer,
        now=ISSUED_AT + timedelta(seconds=5),
        now_monotonic_ns=ISSUED_MONOTONIC_NS + 5 * SECOND_NS,
    )

    assert broker_job_delivery.key_bytes == launcher_job_delivery.key_bytes
    assert scanner_scan_delivery.key_bytes == broker_scan_delivery.key_bytes
    assert not _same_signing_key(broker_job_delivery.key_bytes, scanner_scan_delivery.key_bytes)

    # 2. Register dispatch and release "scanner" stage via ReleaseGate
    gate = ReleaseGate(supervisor_epoch=EPOCH_1)
    gate.register_dispatch(
        supervisor_epoch=EPOCH_1,
        owner_id=OWNER_ID_A,
        expected=expected,
        source_identity=source_identity,
        deadline=deadline,
        job_expires_at=job_expires_at,
        now=ISSUED_AT + timedelta(seconds=6),
        now_monotonic_ns=ISSUED_MONOTONIC_NS + 6 * SECOND_NS,
    )
    scanner_receipt = gate.release_stage(
        supervisor_epoch=EPOCH_1,
        owner_id=OWNER_ID_A,
        dispatch_id=DISPATCH_ID_A,
        stage="scanner",
        source_identity=source_identity,
        now=ISSUED_AT + timedelta(seconds=7),
        now_monotonic_ns=ISSUED_MONOTONIC_NS + 7 * SECOND_NS,
        authority_check=lambda: True,
        transfer=lambda: True,
    )
    assert scanner_receipt.stage == "scanner"

    # 3. Sign job envelope with job_key (broker) and attest a mapped clean run with scan_key
    job_envelope = sign_manifest(
        {**expected, "expires_at": int(job_expires_at.timestamp())},
        broker_job_delivery.key_bytes,
    )
    grant = ScanGrant(
        supervisor_epoch=EPOCH_1,
        expected=expected,
        source_identity=source_identity,
        registry=registry,
        expected_rules_digest=RULES_DIGEST_A,
        deadline=deadline,
        job_expires_at=job_expires_at,
        scan_expires_at=scan_expires_at,
    )
    controller = _controller()
    scan_result = _attest(
        controller, grant, raw, before_s=8, after_s=10, scan_key=scanner_scan_delivery.key_bytes
    )

    # 4. Record clean scan attestation and release "parser" stage via ReleaseGate
    gate.record_clean_scan(
        supervisor_epoch=EPOCH_1,
        attestation=scan_result.attestation,
        now=ISSUED_AT + timedelta(seconds=11),
        now_monotonic_ns=ISSUED_MONOTONIC_NS + 11 * SECOND_NS,
    )
    parser_receipt = gate.release_stage(
        supervisor_epoch=EPOCH_1,
        owner_id=OWNER_ID_A,
        dispatch_id=DISPATCH_ID_A,
        stage="parser",
        source_identity=source_identity,
        now=ISSUED_AT + timedelta(seconds=12),
        now_monotonic_ns=ISSUED_MONOTONIC_NS + 12 * SECOND_NS,
        authority_check=lambda: True,
        transfer=lambda: True,
    )
    assert parser_receipt.stage == "parser"

    # 5. Prepare SKP1 keyless frame via launcher_preflight.prepare_request
    frame = prepare_request(
        raw,
        expected,
        job_envelope,
        launcher_job_delivery.key_bytes,
        scan_result.as_envelope_dict(),
        broker_scan_delivery.key_bytes,
        registry.scanner_id,
        deadline=deadline,
        now=ISSUED_AT + timedelta(seconds=13),
        now_monotonic_ns=ISSUED_MONOTONIC_NS + 13 * SECOND_NS,
    )
    assert frame.startswith(b"SKP1")
    decoded_raw, decoded_expected = read_request(io.BytesIO(frame))
    assert decoded_raw == raw
    assert decoded_expected == expected

    # 6. Teardown dispatch in both ReleaseGate and DispatchProvisioner
    gate.confirm_teardown(supervisor_epoch=EPOCH_1, dispatch_id=DISPATCH_ID_A)
    provisioner.teardown_dispatch(supervisor_epoch=EPOCH_1, dispatch_id=DISPATCH_ID_A)

    assert gate.has_pending_teardown(DISPATCH_ID_A) is False
    assert provisioner.are_keys_erased(DISPATCH_ID_A) is True
    assert provisioner.is_dispatch_fenced(DISPATCH_ID_A) is True
    assert controller.is_dispatch_consumed(DISPATCH_ID_A) is True


# ---------------------------------------------------------------------------
# 4. One-time per dispatch (duplicate_dispatch) across all outcomes
# ---------------------------------------------------------------------------


def _raising_runner(_inv_id: str) -> ScanRunRecord:
    raise RuntimeError("boom")


@pytest.mark.parametrize(
    "first_outcome",
    [
        "success",
        "source_measurement_mismatch",
        "runner_failed",
        "verdict_rejected",
        "post_scan_expired",
    ],
)
def test_duplicate_dispatch_denied_after_every_consumed_outcome(first_outcome: str) -> None:
    raw = _clean_pdf_bytes()
    grant = _make_grant(raw)
    controller = _controller()

    if first_outcome == "success":
        _attest(controller, grant, raw, before_s=1, after_s=2)
    elif first_outcome == "source_measurement_mismatch":
        with pytest.raises(ScannerControllerError) as exc_info:
            _attest(controller, grant, raw, before_s=1, after_s=2, reader=lambda: raw[:-1])
        _assert_private_error(exc_info.value, "source_measurement_mismatch")
    elif first_outcome == "runner_failed":
        with pytest.raises(ScannerControllerError) as exc_info:
            _attest(controller, grant, raw, before_s=1, after_s=2, runner=_raising_runner)
        _assert_private_error(exc_info.value, "runner_failed")
    elif first_outcome == "verdict_rejected":
        with pytest.raises(ScannerControllerError) as exc_info:
            _attest(
                controller, grant, raw, before_s=1, after_s=2,
                runner=lambda inv_id: _record(raw, inv_id, exit_code=1, stdout=_infected_stdout()),
            )
        _assert_private_error(exc_info.value, "verdict_rejected")
        assert exc_info.value.scan_status == "infected"
        assert "signature_found" in exc_info.value.scan_reasons
    elif first_outcome == "post_scan_expired":
        with pytest.raises(ScannerControllerError) as exc_info:
            _attest(controller, grant, raw, before_s=1, after_s=46)
        _assert_private_error(exc_info.value, "deadline_denied")

    assert controller.is_dispatch_consumed(grant.dispatch_id) is True

    # Retry with the same dispatch_id MUST be denied without calling reader or runner
    reader_called = False
    runner_called = False

    def retry_reader() -> bytes:
        nonlocal reader_called
        reader_called = True
        return raw

    def retry_runner(inv_id: str) -> ScanRunRecord:
        nonlocal runner_called
        runner_called = True
        return _record(raw, inv_id)

    with pytest.raises(ScannerControllerError) as retry_exc:
        _attest(controller, grant, raw, before_s=3, after_s=4, reader=retry_reader, runner=retry_runner)
    _assert_private_error(retry_exc.value, "duplicate_dispatch")
    assert reader_called is False
    assert runner_called is False


# ---------------------------------------------------------------------------
# 5. Independent source measurement failures (runner NEVER called)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad_source_kind",
    [
        "shorter_bytes",
        "longer_bytes",
        "flipped_byte_same_length",
        "empty_bytes",
        "oversized_bytes",
        "bytearray_return",
        "memoryview_return",
        "bytes_subclass_return",
        "none_return",
        "str_return",
        "reader_raises",
    ],
)
def test_source_measurement_mismatch_never_calls_runner(bad_source_kind: str) -> None:
    raw = _clean_pdf_bytes()
    grant = _make_grant(raw)
    controller = _controller()

    flipped = bytearray(raw)
    flipped[-1] ^= 0x01
    secret_reader_error = "secret-fd-path-/var/private/student-upload.pdf"

    def bad_reader() -> object:
        if bad_source_kind == "shorter_bytes":
            return raw[:-1]
        if bad_source_kind == "longer_bytes":
            return raw + b"X"
        if bad_source_kind == "flipped_byte_same_length":
            return bytes(flipped)
        if bad_source_kind == "empty_bytes":
            return b""
        if bad_source_kind == "oversized_bytes":
            return b"A" * (MAX_BYTES + 1)
        if bad_source_kind == "bytearray_return":
            return bytearray(raw)
        if bad_source_kind == "memoryview_return":
            return memoryview(raw)
        if bad_source_kind == "bytes_subclass_return":
            return _BytesSub(raw)
        if bad_source_kind == "none_return":
            return None
        if bad_source_kind == "str_return":
            return raw.decode("latin-1")
        if bad_source_kind == "reader_raises":
            raise OSError(secret_reader_error)
        raise AssertionError(bad_source_kind)

    runner_called = False

    def runner(inv_id: str) -> ScanRunRecord:
        nonlocal runner_called
        runner_called = True
        return _record(raw, inv_id)

    with pytest.raises(ScannerControllerError) as exc_info:
        _attest(controller, grant, raw, before_s=1, after_s=2, reader=bad_reader, runner=runner)

    assert runner_called is False
    _assert_private_error(
        exc_info.value,
        "source_measurement_mismatch",
        forbidden_substrings=(
            secret_reader_error,
            RULES_DIGEST_A,
            SCOPE_DIGEST_A,
            "Sebaverse original clean candidate",
            "SSSSSSSS",
        ),
    )


# ---------------------------------------------------------------------------
# 6. Every non-clean or mismatched run is rejected (verdict_rejected, parametrized)
# ---------------------------------------------------------------------------

# Each case is a raw run record the controller's own mapping classifies as non-clean, with the
# fixed-vocabulary reason that must appear in scan_reasons. Old runner-asserted verdict fields map as:
# status/complete/timed_out/skipped/unsupported/native_error -> run facts the mapper classifies;
# scanner_id -> argv drift (scanner identity is grant-owned); rules_digest -> drifted definitions;
# bytes_scanned -> runner hashes of different bytes (size is controller-measured).
_REJECTED_RUNS: dict[str, tuple[object, str]] = {
    "status_dirty": (
        lambda raw, inv: _record(raw, inv, exit_code=1, stdout=_infected_stdout()), "signature_found"),
    "status_infected_nonzero_summary": (
        lambda raw, inv: _record(raw, inv, exit_code=1, stdout=_infected_stdout()), "infected_files_nonzero"),
    "status_indeterminate": (
        lambda raw, inv: _record(raw, inv, stderr="LibClamAV Error: cannot parse\n"), "stderr_not_empty"),
    "status_error": (lambda raw, inv: _record(raw, inv, exit_code=2), "exit_code_2"),
    "status_uppercase_CLEAN": (
        lambda raw, inv: _record(raw, inv, stdout=_ok().replace("clean.pdf: OK", "clean.pdf: CLEAN")),
        "file_line_count_or_shape"),
    "incomplete": (lambda raw, inv: _record(raw, inv, stdout="/in/clean.pdf: OK\n"), "summary_missing"),
    "timed_out": (lambda raw, inv: _record(raw, inv, timed_out=True, exit_code=None), "timeout"),
    "skipped": (
        lambda raw, inv: _record(raw, inv, stdout=_ok().replace("Scanned files: 1", "Scanned files: 0")),
        "scanned_files_not_one"),
    "unsupported": (
        lambda raw, inv: _record(raw, inv, argv=[
            "--max-filesize=1" if a.startswith("--max-filesize") else a for a in ARGV]),
        "input_over_max_filesize"),
    "native_error": (
        lambda raw, inv: _record(raw, inv, exit_code=2, stderr="LibClamAV Error: x\n"), "exit_code_2"),
    "wrong_invocation_id": (lambda raw, inv: _record(raw, "forged-invocation-id-0001"), "invocation_mismatch"),
    "wrong_target_path": (
        lambda raw, inv: _record(raw, inv, argv=ARGV[:-1] + ["/in/other.pdf"]), "argv_target_mismatch"),
    "str_subclass_invocation_id": (lambda raw, inv: _record(raw, _StrSub(inv)), "invocation_mismatch"),
    "drifted_rules_digest": (
        lambda raw, inv: _record(raw, inv, definitions_before=_snap(OTHER_SIGS),
                                 definitions_after=_snap(OTHER_SIGS)),
        "definitions_hash_mismatch"),
    "zero_bytes_scanned": (lambda raw, inv: _record(raw, inv, **_hashes(b"")), "verdict_binding_mismatch"),
    "partial_bytes_scanned": (
        lambda raw, inv: _record(raw, inv, **_hashes(raw[:-1])), "verdict_binding_mismatch"),
    "overcounted_bytes_scanned": (
        lambda raw, inv: _record(raw, inv, **_hashes(raw + b"X")), "verdict_binding_mismatch"),
}


@pytest.mark.parametrize("case_name", sorted(_REJECTED_RUNS))
def test_verdict_rejected_for_every_non_clean_or_mismatched_condition(case_name: str) -> None:
    raw = _clean_pdf_bytes()
    grant = _make_grant(raw)
    controller = _controller()
    make_record, reason = _REJECTED_RUNS[case_name]

    with pytest.raises(ScannerControllerError) as exc_info:
        _attest(controller, grant, raw, before_s=1, after_s=2,
                runner=lambda inv_id: make_record(raw, inv_id))  # type: ignore[operator]
    _assert_private_error(
        exc_info.value,
        "verdict_rejected",
        forbidden_substrings=(RULES_DIGEST_A, RULES_DIGEST_DRIFTED, SCANNER_ID_OTHER, "LibClamAV", "Eicar"),
    )
    assert reason in exc_info.value.scan_reasons
    assert exc_info.value.scan_status in ("infected", "error", "stale", "incomplete")
    assert controller.is_dispatch_consumed(grant.dispatch_id) is True


def test_stale_invocation_id_replay_across_dispatches_is_rejected() -> None:
    raw = _clean_pdf_bytes()
    controller = _controller()

    grant_a = _make_grant(raw, dispatch_id=DISPATCH_ID_A)
    grant_b = _make_grant(raw, dispatch_id=DISPATCH_ID_B)

    result_a = _attest(controller, grant_a, raw, before_s=1, after_s=2)

    seen_second: list[str] = []

    def replay_runner(inv_id: str) -> ScanRunRecord:
        seen_second.append(inv_id)
        return _record(raw, result_a.invocation_id)

    with pytest.raises(ScannerControllerError) as exc_info:
        _attest(controller, grant_b, raw, before_s=3, after_s=4, runner=replay_runner)
    assert len(seen_second) == 1
    assert seen_second[0] != result_a.invocation_id
    _assert_private_error(exc_info.value, "verdict_rejected")
    assert exc_info.value.scan_reasons == ("invocation_mismatch",)


# ---------------------------------------------------------------------------
# 7. Runner failures (runner_failed)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "runner_kind",
    ["raises", "returns_none", "returns_dict", "returns_record_subclass", "returns_plain_object"],
)
def test_runner_failures_raise_runner_failed_without_leaking_details(runner_kind: str) -> None:
    raw = _clean_pdf_bytes()
    grant = _make_grant(raw)
    controller = _controller()
    secret_runner_msg = "native-clamav-crash-secret-token-999"

    def bad_runner(inv_id: str) -> object:
        if runner_kind == "raises":
            raise RuntimeError(secret_runner_msg)
        if runner_kind == "returns_none":
            return None
        if runner_kind == "returns_dict":
            return {"status": "clean", "invocation_id": inv_id}
        if runner_kind == "returns_record_subclass":
            h = hashlib.sha256(raw).hexdigest()
            return _ScanRunRecordSub(
                invocation_id=inv_id, exit_code=0, stdout=_ok(), stderr="", timed_out=False,
                argv=list(ARGV), expected_path="/in/clean.pdf", input_size=len(raw), sha256_before=h,
                sha256_after=h, claimed_sha256=h, definitions_before=_snap(), definitions_after=_snap(),
            )
        if runner_kind == "returns_plain_object":
            return object()
        raise AssertionError(runner_kind)

    with pytest.raises(ScannerControllerError) as exc_info:
        _attest(controller, grant, raw, before_s=1, after_s=2, runner=bad_runner)
    _assert_private_error(
        exc_info.value,
        "runner_failed",
        forbidden_substrings=(secret_runner_msg, RULES_DIGEST_A, "SSSSSSSS"),
    )


# ---------------------------------------------------------------------------
# 8. Deadline and clock enforcement (deadline_denied)
# ---------------------------------------------------------------------------


def test_pre_scan_expired_denies_without_consuming_or_running() -> None:
    raw = _clean_pdf_bytes()
    grant = _make_grant(raw)  # scan_expires_at = ISSUED_AT + 45s
    controller = _controller()

    reader_called = False
    runner_called = False

    def reader() -> bytes:
        nonlocal reader_called
        reader_called = True
        return raw

    def runner(inv_id: str) -> ScanRunRecord:
        nonlocal runner_called
        runner_called = True
        return _record(raw, inv_id)

    with pytest.raises(ScannerControllerError) as exc_info:
        _attest(controller, grant, raw, before_s=45, after_s=46, reader=reader, runner=runner)
    _assert_private_error(exc_info.value, "deadline_denied")
    assert reader_called is False
    assert runner_called is False
    assert controller.is_dispatch_consumed(grant.dispatch_id) is False


def test_post_scan_expired_denies_even_after_clean_run() -> None:
    raw = _clean_pdf_bytes()
    grant = _make_grant(raw)  # scan_expires_at = ISSUED_AT + 45s
    controller = _controller()

    runner_called = False

    def runner(inv_id: str) -> ScanRunRecord:
        nonlocal runner_called
        runner_called = True
        return _record(raw, inv_id)

    with pytest.raises(ScannerControllerError) as exc_info:
        _attest(controller, grant, raw, before_s=40, after_s=45, runner=runner)
    assert runner_called is True
    _assert_private_error(exc_info.value, "deadline_denied")
    assert controller.is_dispatch_consumed(grant.dispatch_id) is True


def test_clock_rollbacks_and_watermark_preservation() -> None:
    raw = _clean_pdf_bytes()
    controller = _controller()

    # First, advance controller watermarks to t+10s via a valid dispatch A
    grant_a = _make_grant(raw, dispatch_id=DISPATCH_ID_A)
    _attest(controller, grant_a, raw, before_s=5, after_s=10)

    grant_b = _make_grant(raw, dispatch_id=DISPATCH_ID_B)

    # 1. now_after < now_before -> deadline_denied
    with pytest.raises(ScannerControllerError) as exc_info:
        _attest(controller, grant_b, raw, before_s=15, after_s=14, before_ns_s=15, after_ns_s=16)
    _assert_private_error(exc_info.value, "deadline_denied")

    # 2. now_after_monotonic_ns < now_before_monotonic_ns -> deadline_denied
    with pytest.raises(ScannerControllerError) as exc_info:
        _attest(controller, grant_b, raw, before_s=15, after_s=16, before_ns_s=15, after_ns_s=14)
    _assert_private_error(exc_info.value, "deadline_denied")

    # 3. Controller-wide wall clock rollback (t+9s < t+10s) -> deadline_denied
    with pytest.raises(ScannerControllerError) as exc_info:
        _attest(controller, grant_b, raw, before_s=9, after_s=12, before_ns_s=12, after_ns_s=13)
    _assert_private_error(exc_info.value, "deadline_denied")

    # 4. Controller-wide monotonic rollback (ns+9s < ns+10s) -> deadline_denied
    with pytest.raises(ScannerControllerError) as exc_info:
        _attest(controller, grant_b, raw, before_s=12, after_s=13, before_ns_s=9, after_ns_s=13)
    _assert_private_error(exc_info.value, "deadline_denied")

    # Watermarks must NOT have been advanced by the failed calls above (still at t+10s),
    # and grant_b must NOT have been consumed; so t+10s succeeds now!
    assert controller.is_dispatch_consumed(DISPATCH_ID_B) is False
    result_b = _attest(controller, grant_b, raw, before_s=10, after_s=11)
    assert result_b.dispatch_id == DISPATCH_ID_B


# ---------------------------------------------------------------------------
# 9. Epoch, exact-type, key-length, and callable checks
# ---------------------------------------------------------------------------


def test_epoch_mismatch_and_invalid_arguments() -> None:
    raw = _clean_pdf_bytes()
    grant_e1 = _make_grant(raw, supervisor_epoch=EPOCH_1)
    grant_e2 = _make_grant(raw, supervisor_epoch=EPOCH_2)
    controller = _controller()

    # Controller constructor rejects invalid epochs
    for bad_epoch in (0, -1, True, False, _IntSub(1), "1", None):
        with pytest.raises(ScannerControllerError) as exc_info:
            ScannerController(supervisor_epoch=bad_epoch, definitions_expected=PIN)  # type: ignore[arg-type]
        _assert_private_error(exc_info.value, "invalid_argument")

    # Wrong supervisor_epoch argument
    with pytest.raises(ScannerControllerError) as exc_info:
        _attest(controller, grant_e2, raw, before_s=1, after_s=2, supervisor_epoch=EPOCH_2)
    _assert_private_error(exc_info.value, "epoch_mismatch")

    # Matching call epoch but grant has mismatched epoch
    with pytest.raises(ScannerControllerError) as exc_info:
        _attest(controller, grant_e2, raw, before_s=1, after_s=2)
    _assert_private_error(exc_info.value, "epoch_mismatch")

    # Invalid scan_key lengths and types
    for bad_key in (
        b"x" * 31,
        b"x" * 4097,
        bytearray(SCAN_KEY_A),
        _BytesSub(SCAN_KEY_A),
        "S" * 32,
        None,
    ):
        with pytest.raises(ScannerControllerError) as exc_info:
            _attest(controller, grant_e1, raw, before_s=1, after_s=1, scan_key=bad_key)
        _assert_private_error(exc_info.value, "invalid_argument", forbidden_substrings=("xxxx", "SSSS"))

    # Non-exact ScanGrant subclass
    sub_grant = _ScanGrantSub(
        supervisor_epoch=EPOCH_1,
        expected=_make_expected(raw),
        source_identity=_make_source_identity(raw),
        registry=_make_registry(),
        expected_rules_digest=RULES_DIGEST_A,
        deadline=_make_deadline(),
        job_expires_at=ISSUED_AT + timedelta(seconds=50),
        scan_expires_at=ISSUED_AT + timedelta(seconds=45),
    )
    with pytest.raises(ScannerControllerError) as exc_info:
        _attest(controller, sub_grant, raw, before_s=1, after_s=2)
    _assert_private_error(exc_info.value, "invalid_argument")

    # Non-callable reader / runner (direct call: the helper substitutes defaults for None)
    for bad_reader, bad_runner in ((None, _clean_runner(raw)), (lambda: raw, "not-callable")):
        with pytest.raises(ScannerControllerError) as exc_info:
            controller.attest_scan_run(
                supervisor_epoch=EPOCH_1,
                grant=grant_e1,
                scan_key=SCAN_KEY_A,
                result_key=RESULT_KEY_A,
                source_reader=bad_reader,  # type: ignore[arg-type]
                scan_run_runner=bad_runner,  # type: ignore[arg-type]
                now_before=ISSUED_AT + timedelta(seconds=1),
                now_before_monotonic_ns=ISSUED_MONOTONIC_NS + 1 * SECOND_NS,
                now_after=ISSUED_AT + timedelta(seconds=2),
                now_after_monotonic_ns=ISSUED_MONOTONIC_NS + 2 * SECOND_NS,
            )
        _assert_private_error(exc_info.value, "invalid_argument")

    # bool / subclass for monotonic_ns -> rejected by clock validation as deadline_denied
    for bad_ns in (True, _IntSub(ISSUED_MONOTONIC_NS + SECOND_NS)):
        with pytest.raises(ScannerControllerError) as exc_info:
            controller.attest_scan_run(
                supervisor_epoch=EPOCH_1,
                grant=grant_e1,
                scan_key=SCAN_KEY_A,
                result_key=RESULT_KEY_A,
                source_reader=lambda: raw,
                scan_run_runner=_clean_runner(raw),
                now_before=ISSUED_AT + timedelta(seconds=1),
                now_before_monotonic_ns=bad_ns,  # type: ignore[arg-type]
                now_after=ISSUED_AT + timedelta(seconds=2),
                now_after_monotonic_ns=ISSUED_MONOTONIC_NS + 2 * SECOND_NS,
            )
        _assert_private_error(exc_info.value, "deadline_denied")

    # None of the rejected calls consumed the dispatch.
    assert controller.is_dispatch_consumed(grant_e1.dispatch_id) is False


# ---------------------------------------------------------------------------
# 10. Concurrency: two threads racing attest_scan_run for the same dispatch_id
# ---------------------------------------------------------------------------


def test_concurrent_attest_scan_run_same_dispatch_at_most_one_succeeds() -> None:
    raw = _clean_pdf_bytes()
    grant = _make_grant(raw, dispatch_id=DISPATCH_ID_C)
    controller = _controller()

    barrier = threading.Barrier(2)
    results: list[SignedScanResult] = []
    errors: list[ScannerControllerError] = []
    lock = threading.Lock()
    reader_calls = 0
    runner_calls = 0

    def reader() -> bytes:
        nonlocal reader_calls
        reader_calls += 1
        return raw

    def runner(inv_id: str) -> ScanRunRecord:
        nonlocal runner_calls
        runner_calls += 1
        return _record(raw, inv_id)

    def worker() -> None:
        barrier.wait(timeout=5.0)
        try:
            res = _attest(controller, grant, raw, before_s=1, after_s=1, reader=reader, runner=runner)
            with lock:
                results.append(res)
        except ScannerControllerError as exc:
            with lock:
                errors.append(exc)

    threads = [threading.Thread(target=worker), threading.Thread(target=worker)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10.0)
        assert not t.is_alive()

    assert len(results) == 1
    assert len(errors) == 1
    _assert_private_error(errors[0], "duplicate_dispatch")
    assert reader_calls == 1
    assert runner_calls == 1
    assert controller.is_dispatch_consumed(DISPATCH_ID_C) is True


# ---------------------------------------------------------------------------
# 11. Regression: the legacy runner-asserted signing path is gone
# ---------------------------------------------------------------------------


def test_controller_has_no_legacy_attest_scan_and_signing_requires_mapper(monkeypatch) -> None:
    assert not hasattr(ScannerController, "attest_scan")
    assert not hasattr(scanner_controller_module, "ScannerVerdict")
    assert "ScannerVerdict" not in scanner_controller_module.__all__
    public = {n for n in dir(ScannerController) if not n.startswith("_")}
    # A new public method must be added here deliberately and proven to route through map_scan_run.
    assert public == {"attest_scan_run", "is_dispatch_consumed"}

    raw = _clean_pdf_bytes()
    mapper_calls: list[dict] = []
    real_map = scanner_controller_module.map_scan_run

    def spy(**kwargs):
        mapper_calls.append(kwargs)
        return real_map(**kwargs)

    # Clean run: signing happens only after exactly one controller-side mapping, fed controller-owned facts.
    monkeypatch.setattr(scanner_controller_module, "map_scan_run", spy)
    result = _attest(_controller(), _make_grant(raw), raw, before_s=1, after_s=2,
                     runner=lambda inv_id: _record(raw, inv_id, input_size=0))
    assert type(result) is SignedScanResult
    assert len(mapper_calls) == 1
    assert mapper_calls[0]["input_size"] == len(raw)
    assert mapper_calls[0]["scanner_id"] == SCANNER_ID_A
    assert mapper_calls[0]["definitions_expected"] == PIN

    # A perfectly clean-looking run must NOT be signed when the mapper says non-clean.
    monkeypatch.setattr(
        scanner_controller_module, "map_scan_run",
        lambda **_kw: ScanRunResult("infected", ("signature_found",), None),
    )
    controller = _controller()
    grant = _make_grant(raw)
    with pytest.raises(ScannerControllerError) as exc_info:
        _attest(controller, grant, raw, before_s=1, after_s=2)
    _assert_private_error(exc_info.value, "verdict_rejected")
    assert exc_info.value.scan_reasons == ("signature_found",)
    assert controller.is_dispatch_consumed(grant.dispatch_id) is True

    # A mapper that crashes fails closed too.
    def crash(**_kw):
        raise RuntimeError("mapper exploded")

    monkeypatch.setattr(scanner_controller_module, "map_scan_run", crash)
    with pytest.raises(ScannerControllerError) as exc_info:
        _attest(_controller(), _make_grant(raw), raw, before_s=1, after_s=2)
    _assert_private_error(exc_info.value, "verdict_rejected", forbidden_substrings=("exploded",))
    assert exc_info.value.scan_reasons == ("mapper_failed",)


def test_clean_mapper_verdict_for_another_scanner_is_not_signed(monkeypatch) -> None:
    """The controller re-checks the mapper's verdict against the grant's registry scanner id."""
    raw = _clean_pdf_bytes()
    foreign = ScanVerdict.from_run(scanner_id=SCANNER_ID_OTHER, source_sha256=hashlib.sha256(raw).hexdigest(),
                                   status="clean", definitions_sha256=RULES_DIGEST_A, argv=list(ARGV))
    monkeypatch.setattr(scanner_controller_module, "map_scan_run",
                        lambda **_kw: ScanRunResult("clean", (), foreign))
    controller = _controller()
    grant = _make_grant(raw)
    with pytest.raises(ScannerControllerError) as exc_info:
        _attest(controller, grant, raw, before_s=1, after_s=2)
    _assert_private_error(exc_info.value, "verdict_rejected")
    assert exc_info.value.scan_reasons == ("verdict_binding_mismatch",)
    assert controller.is_dispatch_consumed(grant.dispatch_id) is True


# ---------------------------------------------------------------------------
# DEV-010 P3: separate result_key and controller-signed result envelope
# ---------------------------------------------------------------------------


def test_result_key_must_be_a_signing_entry_for_the_registry_scanner_distinct_from_scan_key() -> None:
    from modules.ingestion.keyring import ALG_ED25519

    raw = _clean_pdf_bytes()
    grant = _make_grant(raw)
    controller = _controller()
    not_after = int((ISSUED_AT + timedelta(seconds=2)).timestamp())
    bad_keys = (
        RESULT_KEY_A_MATERIAL, bytearray(RESULT_KEY_A_MATERIAL), _BytesSub(RESULT_KEY_A_MATERIAL), "R" * 32, None,
        SCAN_KEY_A, {"scanner_id": SCANNER_ID_A}, _result_entry(SCANNER_ID_A, material=SCAN_KEY_A),
        _result_entry(SCANNER_ID_OTHER, material=RESULT_KEY_A_MATERIAL),
        _result_entry(SCANNER_ID_A, status="verify_only", material=RESULT_KEY_A_MATERIAL),
        _result_entry(SCANNER_ID_A, status="revoked", material=RESULT_KEY_A_MATERIAL),
        # Usable at now_before (1 s) but not at now_after (2 s == not_after): refused before the burn.
        _result_entry(SCANNER_ID_A, not_after=not_after, material=RESULT_KEY_A_MATERIAL),
        _result_entry(SCANNER_ID_A, alg=ALG_ED25519, material=RESULT_KEY_A_MATERIAL),
    )
    for bad_key in bad_keys:
        with pytest.raises(ScannerControllerError) as exc_info:
            _attest(controller, grant, raw, before_s=1, after_s=2, result_key=bad_key)
        _assert_private_error(exc_info.value, "invalid_argument",
                              forbidden_substrings=("SSSS", RESULT_KEY_A_MATERIAL.hex(), repr(RESULT_KEY_A_MATERIAL)))
    # Key validation happens before the dispatch is burned.
    assert controller.is_dispatch_consumed(grant.dispatch_id) is False
    assert REASON_CODES == EXPECTED_REASON_CODES
    assert RESULT_KEY_A_MATERIAL.hex() not in repr(RESULT_KEY_A) and RESULT_KEY_A_MATERIAL.hex() not in str(RESULT_KEY_A)


def test_rotation_controller_signs_with_the_active_entry_and_both_entries_verify() -> None:
    from workers.parser.scan_result_envelope import ScanResultEnvelopeError, verify_scan_result

    old = _result_entry(SCANNER_ID_A, status="verify_only", material=secrets.token_bytes(32))
    new = _result_entry(SCANNER_ID_A, material=secrets.token_bytes(32))
    raw = _clean_pdf_bytes()
    with pytest.raises(ScannerControllerError):
        _attest(_controller(), _make_grant(raw), raw, before_s=1, after_s=2, result_key=old)
    result = _attest(_controller(), _make_grant(raw), raw, before_s=2, after_s=5, result_key=new)
    envelope = result.as_result_envelope_dict()
    assert envelope["payload"]["key_id"] == new.key_id and envelope["payload"]["environment"] == "synthetic"
    payload = envelope["payload"]
    expected = {k: payload[k] for k in ("dispatch_id", "source_sha256", "byte_count", "scanner_id",
                                        "definitions_sha256", "scan_args_sha256", "image_id", "binaries_sha256",
                                        "positive_control")}
    now = int((ISSUED_AT + timedelta(seconds=5)).timestamp())
    both = _result_keyring(old, new)
    assert verify_scan_result(envelope, both, expected=expected, environment="synthetic", now=now) == payload
    with pytest.raises(ScanResultEnvelopeError) as caught:
        verify_scan_result(envelope, _result_keyring(old), expected=expected, environment="synthetic", now=now)
    assert caught.value.code == "unknown_key"


def test_result_envelope_expiry_never_exceeds_the_key_not_after() -> None:
    raw = _clean_pdf_bytes()
    not_after = int((ISSUED_AT + timedelta(seconds=30)).timestamp())
    entry = _result_entry(SCANNER_ID_A, not_after=not_after, material=secrets.token_bytes(32))
    result = _attest(_controller(), _make_grant(raw), raw, before_s=2, after_s=5, result_key=entry)
    assert result.result_envelope["payload"]["expires_at"] == not_after


def test_result_envelope_binds_controller_measured_facts_and_verifies() -> None:
    from workers.parser.scan_result_envelope import SCHEMA, verify_scan_result
    from workers.parser.scan_verdict import clamscan_args_digest

    raw = _clean_pdf_bytes()
    grant = _make_grant(raw)
    result = _attest(_controller(), grant, raw, before_s=2, after_s=5)
    envelope = result.as_result_envelope_dict()
    payload = envelope["payload"]
    assert payload == {
        "schema": SCHEMA,
        "key_id": RESULT_KEY_A.key_id,
        "environment": "synthetic",
        "dispatch_id": grant.dispatch_id,
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "byte_count": len(raw),
        "invocation_id": result.invocation_id,
        "scanner_id": SCANNER_ID_A,
        "definitions_sha256": RULES_DIGEST_A,
        "scan_args_sha256": clamscan_args_digest(ARGV),
        "image_id": IMAGE_ID_A,
        "binaries_sha256": binaries_digest(BINARIES_A),
        "positive_control": False,
        "status": "clean",
        # Never later than the grant's scan expiry (45 s) nor the verifier window after now_after (5 s + 120 s).
        "expires_at": int((ISSUED_AT + timedelta(seconds=45)).timestamp()),
    }
    expected = {k: payload[k] for k in ("dispatch_id", "source_sha256", "byte_count", "scanner_id",
                                        "definitions_sha256", "scan_args_sha256", "image_id", "binaries_sha256",
                                        "positive_control")}
    now = int((ISSUED_AT + timedelta(seconds=5)).timestamp())
    keys = _result_keyring(RESULT_KEY_A)
    assert verify_scan_result(envelope, keys, expected=expected, environment="synthetic", now=now) == payload
    from workers.parser.scan_result_envelope import ScanResultEnvelopeError
    scan_key_entry = _result_keyring(_result_entry(SCANNER_ID_A, material=SCAN_KEY_A))
    with pytest.raises(ScanResultEnvelopeError):
        verify_scan_result(envelope, scan_key_entry, expected=expected, environment="synthetic", now=now)
    # The launcher scan envelope is unchanged and is not a result envelope.
    with pytest.raises(ScanResultEnvelopeError):
        verify_scan_result(result.as_envelope_dict(), scan_key_entry, expected=expected, environment="synthetic",
                           now=now)
    # Frozen on the result; the dict copy is fresh.
    with pytest.raises(TypeError):
        result.result_envelope["payload"]["status"] = "dirty"  # type: ignore[index]
    envelope["payload"]["byte_count"] = 1
    assert result.as_result_envelope_dict()["payload"]["byte_count"] == len(raw)


def test_result_envelope_expiry_is_capped_at_now_after_plus_verifier_window(monkeypatch) -> None:
    # A real DispatchDeadline caps lifetimes at 120 s, so the cap is defence in depth; neutralise the deadline
    # to show the controller itself never signs past now_after + 120 s.
    monkeypatch.setattr(DispatchDeadline, "remaining_ns", lambda self, **kwargs: 1)
    raw = _clean_pdf_bytes()
    grant = _make_grant(raw, job_expires_at=ISSUED_AT + timedelta(seconds=500),
                        scan_expires_at=ISSUED_AT + timedelta(seconds=400))
    result = _attest(_controller(), grant, raw, before_s=2, after_s=5)
    now_after = ISSUED_AT + timedelta(seconds=5)
    assert result.result_envelope["payload"]["expires_at"] == int(now_after.timestamp()) + 120
    assert result.envelope["payload"]["expires_at"] == int((ISSUED_AT + timedelta(seconds=400)).timestamp())


def test_rejected_runs_emit_no_result_envelope() -> None:
    raw = _clean_pdf_bytes()
    controller = _controller()
    with pytest.raises(ScannerControllerError) as exc_info:
        _attest(controller, _make_grant(raw), raw, before_s=1, after_s=2,
                runner=lambda inv: _record(raw, inv, stdout=_infected_stdout(), exit_code=1))
    assert exc_info.value.code == "verdict_rejected"
    assert controller.is_dispatch_consumed(DISPATCH_ID_A) is True
