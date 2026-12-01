"""Adversarial unit and composition tests for the trusted scanner controller seam."""

from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
import hashlib
import io
import re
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
from workers.parser.release_gate import ReleaseGate, ScanAttestation, SourceIdentity
from workers.parser.scanner_controller import (
    REASON_CODES,
    ScanGrant,
    ScannerController,
    ScannerControllerError,
    ScannerVerdict,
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
RULES_DIGEST_A = "b" * 64
RULES_DIGEST_DRIFTED = "f" * 64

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
JOB_KEY_A = b"J" * 32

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


class _ScannerVerdictSub(ScannerVerdict):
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


def _make_clean_verdict(
    invocation_id: str,
    raw: bytes,
    *,
    scanner_id: str = SCANNER_ID_A,
    rules_digest: str = RULES_DIGEST_A,
    status: str = "clean",
    bytes_scanned: int | None = None,
    complete: bool = True,
    timed_out: bool = False,
    skipped: bool = False,
    unsupported: bool = False,
    native_error: bool = False,
) -> ScannerVerdict:
    return ScannerVerdict(
        invocation_id=invocation_id,
        scanner_id=scanner_id,
        rules_digest=rules_digest,
        status=status,
        bytes_scanned=len(raw) if bytes_scanned is None else bytes_scanned,
        complete=complete,
        timed_out=timed_out,
        skipped=skipped,
        unsupported=unsupported,
        native_error=native_error,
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

    verdict = _make_clean_verdict("inv-001", raw)
    assert not hasattr(verdict, "__dict__")
    with pytest.raises(FrozenInstanceError):
        verdict.status = "dirty"  # type: ignore[misc]

    controller = ScannerController(supervisor_epoch=EPOCH_1)
    result = controller.attest_scan(
        supervisor_epoch=EPOCH_1,
        grant=grant,
        scan_key=SCAN_KEY_A,
        source_reader=lambda: raw,
        scan_runner=lambda inv_id: _make_clean_verdict(inv_id, raw),
        now_before=ISSUED_AT + timedelta(seconds=1),
        now_before_monotonic_ns=ISSUED_MONOTONIC_NS + 1 * SECOND_NS,
        now_after=ISSUED_AT + timedelta(seconds=2),
        now_after_monotonic_ns=ISSUED_MONOTONIC_NS + 2 * SECOND_NS,
    )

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


def test_scanner_verdict_validation_rejects_bad_fields() -> None:
    raw = _clean_pdf_bytes()
    bad_kwargs_list: list[dict[str, object]] = [
        {"invocation_id": ""},
        {"invocation_id": "has space"},
        {"invocation_id": "a" * 129},
        {"invocation_id": "non-ascii-\u00e9"},
        {"invocation_id": _StrSub("inv-1")},
        {"scanner_id": ""},
        {"scanner_id": "bad scanner!"},
        {"scanner_id": _StrSub(SCANNER_ID_A)},
        {"rules_digest": "short"},
        {"rules_digest": _StrSub(RULES_DIGEST_A)},
        {"status": ""},
        {"status": "a" * 33},
        {"status": "clean-\u00e9"},
        {"status": _StrSub("clean")},
        {"bytes_scanned": -1},
        {"bytes_scanned": True},
        {"bytes_scanned": _IntSub(len(raw))},
        {"complete": 1},
        {"timed_out": 0},
        {"skipped": 0},
        {"unsupported": 0},
        {"native_error": 0},
    ]
    for overrides in bad_kwargs_list:
        kwargs = dict(overrides)
        inv_id = kwargs.pop("invocation_id", "inv-1")
        with pytest.raises(ScannerControllerError) as exc_info:
            _make_clean_verdict(inv_id, raw, **kwargs)  # type: ignore[arg-type]
        _assert_private_error(exc_info.value, "invalid_argument")


# ---------------------------------------------------------------------------
# 2. Happy path attest_scan
# ---------------------------------------------------------------------------


def test_happy_path_attest_scan_emits_verified_envelope_and_attestation() -> None:
    raw = _clean_pdf_bytes()
    grant = _make_grant(raw)
    controller = ScannerController(supervisor_epoch=EPOCH_1)
    assert controller.is_dispatch_consumed(grant.dispatch_id) is False

    seen_invocations: list[str] = []

    def runner(invocation_id: str) -> ScannerVerdict:
        seen_invocations.append(invocation_id)
        return _make_clean_verdict(invocation_id, raw)

    now_before = ISSUED_AT + timedelta(seconds=2)
    now_after = ISSUED_AT + timedelta(seconds=5)
    result = controller.attest_scan(
        supervisor_epoch=EPOCH_1,
        grant=grant,
        scan_key=SCAN_KEY_A,
        source_reader=lambda: raw,
        scan_runner=runner,
        now_before=now_before,
        now_before_monotonic_ns=ISSUED_MONOTONIC_NS + 2 * SECOND_NS,
        now_after=now_after,
        now_after_monotonic_ns=ISSUED_MONOTONIC_NS + 5 * SECOND_NS,
    )

    assert len(seen_invocations) == 1
    assert re.fullmatch(r"[0-9a-f]{32}", seen_invocations[0]) is not None
    assert controller.is_dispatch_consumed(grant.dispatch_id) is True

    assert result.dispatch_id == grant.dispatch_id
    assert result.invocation_id == seen_invocations[0]
    assert result.scanner_id == SCANNER_ID_A
    assert result.rules_digest == RULES_DIGEST_A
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

    # 3. Sign job envelope with job_key (broker) and attest clean scan with scan_key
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
    controller = ScannerController(supervisor_epoch=EPOCH_1)
    scan_result = controller.attest_scan(
        supervisor_epoch=EPOCH_1,
        grant=grant,
        scan_key=scanner_scan_delivery.key_bytes,
        source_reader=lambda: raw,
        scan_runner=lambda inv_id: _make_clean_verdict(inv_id, raw),
        now_before=ISSUED_AT + timedelta(seconds=8),
        now_before_monotonic_ns=ISSUED_MONOTONIC_NS + 8 * SECOND_NS,
        now_after=ISSUED_AT + timedelta(seconds=10),
        now_after_monotonic_ns=ISSUED_MONOTONIC_NS + 10 * SECOND_NS,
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
    controller = ScannerController(supervisor_epoch=EPOCH_1)

    t1_before = ISSUED_AT + timedelta(seconds=1)
    t1_before_ns = ISSUED_MONOTONIC_NS + 1 * SECOND_NS
    t1_after = ISSUED_AT + timedelta(seconds=2)
    t1_after_ns = ISSUED_MONOTONIC_NS + 2 * SECOND_NS

    if first_outcome == "success":
        controller.attest_scan(
            supervisor_epoch=EPOCH_1,
            grant=grant,
            scan_key=SCAN_KEY_A,
            source_reader=lambda: raw,
            scan_runner=lambda inv_id: _make_clean_verdict(inv_id, raw),
            now_before=t1_before,
            now_before_monotonic_ns=t1_before_ns,
            now_after=t1_after,
            now_after_monotonic_ns=t1_after_ns,
        )
    elif first_outcome == "source_measurement_mismatch":
        with pytest.raises(ScannerControllerError) as exc_info:
            controller.attest_scan(
                supervisor_epoch=EPOCH_1,
                grant=grant,
                scan_key=SCAN_KEY_A,
                source_reader=lambda: raw[:-1],
                scan_runner=lambda inv_id: _make_clean_verdict(inv_id, raw),
                now_before=t1_before,
                now_before_monotonic_ns=t1_before_ns,
                now_after=t1_after,
                now_after_monotonic_ns=t1_after_ns,
            )
        _assert_private_error(exc_info.value, "source_measurement_mismatch")
    elif first_outcome == "runner_failed":
        with pytest.raises(ScannerControllerError) as exc_info:
            controller.attest_scan(
                supervisor_epoch=EPOCH_1,
                grant=grant,
                scan_key=SCAN_KEY_A,
                source_reader=lambda: raw,
                scan_runner=lambda _inv_id: (_ for _ in ()).throw(RuntimeError("boom")),
                now_before=t1_before,
                now_before_monotonic_ns=t1_before_ns,
                now_after=t1_after,
                now_after_monotonic_ns=t1_after_ns,
            )
        _assert_private_error(exc_info.value, "runner_failed")
    elif first_outcome == "verdict_rejected":
        with pytest.raises(ScannerControllerError) as exc_info:
            controller.attest_scan(
                supervisor_epoch=EPOCH_1,
                grant=grant,
                scan_key=SCAN_KEY_A,
                source_reader=lambda: raw,
                scan_runner=lambda inv_id: _make_clean_verdict(inv_id, raw, status="dirty"),
                now_before=t1_before,
                now_before_monotonic_ns=t1_before_ns,
                now_after=t1_after,
                now_after_monotonic_ns=t1_after_ns,
            )
        _assert_private_error(exc_info.value, "verdict_rejected")
    elif first_outcome == "post_scan_expired":
        with pytest.raises(ScannerControllerError) as exc_info:
            controller.attest_scan(
                supervisor_epoch=EPOCH_1,
                grant=grant,
                scan_key=SCAN_KEY_A,
                source_reader=lambda: raw,
                scan_runner=lambda inv_id: _make_clean_verdict(inv_id, raw),
                now_before=t1_before,
                now_before_monotonic_ns=t1_before_ns,
                now_after=ISSUED_AT + timedelta(seconds=46),
                now_after_monotonic_ns=ISSUED_MONOTONIC_NS + 46 * SECOND_NS,
            )
        _assert_private_error(exc_info.value, "deadline_denied")

    assert controller.is_dispatch_consumed(grant.dispatch_id) is True

    # Retry with the same dispatch_id MUST be denied without calling reader or runner
    reader_called = False
    runner_called = False

    def retry_reader() -> bytes:
        nonlocal reader_called
        reader_called = True
        return raw

    def retry_runner(inv_id: str) -> ScannerVerdict:
        nonlocal runner_called
        runner_called = True
        return _make_clean_verdict(inv_id, raw)

    with pytest.raises(ScannerControllerError) as retry_exc:
        controller.attest_scan(
            supervisor_epoch=EPOCH_1,
            grant=grant,
            scan_key=SCAN_KEY_A,
            source_reader=retry_reader,
            scan_runner=retry_runner,
            now_before=ISSUED_AT + timedelta(seconds=3),
            now_before_monotonic_ns=ISSUED_MONOTONIC_NS + 3 * SECOND_NS,
            now_after=ISSUED_AT + timedelta(seconds=4),
            now_after_monotonic_ns=ISSUED_MONOTONIC_NS + 4 * SECOND_NS,
        )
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
def test_source_measurement_mismatch_never_calls_scan_runner(bad_source_kind: str) -> None:
    raw = _clean_pdf_bytes()
    grant = _make_grant(raw)
    controller = ScannerController(supervisor_epoch=EPOCH_1)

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

    def runner(inv_id: str) -> ScannerVerdict:
        nonlocal runner_called
        runner_called = True
        return _make_clean_verdict(inv_id, raw)

    with pytest.raises(ScannerControllerError) as exc_info:
        controller.attest_scan(
            supervisor_epoch=EPOCH_1,
            grant=grant,
            scan_key=SCAN_KEY_A,
            source_reader=bad_reader,  # type: ignore[arg-type]
            scan_runner=runner,
            now_before=ISSUED_AT + timedelta(seconds=1),
            now_before_monotonic_ns=ISSUED_MONOTONIC_NS + 1 * SECOND_NS,
            now_after=ISSUED_AT + timedelta(seconds=2),
            now_after_monotonic_ns=ISSUED_MONOTONIC_NS + 2 * SECOND_NS,
        )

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
# 6. Every rejected verdict condition (verdict_rejected, parametrized)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "case_name,verdict_overrides",
    [
        ("status_dirty", {"status": "dirty"}),
        ("status_infected", {"status": "infected"}),
        ("status_indeterminate", {"status": "indeterminate"}),
        ("status_error", {"status": "error"}),
        ("status_uppercase_CLEAN", {"status": "CLEAN"}),
        ("incomplete", {"complete": False}),
        ("timed_out", {"timed_out": True}),
        ("skipped", {"skipped": True}),
        ("unsupported", {"unsupported": True}),
        ("native_error", {"native_error": True}),
        ("wrong_invocation_id", {"invocation_id": "forged-invocation-id-0001"}),
        ("wrong_scanner_id", {"scanner_id": SCANNER_ID_OTHER}),
        ("drifted_rules_digest", {"rules_digest": RULES_DIGEST_DRIFTED}),
        ("zero_bytes_scanned", {"bytes_scanned": 0}),
        ("partial_bytes_scanned", {"bytes_scanned": -1}),  # sentinel for len(raw) - 1
        ("overcounted_bytes_scanned", {"bytes_scanned": -2}),  # sentinel for len(raw) + 1
    ],
)
def test_verdict_rejected_for_every_non_clean_or_mismatched_condition(
    case_name: str, verdict_overrides: dict[str, object]
) -> None:
    raw = _clean_pdf_bytes()
    grant = _make_grant(raw)
    controller = ScannerController(supervisor_epoch=EPOCH_1)

    def runner(invocation_id: str) -> ScannerVerdict:
        kwargs: dict[str, object] = dict(verdict_overrides)
        if kwargs.get("bytes_scanned") == -1:
            kwargs["bytes_scanned"] = len(raw) - 1
        elif kwargs.get("bytes_scanned") == -2:
            kwargs["bytes_scanned"] = len(raw) + 1
        inv = str(kwargs.pop("invocation_id", invocation_id))
        return _make_clean_verdict(inv, raw, **kwargs)  # type: ignore[arg-type]

    with pytest.raises(ScannerControllerError) as exc_info:
        controller.attest_scan(
            supervisor_epoch=EPOCH_1,
            grant=grant,
            scan_key=SCAN_KEY_A,
            source_reader=lambda: raw,
            scan_runner=runner,
            now_before=ISSUED_AT + timedelta(seconds=1),
            now_before_monotonic_ns=ISSUED_MONOTONIC_NS + 1 * SECOND_NS,
            now_after=ISSUED_AT + timedelta(seconds=2),
            now_after_monotonic_ns=ISSUED_MONOTONIC_NS + 2 * SECOND_NS,
        )
    _assert_private_error(
        exc_info.value,
        "verdict_rejected",
        forbidden_substrings=(RULES_DIGEST_A, RULES_DIGEST_DRIFTED, SCANNER_ID_OTHER),
    )


def test_stale_invocation_id_replay_across_dispatches_is_rejected() -> None:
    raw = _clean_pdf_bytes()
    controller = ScannerController(supervisor_epoch=EPOCH_1)

    grant_a = _make_grant(raw, dispatch_id=DISPATCH_ID_A)
    grant_b = _make_grant(raw, dispatch_id=DISPATCH_ID_B)

    result_a = controller.attest_scan(
        supervisor_epoch=EPOCH_1,
        grant=grant_a,
        scan_key=SCAN_KEY_A,
        source_reader=lambda: raw,
        scan_runner=lambda inv_id: _make_clean_verdict(inv_id, raw),
        now_before=ISSUED_AT + timedelta(seconds=1),
        now_before_monotonic_ns=ISSUED_MONOTONIC_NS + 1 * SECOND_NS,
        now_after=ISSUED_AT + timedelta(seconds=2),
        now_after_monotonic_ns=ISSUED_MONOTONIC_NS + 2 * SECOND_NS,
    )

    seen_second: list[str] = []

    def replay_runner(inv_id: str) -> ScannerVerdict:
        seen_second.append(inv_id)
        return _make_clean_verdict(result_a.invocation_id, raw)

    with pytest.raises(ScannerControllerError) as exc_info:
        controller.attest_scan(
            supervisor_epoch=EPOCH_1,
            grant=grant_b,
            scan_key=SCAN_KEY_A,
            source_reader=lambda: raw,
            scan_runner=replay_runner,
            now_before=ISSUED_AT + timedelta(seconds=3),
            now_before_monotonic_ns=ISSUED_MONOTONIC_NS + 3 * SECOND_NS,
            now_after=ISSUED_AT + timedelta(seconds=4),
            now_after_monotonic_ns=ISSUED_MONOTONIC_NS + 4 * SECOND_NS,
        )
    assert len(seen_second) == 1
    assert seen_second[0] != result_a.invocation_id
    _assert_private_error(exc_info.value, "verdict_rejected")


# ---------------------------------------------------------------------------
# 7. Runner failures (runner_failed)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "runner_kind",
    ["raises", "returns_none", "returns_dict", "returns_verdict_subclass"],
)
def test_runner_failures_raise_runner_failed_without_leaking_details(runner_kind: str) -> None:
    raw = _clean_pdf_bytes()
    grant = _make_grant(raw)
    controller = ScannerController(supervisor_epoch=EPOCH_1)
    secret_runner_msg = "native-clamav-crash-secret-token-999"

    def bad_runner(inv_id: str) -> object:
        if runner_kind == "raises":
            raise RuntimeError(secret_runner_msg)
        if runner_kind == "returns_none":
            return None
        if runner_kind == "returns_dict":
            return {"status": "clean", "invocation_id": inv_id}
        if runner_kind == "returns_verdict_subclass":
            return _ScannerVerdictSub(
                invocation_id=inv_id,
                scanner_id=SCANNER_ID_A,
                rules_digest=RULES_DIGEST_A,
                status="clean",
                bytes_scanned=len(raw),
                complete=True,
                timed_out=False,
                skipped=False,
                unsupported=False,
                native_error=False,
            )
        raise AssertionError(runner_kind)

    with pytest.raises(ScannerControllerError) as exc_info:
        controller.attest_scan(
            supervisor_epoch=EPOCH_1,
            grant=grant,
            scan_key=SCAN_KEY_A,
            source_reader=lambda: raw,
            scan_runner=bad_runner,  # type: ignore[arg-type]
            now_before=ISSUED_AT + timedelta(seconds=1),
            now_before_monotonic_ns=ISSUED_MONOTONIC_NS + 1 * SECOND_NS,
            now_after=ISSUED_AT + timedelta(seconds=2),
            now_after_monotonic_ns=ISSUED_MONOTONIC_NS + 2 * SECOND_NS,
        )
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
    controller = ScannerController(supervisor_epoch=EPOCH_1)

    reader_called = False
    runner_called = False

    def reader() -> bytes:
        nonlocal reader_called
        reader_called = True
        return raw

    def runner(inv_id: str) -> ScannerVerdict:
        nonlocal runner_called
        runner_called = True
        return _make_clean_verdict(inv_id, raw)

    with pytest.raises(ScannerControllerError) as exc_info:
        controller.attest_scan(
            supervisor_epoch=EPOCH_1,
            grant=grant,
            scan_key=SCAN_KEY_A,
            source_reader=reader,
            scan_runner=runner,
            now_before=ISSUED_AT + timedelta(seconds=45),
            now_before_monotonic_ns=ISSUED_MONOTONIC_NS + 45 * SECOND_NS,
            now_after=ISSUED_AT + timedelta(seconds=46),
            now_after_monotonic_ns=ISSUED_MONOTONIC_NS + 46 * SECOND_NS,
        )
    _assert_private_error(exc_info.value, "deadline_denied")
    assert reader_called is False
    assert runner_called is False
    assert controller.is_dispatch_consumed(grant.dispatch_id) is False


def test_post_scan_expired_denies_even_after_clean_verdict() -> None:
    raw = _clean_pdf_bytes()
    grant = _make_grant(raw)  # scan_expires_at = ISSUED_AT + 45s
    controller = ScannerController(supervisor_epoch=EPOCH_1)

    runner_called = False

    def runner(inv_id: str) -> ScannerVerdict:
        nonlocal runner_called
        runner_called = True
        return _make_clean_verdict(inv_id, raw)

    with pytest.raises(ScannerControllerError) as exc_info:
        controller.attest_scan(
            supervisor_epoch=EPOCH_1,
            grant=grant,
            scan_key=SCAN_KEY_A,
            source_reader=lambda: raw,
            scan_runner=runner,
            now_before=ISSUED_AT + timedelta(seconds=40),
            now_before_monotonic_ns=ISSUED_MONOTONIC_NS + 40 * SECOND_NS,
            now_after=ISSUED_AT + timedelta(seconds=45),
            now_after_monotonic_ns=ISSUED_MONOTONIC_NS + 45 * SECOND_NS,
        )
    assert runner_called is True
    _assert_private_error(exc_info.value, "deadline_denied")
    assert controller.is_dispatch_consumed(grant.dispatch_id) is True


def test_clock_rollbacks_and_watermark_preservation() -> None:
    raw = _clean_pdf_bytes()
    controller = ScannerController(supervisor_epoch=EPOCH_1)

    # First, advance controller watermarks to t+10s via a valid dispatch A
    grant_a = _make_grant(raw, dispatch_id=DISPATCH_ID_A)
    controller.attest_scan(
        supervisor_epoch=EPOCH_1,
        grant=grant_a,
        scan_key=SCAN_KEY_A,
        source_reader=lambda: raw,
        scan_runner=lambda inv_id: _make_clean_verdict(inv_id, raw),
        now_before=ISSUED_AT + timedelta(seconds=5),
        now_before_monotonic_ns=ISSUED_MONOTONIC_NS + 5 * SECOND_NS,
        now_after=ISSUED_AT + timedelta(seconds=10),
        now_after_monotonic_ns=ISSUED_MONOTONIC_NS + 10 * SECOND_NS,
    )

    grant_b = _make_grant(raw, dispatch_id=DISPATCH_ID_B)

    # 1. now_after < now_before -> deadline_denied
    with pytest.raises(ScannerControllerError) as exc_info:
        controller.attest_scan(
            supervisor_epoch=EPOCH_1,
            grant=grant_b,
            scan_key=SCAN_KEY_A,
            source_reader=lambda: raw,
            scan_runner=lambda inv_id: _make_clean_verdict(inv_id, raw),
            now_before=ISSUED_AT + timedelta(seconds=15),
            now_before_monotonic_ns=ISSUED_MONOTONIC_NS + 15 * SECOND_NS,
            now_after=ISSUED_AT + timedelta(seconds=14),
            now_after_monotonic_ns=ISSUED_MONOTONIC_NS + 16 * SECOND_NS,
        )
    _assert_private_error(exc_info.value, "deadline_denied")

    # 2. now_after_monotonic_ns < now_before_monotonic_ns -> deadline_denied
    with pytest.raises(ScannerControllerError) as exc_info:
        controller.attest_scan(
            supervisor_epoch=EPOCH_1,
            grant=grant_b,
            scan_key=SCAN_KEY_A,
            source_reader=lambda: raw,
            scan_runner=lambda inv_id: _make_clean_verdict(inv_id, raw),
            now_before=ISSUED_AT + timedelta(seconds=15),
            now_before_monotonic_ns=ISSUED_MONOTONIC_NS + 15 * SECOND_NS,
            now_after=ISSUED_AT + timedelta(seconds=16),
            now_after_monotonic_ns=ISSUED_MONOTONIC_NS + 14 * SECOND_NS,
        )
    _assert_private_error(exc_info.value, "deadline_denied")

    # 3. Controller-wide wall clock rollback (t+9s < t+10s) -> deadline_denied
    with pytest.raises(ScannerControllerError) as exc_info:
        controller.attest_scan(
            supervisor_epoch=EPOCH_1,
            grant=grant_b,
            scan_key=SCAN_KEY_A,
            source_reader=lambda: raw,
            scan_runner=lambda inv_id: _make_clean_verdict(inv_id, raw),
            now_before=ISSUED_AT + timedelta(seconds=9),
            now_before_monotonic_ns=ISSUED_MONOTONIC_NS + 12 * SECOND_NS,
            now_after=ISSUED_AT + timedelta(seconds=12),
            now_after_monotonic_ns=ISSUED_MONOTONIC_NS + 13 * SECOND_NS,
        )
    _assert_private_error(exc_info.value, "deadline_denied")

    # 4. Controller-wide monotonic rollback (ns+9s < ns+10s) -> deadline_denied
    with pytest.raises(ScannerControllerError) as exc_info:
        controller.attest_scan(
            supervisor_epoch=EPOCH_1,
            grant=grant_b,
            scan_key=SCAN_KEY_A,
            source_reader=lambda: raw,
            scan_runner=lambda inv_id: _make_clean_verdict(inv_id, raw),
            now_before=ISSUED_AT + timedelta(seconds=12),
            now_before_monotonic_ns=ISSUED_MONOTONIC_NS + 9 * SECOND_NS,
            now_after=ISSUED_AT + timedelta(seconds=13),
            now_after_monotonic_ns=ISSUED_MONOTONIC_NS + 13 * SECOND_NS,
        )
    _assert_private_error(exc_info.value, "deadline_denied")

    # Watermarks must NOT have been advanced by the failed calls above (still at t+10s),
    # and grant_b must NOT have been consumed; so t+10s succeeds now!
    assert controller.is_dispatch_consumed(DISPATCH_ID_B) is False
    result_b = controller.attest_scan(
        supervisor_epoch=EPOCH_1,
        grant=grant_b,
        scan_key=SCAN_KEY_A,
        source_reader=lambda: raw,
        scan_runner=lambda inv_id: _make_clean_verdict(inv_id, raw),
        now_before=ISSUED_AT + timedelta(seconds=10),
        now_before_monotonic_ns=ISSUED_MONOTONIC_NS + 10 * SECOND_NS,
        now_after=ISSUED_AT + timedelta(seconds=11),
        now_after_monotonic_ns=ISSUED_MONOTONIC_NS + 11 * SECOND_NS,
    )
    assert result_b.dispatch_id == DISPATCH_ID_B


# ---------------------------------------------------------------------------
# 9. Epoch, exact-type, key-length, and callable checks
# ---------------------------------------------------------------------------


def test_epoch_mismatch_and_invalid_arguments() -> None:
    raw = _clean_pdf_bytes()
    grant_e1 = _make_grant(raw, supervisor_epoch=EPOCH_1)
    grant_e2 = _make_grant(raw, supervisor_epoch=EPOCH_2)
    controller = ScannerController(supervisor_epoch=EPOCH_1)

    # Controller constructor rejects invalid epochs
    for bad_epoch in (0, -1, True, False, _IntSub(1), "1", None):
        with pytest.raises(ScannerControllerError) as exc_info:
            ScannerController(supervisor_epoch=bad_epoch)  # type: ignore[arg-type]
        _assert_private_error(exc_info.value, "invalid_argument")

    # Wrong supervisor_epoch argument
    with pytest.raises(ScannerControllerError) as exc_info:
        controller.attest_scan(
            supervisor_epoch=EPOCH_2,
            grant=grant_e2,
            scan_key=SCAN_KEY_A,
            source_reader=lambda: raw,
            scan_runner=lambda inv_id: _make_clean_verdict(inv_id, raw),
            now_before=ISSUED_AT + timedelta(seconds=1),
            now_before_monotonic_ns=ISSUED_MONOTONIC_NS + 1 * SECOND_NS,
            now_after=ISSUED_AT + timedelta(seconds=2),
            now_after_monotonic_ns=ISSUED_MONOTONIC_NS + 2 * SECOND_NS,
        )
    _assert_private_error(exc_info.value, "epoch_mismatch")

    # Matching call epoch but grant has mismatched epoch
    with pytest.raises(ScannerControllerError) as exc_info:
        controller.attest_scan(
            supervisor_epoch=EPOCH_1,
            grant=grant_e2,
            scan_key=SCAN_KEY_A,
            source_reader=lambda: raw,
            scan_runner=lambda inv_id: _make_clean_verdict(inv_id, raw),
            now_before=ISSUED_AT + timedelta(seconds=1),
            now_before_monotonic_ns=ISSUED_MONOTONIC_NS + 1 * SECOND_NS,
            now_after=ISSUED_AT + timedelta(seconds=2),
            now_after_monotonic_ns=ISSUED_MONOTONIC_NS + 2 * SECOND_NS,
        )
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
            controller.attest_scan(
                supervisor_epoch=EPOCH_1,
                grant=grant_e1,
                scan_key=bad_key,  # type: ignore[arg-type]
                source_reader=lambda: raw,
                scan_runner=lambda inv_id: _make_clean_verdict(inv_id, raw),
                now_before=ISSUED_AT + timedelta(seconds=1),
                now_before_monotonic_ns=ISSUED_MONOTONIC_NS + 1 * SECOND_NS,
                now_after=ISSUED_AT + timedelta(seconds=1),
                now_after_monotonic_ns=ISSUED_MONOTONIC_NS + 1 * SECOND_NS,
            )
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
        controller.attest_scan(
            supervisor_epoch=EPOCH_1,
            grant=sub_grant,
            scan_key=SCAN_KEY_A,
            source_reader=lambda: raw,
            scan_runner=lambda inv_id: _make_clean_verdict(inv_id, raw),
            now_before=ISSUED_AT + timedelta(seconds=1),
            now_before_monotonic_ns=ISSUED_MONOTONIC_NS + 1 * SECOND_NS,
            now_after=ISSUED_AT + timedelta(seconds=2),
            now_after_monotonic_ns=ISSUED_MONOTONIC_NS + 2 * SECOND_NS,
        )
    _assert_private_error(exc_info.value, "invalid_argument")

    # Non-callable reader / runner
    with pytest.raises(ScannerControllerError) as exc_info:
        controller.attest_scan(
            supervisor_epoch=EPOCH_1,
            grant=grant_e1,
            scan_key=SCAN_KEY_A,
            source_reader=None,  # type: ignore[arg-type]
            scan_runner=lambda inv_id: _make_clean_verdict(inv_id, raw),
            now_before=ISSUED_AT + timedelta(seconds=1),
            now_before_monotonic_ns=ISSUED_MONOTONIC_NS + 1 * SECOND_NS,
            now_after=ISSUED_AT + timedelta(seconds=2),
            now_after_monotonic_ns=ISSUED_MONOTONIC_NS + 2 * SECOND_NS,
        )
    _assert_private_error(exc_info.value, "invalid_argument")

    with pytest.raises(ScannerControllerError) as exc_info:
        controller.attest_scan(
            supervisor_epoch=EPOCH_1,
            grant=grant_e1,
            scan_key=SCAN_KEY_A,
            source_reader=lambda: raw,
            scan_runner="not-callable",  # type: ignore[arg-type]
            now_before=ISSUED_AT + timedelta(seconds=1),
            now_before_monotonic_ns=ISSUED_MONOTONIC_NS + 1 * SECOND_NS,
            now_after=ISSUED_AT + timedelta(seconds=2),
            now_after_monotonic_ns=ISSUED_MONOTONIC_NS + 2 * SECOND_NS,
        )
    _assert_private_error(exc_info.value, "invalid_argument")

    # bool / subclass for monotonic_ns -> rejected by clock validation as deadline_denied
    for bad_ns in (True, _IntSub(ISSUED_MONOTONIC_NS + SECOND_NS)):
        with pytest.raises(ScannerControllerError) as exc_info:
            controller.attest_scan(
                supervisor_epoch=EPOCH_1,
                grant=grant_e1,
                scan_key=SCAN_KEY_A,
                source_reader=lambda: raw,
                scan_runner=lambda inv_id: _make_clean_verdict(inv_id, raw),
                now_before=ISSUED_AT + timedelta(seconds=1),
                now_before_monotonic_ns=bad_ns,  # type: ignore[arg-type]
                now_after=ISSUED_AT + timedelta(seconds=2),
                now_after_monotonic_ns=ISSUED_MONOTONIC_NS + 2 * SECOND_NS,
            )
        _assert_private_error(exc_info.value, "deadline_denied")


# ---------------------------------------------------------------------------
# 10. Concurrency: two threads racing attest_scan for the same dispatch_id
# ---------------------------------------------------------------------------


def test_concurrent_attest_scan_same_dispatch_at_most_one_succeeds() -> None:
    raw = _clean_pdf_bytes()
    grant = _make_grant(raw, dispatch_id=DISPATCH_ID_C)
    controller = ScannerController(supervisor_epoch=EPOCH_1)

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

    def runner(inv_id: str) -> ScannerVerdict:
        nonlocal runner_calls
        runner_calls += 1
        return _make_clean_verdict(inv_id, raw)

    def worker() -> None:
        barrier.wait(timeout=5.0)
        try:
            res = controller.attest_scan(
                supervisor_epoch=EPOCH_1,
                grant=grant,
                scan_key=SCAN_KEY_A,
                source_reader=reader,
                scan_runner=runner,
                now_before=ISSUED_AT + timedelta(seconds=1),
                now_before_monotonic_ns=ISSUED_MONOTONIC_NS + 1 * SECOND_NS,
                now_after=ISSUED_AT + timedelta(seconds=1),
                now_after_monotonic_ns=ISSUED_MONOTONIC_NS + 1 * SECOND_NS,
            )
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
