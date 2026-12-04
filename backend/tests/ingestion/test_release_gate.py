"""Adversarial unit tests for the once-only release gate and invalidation fence."""

from datetime import datetime, timedelta, timezone
import hashlib
import threading
import time
import traceback

import pytest

from workers.parser.digital_pdf import PARSER_ID
from workers.parser.dispatch_deadline import DispatchDeadline
from workers.parser.release_gate import (
    ReleaseGate,
    ReleaseGateError,
    ReleaseReceipt,
    ScanAttestation,
    SourceIdentity,
)


ISSUED_AT = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
ISSUED_MONOTONIC_NS = 5_000_000_000
SECOND_NS = 1_000_000_000

SCANNER_ID = "authored-release-scanner.v1"
PDF_A = b"%PDF-1.4\nauthored-release-gate-fixture-alpha"
PDF_B = b"%PDF-1.4\nauthored-release-gate-fixture-beta-extra"

DISPATCH_A = "11111111-1111-4111-8111-111111111111"
DISPATCH_B = "22222222-2222-4222-8222-222222222222"
DISPATCH_C = "33333333-3333-4333-8333-333333333333"
DISPATCH_D = "44444444-4444-4444-8444-444444444444"
DISPATCH_E = "55555555-5555-4555-8555-555555555555"

OBJECT_A = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
OBJECT_B = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
OBJECT_C = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"

SCOPE_A = "a" * 64
SCOPE_B = "b" * 64
SCOPE_C = "c" * 64

OWNER_A = "owner-alpha"
OWNER_B = "owner-beta"


class EvilStr(str):
    """Subclass of str to verify exact-type enforcement."""


class EvilInt(int):
    """Subclass of int to verify exact-type enforcement."""


class EvilDeadline(DispatchDeadline):
    """Subclass of DispatchDeadline to verify exact-type enforcement."""


def wall(seconds: int) -> datetime:
    return ISSUED_AT + timedelta(seconds=seconds)


def monotonic(seconds: int) -> int:
    return ISSUED_MONOTONIC_NS + seconds * SECOND_NS


def issue(*, cutoff: datetime | None = None, at: datetime = ISSUED_AT, tick: int = ISSUED_MONOTONIC_NS) -> DispatchDeadline:
    return DispatchDeadline.issue(
        issued_at=at,
        issued_monotonic_ns=tick,
        authority_cutoff=wall(120) if cutoff is None else cutoff,
    )


def make_expected(
    data: bytes = PDF_A,
    *,
    dispatch_id: str = DISPATCH_A,
    object_id: str = OBJECT_A,
    scope_digest: str = SCOPE_A,
    generation: int = 1,
    parser_id: str = PARSER_ID,
    media_type: str = "application/pdf",
    byte_count: int | None = None,
    source_sha256: str | None = None,
) -> dict[str, object]:
    return {
        "object_id": object_id,
        "source_sha256": hashlib.sha256(data).hexdigest() if source_sha256 is None else source_sha256,
        "generation": generation,
        "dispatch_id": dispatch_id,
        "parser_id": parser_id,
        "media_type": media_type,
        "byte_count": len(data) if byte_count is None else byte_count,
        "scope_digest": scope_digest,
    }


def make_source_identity(
    expected: dict[str, object],
    *,
    device: int = 101,
    inode: int = 202,
    byte_count: int | None = None,
    sha256: str | None = None,
) -> SourceIdentity:
    return SourceIdentity(
        device=device,
        inode=inode,
        byte_count=expected["byte_count"] if byte_count is None else byte_count,
        sha256=expected["source_sha256"] if sha256 is None else sha256,
    )


def make_attestation(
    expected: dict[str, object],
    source_identity: SourceIdentity,
    *,
    dispatch_id: str | None = None,
    scanner_id: str = SCANNER_ID,
    scan_expires_at: datetime | None = None,
    status: str = "clean",
) -> ScanAttestation:
    return ScanAttestation(
        dispatch_id=expected["dispatch_id"] if dispatch_id is None else dispatch_id,
        scanner_id=scanner_id,
        expected=expected,
        source_identity=source_identity,
        scan_expires_at=wall(30) if scan_expires_at is None else scan_expires_at,
        status=status,
    )


def register(
    gate: ReleaseGate,
    *,
    epoch: int = 1,
    owner_id: str = OWNER_A,
    expected: dict[str, object] | None = None,
    source_identity: SourceIdentity | None = None,
    deadline: DispatchDeadline | None = None,
    job_expires_at: datetime | None = None,
    now: datetime = ISSUED_AT,
    now_monotonic_ns: int = ISSUED_MONOTONIC_NS,
) -> tuple[dict[str, object], SourceIdentity, DispatchDeadline]:
    exp = make_expected() if expected is None else expected
    src = make_source_identity(exp) if source_identity is None else source_identity
    dl = issue() if deadline is None else deadline
    gate.register_dispatch(
        supervisor_epoch=epoch,
        owner_id=owner_id,
        expected=exp,
        source_identity=src,
        deadline=dl,
        job_expires_at=wall(60) if job_expires_at is None else job_expires_at,
        now=now,
        now_monotonic_ns=now_monotonic_ns,
    )
    return exp, src, dl


def reject(code: str, operation, *args, **kwargs) -> ReleaseGateError:
    with pytest.raises(ReleaseGateError) as caught:
        operation(*args, **kwargs)
    err = caught.value
    assert err.code == code
    assert str(err) == code
    return err


def reject_any(codes: set[str], operation, *args, **kwargs) -> ReleaseGateError:
    with pytest.raises(ReleaseGateError) as caught:
        operation(*args, **kwargs)
    err = caught.value
    assert err.code in codes
    assert str(err) == err.code
    return err


def assert_private(err: ReleaseGateError, code: str, *sentinels: str) -> None:
    assert err.code == code
    assert str(err) == code
    assert err.__cause__ is None
    formatted = "".join(traceback.format_exception(err))
    for sentinel in sentinels:
        assert sentinel not in str(err)
        assert sentinel not in repr(err)
        assert sentinel not in formatted


# ---------------------------------------------------------------------------
# 1. Happy path & frozen value types
# ---------------------------------------------------------------------------


def test_happy_path_full_lifecycle():
    gate = ReleaseGate(supervisor_epoch=1)
    assert gate.is_reconciliation_required() is False

    expected, src, _ = register(gate)
    assert gate.is_invalidated(DISPATCH_A) is False
    assert gate.has_pending_teardown(DISPATCH_A) is False

    auth_calls = 0
    scanner_transfers = 0

    def auth_ok() -> bool:
        nonlocal auth_calls
        auth_calls += 1
        return True

    def scanner_transfer() -> bool:
        nonlocal scanner_transfers
        scanner_transfers += 1
        return True

    scanner_receipt = gate.release_stage(
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src,
        now=wall(1),
        now_monotonic_ns=monotonic(1),
        authority_check=auth_ok,
        transfer=scanner_transfer,
    )
    assert type(scanner_receipt) is ReleaseReceipt
    assert scanner_receipt.dispatch_id == DISPATCH_A
    assert scanner_receipt.stage == "scanner"
    assert scanner_receipt.owner_id == OWNER_A
    assert scanner_receipt.supervisor_epoch == 1
    assert scanner_receipt.remaining_ns == 59 * SECOND_NS
    assert scanner_receipt.source_identity == src
    assert auth_calls == 1
    assert scanner_transfers == 1

    attestation = make_attestation(expected, src, scan_expires_at=wall(25))
    gate.record_clean_scan(
        supervisor_epoch=1,
        attestation=attestation,
        now=wall(2),
        now_monotonic_ns=monotonic(2),
    )

    parser_transfers = 0

    def parser_transfer() -> bool:
        nonlocal parser_transfers
        parser_transfers += 1
        return True

    parser_receipt = gate.release_stage(
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="parser",
        source_identity=src,
        now=wall(3),
        now_monotonic_ns=monotonic(3),
        authority_check=auth_ok,
        transfer=parser_transfer,
    )
    assert type(parser_receipt) is ReleaseReceipt
    assert parser_receipt.dispatch_id == DISPATCH_A
    assert parser_receipt.stage == "parser"
    assert parser_receipt.owner_id == OWNER_A
    assert parser_receipt.supervisor_epoch == 1
    assert parser_receipt.remaining_ns == 22 * SECOND_NS
    assert parser_receipt.source_identity == src
    assert auth_calls == 2
    assert parser_transfers == 1

    gate.confirm_teardown(supervisor_epoch=1, dispatch_id=DISPATCH_A)
    assert gate.has_pending_teardown(DISPATCH_A) is False
    assert gate.is_invalidated(DISPATCH_A) is False

    with pytest.raises(AttributeError):
        scanner_receipt.stage = "parser"  # type: ignore[misc]
    with pytest.raises(AttributeError):
        src.device = 999  # type: ignore[misc]
    with pytest.raises(AttributeError):
        attestation.status = "dirty"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# 2. Once-only claims & failed transfer semantics
# ---------------------------------------------------------------------------


def test_second_scanner_release_denied_stage_already_claimed():
    gate = ReleaseGate(supervisor_epoch=1)
    _, src, _ = register(gate)
    transfers = 0

    def do_transfer() -> bool:
        nonlocal transfers
        transfers += 1
        return True

    gate.release_stage(
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src,
        now=wall(1),
        now_monotonic_ns=monotonic(1),
        authority_check=lambda: True,
        transfer=do_transfer,
    )
    assert transfers == 1

    reject(
        "stage_already_claimed",
        gate.release_stage,
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src,
        now=wall(2),
        now_monotonic_ns=monotonic(2),
        authority_check=lambda: True,
        transfer=do_transfer,
    )
    assert transfers == 1

    gate.confirm_teardown(supervisor_epoch=1, dispatch_id=DISPATCH_A)
    reject(
        "stage_already_claimed",
        gate.release_stage,
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src,
        now=wall(3),
        now_monotonic_ns=monotonic(3),
        authority_check=lambda: True,
        transfer=do_transfer,
    )
    assert transfers == 1


def test_second_parser_release_denied_stage_already_claimed():
    gate = ReleaseGate(supervisor_epoch=1)
    expected, src, _ = register(gate)
    transfers = 0

    def do_transfer() -> bool:
        nonlocal transfers
        transfers += 1
        return True

    gate.release_stage(
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src,
        now=wall(1),
        now_monotonic_ns=monotonic(1),
        authority_check=lambda: True,
        transfer=do_transfer,
    )
    gate.record_clean_scan(
        supervisor_epoch=1,
        attestation=make_attestation(expected, src),
        now=wall(2),
        now_monotonic_ns=monotonic(2),
    )
    gate.release_stage(
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="parser",
        source_identity=src,
        now=wall(3),
        now_monotonic_ns=monotonic(3),
        authority_check=lambda: True,
        transfer=do_transfer,
    )
    assert transfers == 2

    reject(
        "stage_already_claimed",
        gate.release_stage,
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="parser",
        source_identity=src,
        now=wall(4),
        now_monotonic_ns=monotonic(4),
        authority_check=lambda: True,
        transfer=do_transfer,
    )
    assert transfers == 2


@pytest.mark.parametrize(
    "bad_transfer",
    [
        pytest.param(lambda: False, id="returns-false"),
        pytest.param(lambda: 1, id="returns-truthy-int"),
        pytest.param(lambda: None, id="returns-none"),
        pytest.param(
            lambda: (_ for _ in ()).throw(RuntimeError("sensitive-transfer-boom")),
            id="raises-runtime-error",
        ),
    ],
)
def test_failed_scanner_transfer_burns_claim_invalidates_and_requires_teardown(bad_transfer):
    gate = ReleaseGate(supervisor_epoch=1)
    _, src, _ = register(gate)

    err = reject(
        "transfer_failed",
        gate.release_stage,
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src,
        now=wall(1),
        now_monotonic_ns=monotonic(1),
        authority_check=lambda: True,
        transfer=bad_transfer,
    )
    assert_private(err, "transfer_failed", "sensitive-transfer-boom")
    assert gate.is_invalidated(DISPATCH_A) is True
    assert gate.has_pending_teardown(DISPATCH_A) is True

    retry_transfers = 0

    def retry_transfer() -> bool:
        nonlocal retry_transfers
        retry_transfers += 1
        return True

    reject_any(
        {"dispatch_invalidated", "teardown_pending", "stage_already_claimed"},
        gate.release_stage,
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src,
        now=wall(2),
        now_monotonic_ns=monotonic(2),
        authority_check=lambda: True,
        transfer=retry_transfer,
    )
    assert retry_transfers == 0

    gate.confirm_teardown(supervisor_epoch=1, dispatch_id=DISPATCH_A)
    assert gate.has_pending_teardown(DISPATCH_A) is False
    assert gate.is_invalidated(DISPATCH_A) is True

    reject_any(
        {"dispatch_invalidated", "stage_already_claimed"},
        gate.release_stage,
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src,
        now=wall(3),
        now_monotonic_ns=monotonic(3),
        authority_check=lambda: True,
        transfer=retry_transfer,
    )
    assert retry_transfers == 0


def test_failed_parser_transfer_burns_claim_invalidates_and_requires_teardown():
    gate = ReleaseGate(supervisor_epoch=1)
    expected, src, _ = register(gate)
    gate.release_stage(
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src,
        now=wall(1),
        now_monotonic_ns=monotonic(1),
        authority_check=lambda: True,
        transfer=lambda: True,
    )
    gate.record_clean_scan(
        supervisor_epoch=1,
        attestation=make_attestation(expected, src),
        now=wall(2),
        now_monotonic_ns=monotonic(2),
    )

    reject(
        "transfer_failed",
        gate.release_stage,
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="parser",
        source_identity=src,
        now=wall(3),
        now_monotonic_ns=monotonic(3),
        authority_check=lambda: True,
        transfer=lambda: False,
    )
    assert gate.is_invalidated(DISPATCH_A) is True
    assert gate.has_pending_teardown(DISPATCH_A) is True

    gate.confirm_teardown(supervisor_epoch=1, dispatch_id=DISPATCH_A)
    assert gate.has_pending_teardown(DISPATCH_A) is False
    assert gate.is_invalidated(DISPATCH_A) is True

    called = False

    def should_not_run() -> bool:
        nonlocal called
        called = True
        return True

    reject_any(
        {"dispatch_invalidated", "stage_already_claimed"},
        gate.release_stage,
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="parser",
        source_identity=src,
        now=wall(4),
        now_monotonic_ns=monotonic(4),
        authority_check=lambda: True,
        transfer=should_not_run,
    )
    assert called is False


# ---------------------------------------------------------------------------
# 3. Scan-before-parse & exact binding
# ---------------------------------------------------------------------------


def test_parser_release_before_clean_scan_denied():
    gate = ReleaseGate(supervisor_epoch=1)
    _, src, _ = register(gate)
    transfers = 0

    def count_transfer() -> bool:
        nonlocal transfers
        transfers += 1
        return True

    # Before scanner release at all
    reject(
        "scan_clearance_required",
        gate.release_stage,
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="parser",
        source_identity=src,
        now=wall(1),
        now_monotonic_ns=monotonic(1),
        authority_check=lambda: True,
        transfer=count_transfer,
    )
    assert transfers == 0

    # After scanner release, still before record_clean_scan
    gate.release_stage(
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src,
        now=wall(2),
        now_monotonic_ns=monotonic(2),
        authority_check=lambda: True,
        transfer=count_transfer,
    )
    assert transfers == 1

    reject(
        "scan_clearance_required",
        gate.release_stage,
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="parser",
        source_identity=src,
        now=wall(3),
        now_monotonic_ns=monotonic(3),
        authority_check=lambda: True,
        transfer=count_transfer,
    )
    assert transfers == 1


def test_record_clean_scan_before_scanner_release_denied():
    gate = ReleaseGate(supervisor_epoch=1)
    expected, src, _ = register(gate)
    attestation = make_attestation(expected, src)

    with pytest.raises(ReleaseGateError) as caught:
        gate.record_clean_scan(
            supervisor_epoch=1,
            attestation=attestation,
            now=wall(1),
            now_monotonic_ns=monotonic(1),
        )
    assert caught.value.code == str(caught.value)

    # Parser release must still be denied because clean scan was not recorded.
    reject(
        "scan_clearance_required",
        gate.release_stage,
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="parser",
        source_identity=src,
        now=wall(2),
        now_monotonic_ns=monotonic(2),
        authority_check=lambda: True,
        transfer=lambda: True,
    )


@pytest.mark.parametrize(
    "bad_status",
    ["infected", "malicious", "pending", "CLEAN", "clean ", "", None, True, 1],
)
def test_scan_attestation_rejects_non_clean_status(bad_status):
    expected = make_expected()
    src = make_source_identity(expected)
    reject(
        "invalid_argument",
        ScanAttestation,
        dispatch_id=DISPATCH_A,
        scanner_id=SCANNER_ID,
        expected=expected,
        source_identity=src,
        scan_expires_at=wall(30),
        status=bad_status,
    )


@pytest.mark.parametrize(
    "kwargs",
    [
        pytest.param({"scanner_id": ""}, id="empty-scanner-id"),
        pytest.param({"scanner_id": "bad scanner id"}, id="space-in-scanner-id"),
        pytest.param({"scanner_id": "a" * 97}, id="scanner-id-too-long"),
        pytest.param({"scan_expires_at": datetime(2026, 12, 1, 10, 5)}, id="naive-scan-expiry"),
        pytest.param(
            {"scan_expires_at": datetime(2026, 12, 1, 10, 5, tzinfo=timezone(timedelta(hours=2)))},
            id="non-utc-scan-expiry",
        ),
        pytest.param(
            {"scan_expires_at": datetime(2026, 12, 1, 10, 5, tzinfo=timezone.utc, fold=1)},
            id="fold-1-scan-expiry",
        ),
        pytest.param({"source_identity": "not-a-source-identity"}, id="bad-source-identity"),
        pytest.param({"expected": {"only": "one"}}, id="bad-expected"),
    ],
)
def test_scan_attestation_rejects_malformed_fields(kwargs):
    expected = make_expected()
    src = make_source_identity(expected)
    base = {
        "dispatch_id": DISPATCH_A,
        "scanner_id": SCANNER_ID,
        "expected": expected,
        "source_identity": src,
        "scan_expires_at": wall(30),
        "status": "clean",
    }
    base.update(kwargs)
    reject("invalid_argument", ScanAttestation, **base)


def test_record_clean_scan_rejects_mismatched_dispatch_id():
    gate = ReleaseGate(supervisor_epoch=1)
    expected_a, src_a, _ = register(gate, expected=make_expected(dispatch_id=DISPATCH_A))
    gate.release_stage(
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src_a,
        now=wall(1),
        now_monotonic_ns=monotonic(1),
        authority_check=lambda: True,
        transfer=lambda: True,
    )

    # Attestation targets DISPATCH_A but expected carries DISPATCH_B.
    expected_wrong_dispatch = make_expected(dispatch_id=DISPATCH_B)

    def build_and_record():
        att = make_attestation(expected_wrong_dispatch, src_a, dispatch_id=DISPATCH_A)
        gate.record_clean_scan(
            supervisor_epoch=1,
            attestation=att,
            now=wall(2),
            now_monotonic_ns=monotonic(2),
        )

    reject_any({"invalid_argument", "scan_binding_mismatch"}, build_and_record)

    # Attestation for an unregistered dispatch ID fails closed.
    att_unknown = make_attestation(expected_wrong_dispatch, src_a, dispatch_id=DISPATCH_B)
    reject(
        "unknown_dispatch",
        gate.record_clean_scan,
        supervisor_epoch=1,
        attestation=att_unknown,
        now=wall(2),
        now_monotonic_ns=monotonic(2),
    )


@pytest.mark.parametrize(
    "field,value",
    [
        pytest.param("object_id", OBJECT_B, id="object_id"),
        pytest.param("source_sha256", hashlib.sha256(PDF_B).hexdigest(), id="source_sha256"),
        pytest.param("parser_id", "other-parser-v1", id="parser_id"),
        pytest.param("generation", 2, id="generation"),
        pytest.param("byte_count", len(PDF_B), id="byte_count"),
        pytest.param("scope_digest", SCOPE_B, id="scope_digest"),
    ],
)
def test_record_clean_scan_rejects_mismatched_expected_fields(field, value):
    gate = ReleaseGate(supervisor_epoch=1)
    expected, src, _ = register(gate)
    gate.release_stage(
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src,
        now=wall(1),
        now_monotonic_ns=monotonic(1),
        authority_check=lambda: True,
        transfer=lambda: True,
    )

    mismatched_expected = dict(expected)
    mismatched_expected[field] = value
    mismatched_src = make_source_identity(mismatched_expected)
    att = make_attestation(mismatched_expected, mismatched_src, dispatch_id=DISPATCH_A)

    reject(
        "scan_binding_mismatch",
        gate.record_clean_scan,
        supervisor_epoch=1,
        attestation=att,
        now=wall(2),
        now_monotonic_ns=monotonic(2),
    )


@pytest.mark.parametrize(
    "field,value",
    [
        pytest.param("parser_id", "invalid parser token", id="parser_id"),
        pytest.param("media_type", "text/plain", id="media_type"),
    ],
)
def test_scan_attestation_rejects_disallowed_parser_or_media_type(field, value):
    expected = make_expected()
    src = make_source_identity(expected)
    expected[field] = value
    reject("invalid_argument", make_attestation, expected, src)


@pytest.mark.parametrize(
    "src_override",
    [
        pytest.param({"device": 999}, id="device"),
        pytest.param({"inode": 999}, id="inode"),
        pytest.param({"byte_count": len(PDF_B)}, id="byte_count"),
        pytest.param({"sha256": hashlib.sha256(PDF_B).hexdigest()}, id="sha256"),
    ],
)
def test_record_clean_scan_rejects_mismatched_source_identity(src_override):
    gate = ReleaseGate(supervisor_epoch=1)
    expected, src, _ = register(gate)
    gate.release_stage(
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src,
        now=wall(1),
        now_monotonic_ns=monotonic(1),
        authority_check=lambda: True,
        transfer=lambda: True,
    )

    bad_src = make_source_identity(expected, **src_override)

    def build_and_record():
        att = make_attestation(expected, bad_src)
        gate.record_clean_scan(
            supervisor_epoch=1,
            attestation=att,
            now=wall(2),
            now_monotonic_ns=monotonic(2),
        )

    if "device" in src_override or "inode" in src_override:
        reject("scan_binding_mismatch", build_and_record)
    else:
        reject_any({"scan_binding_mismatch", "invalid_argument"}, build_and_record)


def test_second_record_clean_scan_denied_cannot_swap_attestation():
    gate = ReleaseGate(supervisor_epoch=1)
    expected, src, _ = register(gate)
    gate.release_stage(
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src,
        now=wall(1),
        now_monotonic_ns=monotonic(1),
        authority_check=lambda: True,
        transfer=lambda: True,
    )

    first_att = make_attestation(expected, src, scan_expires_at=wall(20))
    gate.record_clean_scan(
        supervisor_epoch=1,
        attestation=first_att,
        now=wall(2),
        now_monotonic_ns=monotonic(2),
    )

    # Attempt to swap in a longer-lived attestation or different scanner ID.
    swapped_att = make_attestation(
        expected,
        src,
        scanner_id="alternate-scanner.v2",
        scan_expires_at=wall(55),
    )
    with pytest.raises(ReleaseGateError) as caught:
        gate.record_clean_scan(
            supervisor_epoch=1,
            attestation=swapped_att,
            now=wall(3),
            now_monotonic_ns=monotonic(3),
        )
    assert caught.value.code == str(caught.value)

    # Original scan_expires_at (wall(20)) must remain enforced at parser release.
    receipt = gate.release_stage(
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="parser",
        source_identity=src,
        now=wall(4),
        now_monotonic_ns=monotonic(4),
        authority_check=lambda: True,
        transfer=lambda: True,
    )
    assert receipt.remaining_ns == 16 * SECOND_NS


def test_source_identity_mismatch_at_register_and_release():
    gate = ReleaseGate(supervisor_epoch=1)
    expected = make_expected()
    wrong_bytes_src = make_source_identity(expected, byte_count=len(PDF_B))
    wrong_hash_src = make_source_identity(expected, sha256=hashlib.sha256(PDF_B).hexdigest())

    reject(
        "source_identity_mismatch",
        register,
        gate,
        expected=expected,
        source_identity=wrong_bytes_src,
    )
    reject(
        "source_identity_mismatch",
        register,
        gate,
        expected=expected,
        source_identity=wrong_hash_src,
    )

    _, src, _ = register(gate, expected=expected)
    transfers = 0

    def count_transfer() -> bool:
        nonlocal transfers
        transfers += 1
        return True

    for override in (
        {"device": 999},
        {"inode": 999},
        {"byte_count": len(PDF_B)},
        {"sha256": hashlib.sha256(PDF_B).hexdigest()},
    ):
        reject(
            "source_identity_mismatch",
            gate.release_stage,
            supervisor_epoch=1,
            owner_id=OWNER_A,
            dispatch_id=DISPATCH_A,
            stage="scanner",
            source_identity=make_source_identity(expected, **override),
            now=wall(1),
            now_monotonic_ns=monotonic(1),
            authority_check=lambda: True,
            transfer=count_transfer,
        )
    assert transfers == 0


def test_duplicate_and_unknown_dispatch_rejected():
    gate = ReleaseGate(supervisor_epoch=1)
    expected, src, _ = register(gate)

    reject("duplicate_dispatch", register, gate, expected=expected, source_identity=src)

    reject(
        "unknown_dispatch",
        gate.release_stage,
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_B,
        stage="scanner",
        source_identity=src,
        now=wall(1),
        now_monotonic_ns=monotonic(1),
        authority_check=lambda: True,
        transfer=lambda: True,
    )
    reject(
        "unknown_dispatch",
        gate.confirm_teardown,
        supervisor_epoch=1,
        dispatch_id=DISPATCH_B,
    )


# ---------------------------------------------------------------------------
# 4. Irreversible invalidation & teardown obligations
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "selector_kwargs,expected_invalidated,expected_surviving",
    [
        pytest.param({"dispatch_id": DISPATCH_A}, (DISPATCH_A,), (DISPATCH_B, DISPATCH_C), id="by-dispatch-id"),
        pytest.param({"object_id": OBJECT_A}, (DISPATCH_A, DISPATCH_B), (DISPATCH_C,), id="by-object-id"),
        pytest.param({"scope_digest": SCOPE_B}, (DISPATCH_B, DISPATCH_C), (DISPATCH_A,), id="by-scope-digest"),
        pytest.param({"owner_id": OWNER_B}, (DISPATCH_C,), (DISPATCH_A, DISPATCH_B), id="by-owner-id"),
    ],
)
def test_invalidate_by_each_selector(selector_kwargs, expected_invalidated, expected_surviving):
    gate = ReleaseGate(supervisor_epoch=1)
    register(
        gate,
        owner_id=OWNER_A,
        expected=make_expected(dispatch_id=DISPATCH_A, object_id=OBJECT_A, scope_digest=SCOPE_A),
    )
    register(
        gate,
        owner_id=OWNER_A,
        expected=make_expected(dispatch_id=DISPATCH_B, object_id=OBJECT_A, scope_digest=SCOPE_B),
    )
    register(
        gate,
        owner_id=OWNER_B,
        expected=make_expected(dispatch_id=DISPATCH_C, object_id=OBJECT_C, scope_digest=SCOPE_B),
    )

    invalidated = gate.invalidate(supervisor_epoch=1, **selector_kwargs)
    assert invalidated == expected_invalidated
    for did in expected_invalidated:
        assert gate.is_invalidated(did) is True
    for did in expected_surviving:
        assert gate.is_invalidated(did) is False


def test_invalidate_requires_at_least_one_non_empty_selector():
    gate = ReleaseGate(supervisor_epoch=1)
    reject("invalid_argument", gate.invalidate, supervisor_epoch=1)
    reject("invalid_argument", gate.invalidate, supervisor_epoch=1, dispatch_id="")
    reject("invalid_argument", gate.invalidate, supervisor_epoch=1, owner_id="")


def test_invalidation_before_release_blocks_transfer_with_zero_invocations():
    gate = ReleaseGate(supervisor_epoch=1)
    _, src, _ = register(gate)

    invalidated = gate.invalidate(supervisor_epoch=1, dispatch_id=DISPATCH_A)
    assert invalidated == (DISPATCH_A,)
    assert gate.is_invalidated(DISPATCH_A) is True
    assert gate.has_pending_teardown(DISPATCH_A) is False

    auth_calls = 0
    transfer_calls = 0

    def auth_cb() -> bool:
        nonlocal auth_calls
        auth_calls += 1
        return True

    def transfer_cb() -> bool:
        nonlocal transfer_calls
        transfer_calls += 1
        return True

    reject(
        "dispatch_invalidated",
        gate.release_stage,
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src,
        now=wall(1),
        now_monotonic_ns=monotonic(1),
        authority_check=auth_cb,
        transfer=transfer_cb,
    )
    assert auth_calls == 0
    assert transfer_calls == 0


def test_invalidation_after_scanner_release_sets_teardown_and_is_irreversible():
    gate = ReleaseGate(supervisor_epoch=1)
    expected, src, _ = register(gate)

    gate.release_stage(
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src,
        now=wall(1),
        now_monotonic_ns=monotonic(1),
        authority_check=lambda: True,
        transfer=lambda: True,
    )
    assert gate.has_pending_teardown(DISPATCH_A) is False

    invalidated = gate.invalidate(supervisor_epoch=1, dispatch_id=DISPATCH_A)
    assert invalidated == (DISPATCH_A,)
    assert gate.is_invalidated(DISPATCH_A) is True
    assert gate.has_pending_teardown(DISPATCH_A) is True

    # Clean scan and parser release are blocked while invalidated/teardown-pending.
    reject_any(
        {"dispatch_invalidated", "teardown_pending"},
        gate.record_clean_scan,
        supervisor_epoch=1,
        attestation=make_attestation(expected, src),
        now=wall(2),
        now_monotonic_ns=monotonic(2),
    )

    gate.confirm_teardown(supervisor_epoch=1, dispatch_id=DISPATCH_A)
    assert gate.has_pending_teardown(DISPATCH_A) is False
    assert gate.is_invalidated(DISPATCH_A) is True

    # Cannot re-register the same dispatch ID (no revival).
    reject("duplicate_dispatch", register, gate, expected=expected, source_identity=src)

    # Cannot release parser even after teardown is confirmed.
    transfer_calls = 0

    def transfer_cb() -> bool:
        nonlocal transfer_calls
        transfer_calls += 1
        return True

    reject(
        "dispatch_invalidated",
        gate.release_stage,
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="parser",
        source_identity=src,
        now=wall(3),
        now_monotonic_ns=monotonic(3),
        authority_check=lambda: True,
        transfer=transfer_cb,
    )
    assert transfer_calls == 0


def test_concurrent_invalidate_and_release_stage_strictly_serialized():
    # Deterministic lock-contention test: release enters authority_check under the
    # coarse lock, signals the invalidator thread, sleeps briefly, then runs transfer.
    # Invalidation MUST block until release finishes and MUST record teardown obligation.
    gate = ReleaseGate(supervisor_epoch=1)
    _, src, _ = register(gate)

    inside_authority = threading.Event()
    invalidation_returned = threading.Event()
    invalidation_saw_transfer_done = False
    transfer_done = False

    def slow_authority() -> bool:
        inside_authority.set()
        time.sleep(0.03)
        return True

    def slow_transfer() -> bool:
        nonlocal transfer_done
        assert not invalidation_returned.is_set()
        time.sleep(0.02)
        transfer_done = True
        return True

    inv_result: list[tuple[str, ...]] = []

    def run_invalidate() -> None:
        nonlocal invalidation_saw_transfer_done
        inside_authority.wait(timeout=2.0)
        res = gate.invalidate(supervisor_epoch=1, dispatch_id=DISPATCH_A)
        invalidation_saw_transfer_done = transfer_done
        inv_result.append(res)
        invalidation_returned.set()

    t_inv = threading.Thread(target=run_invalidate)
    t_inv.start()
    receipt = gate.release_stage(
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src,
        now=wall(1),
        now_monotonic_ns=monotonic(1),
        authority_check=slow_authority,
        transfer=slow_transfer,
    )
    t_inv.join(timeout=2.0)
    assert not t_inv.is_alive()
    assert type(receipt) is ReleaseReceipt
    assert invalidation_saw_transfer_done is True
    assert inv_result == [(DISPATCH_A,)]
    assert gate.is_invalidated(DISPATCH_A) is True
    assert gate.has_pending_teardown(DISPATCH_A) is True

    # Symmetric barrier race across multiple dispatches: either invalidation wins
    # (0 transfers, dispatch_invalidated, no teardown) OR release wins (1 transfer,
    # invalidated + pending teardown). Never both un-fenced.
    for idx in range(12):
        race_gate = ReleaseGate(supervisor_epoch=1)
        did = f"00000000-0000-4000-8000-{idx:012d}"
        _, race_src, _ = register(race_gate, expected=make_expected(dispatch_id=did))
        barrier = threading.Barrier(2)
        outcome: dict[str, object] = {"transfers": 0, "receipt": None, "error": None}

        def racer_release() -> None:
            def auth() -> bool:
                time.sleep(0.002)
                return True

            def xfer() -> bool:
                outcome["transfers"] = int(outcome["transfers"]) + 1
                return True

            barrier.wait(timeout=2.0)
            try:
                outcome["receipt"] = race_gate.release_stage(
                    supervisor_epoch=1,
                    owner_id=OWNER_A,
                    dispatch_id=did,
                    stage="scanner",
                    source_identity=race_src,
                    now=wall(1),
                    now_monotonic_ns=monotonic(1),
                    authority_check=auth,
                    transfer=xfer,
                )
            except ReleaseGateError as exc:
                outcome["error"] = exc.code

        def racer_invalidate() -> None:
            barrier.wait(timeout=2.0)
            race_gate.invalidate(supervisor_epoch=1, dispatch_id=did)

        t1 = threading.Thread(target=racer_release)
        t2 = threading.Thread(target=racer_invalidate)
        t1.start()
        t2.start()
        t1.join(timeout=2.0)
        t2.join(timeout=2.0)
        assert not t1.is_alive() and not t2.is_alive()
        assert race_gate.is_invalidated(did) is True

        if outcome["transfers"] == 0:
            assert outcome["receipt"] is None
            assert outcome["error"] == "dispatch_invalidated"
            assert race_gate.has_pending_teardown(did) is False
        else:
            assert outcome["transfers"] == 1
            assert type(outcome["receipt"]) is ReleaseReceipt
            assert outcome["error"] is None
            assert race_gate.has_pending_teardown(did) is True


# ---------------------------------------------------------------------------
# 5. Uncertain/ambiguous invalidation commit & reconciliation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad_commit_check",
    [
        pytest.param(lambda: False, id="returns-false"),
        pytest.param(lambda: 1, id="returns-truthy-int"),
        pytest.param(
            lambda: (_ for _ in ()).throw(RuntimeError("sensitive-commit-failure")),
            id="raises-runtime-error",
        ),
    ],
)
def test_uncertain_invalidation_commit_fails_closed_globally(bad_commit_check):
    gate = ReleaseGate(supervisor_epoch=1)
    _, src_a, _ = register(gate, expected=make_expected(dispatch_id=DISPATCH_A, object_id=OBJECT_A))
    exp_b, src_b, _ = register(gate, expected=make_expected(dispatch_id=DISPATCH_B, object_id=OBJECT_B))
    exp_d, src_d, _ = register(gate, expected=make_expected(dispatch_id=DISPATCH_D, object_id=OBJECT_C))

    # Release scanner for A and D; leave B registered but unreleased.
    gate.release_stage(
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src_a,
        now=wall(1),
        now_monotonic_ns=monotonic(1),
        authority_check=lambda: True,
        transfer=lambda: True,
    )
    gate.release_stage(
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_D,
        stage="scanner",
        source_identity=src_d,
        now=wall(2),
        now_monotonic_ns=monotonic(2),
        authority_check=lambda: True,
        transfer=lambda: True,
    )

    err = reject(
        "reconciliation_required",
        gate.invalidate,
        supervisor_epoch=1,
        dispatch_id=DISPATCH_A,
        commit_check=bad_commit_check,
    )
    assert_private(err, "reconciliation_required", "sensitive-commit-failure")
    assert gate.is_reconciliation_required() is True
    assert gate.is_invalidated(DISPATCH_A) is True
    assert gate.has_pending_teardown(DISPATCH_A) is True

    # All further operations on unrelated dispatches fail closed.
    reject(
        "reconciliation_required",
        register,
        gate,
        expected=make_expected(dispatch_id=DISPATCH_C),
        now=wall(3),
        now_monotonic_ns=monotonic(3),
    )

    transfer_calls = 0

    def transfer_cb() -> bool:
        nonlocal transfer_calls
        transfer_calls += 1
        return True

    reject(
        "reconciliation_required",
        gate.release_stage,
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_B,
        stage="scanner",
        source_identity=src_b,
        now=wall(3),
        now_monotonic_ns=monotonic(3),
        authority_check=lambda: True,
        transfer=transfer_cb,
    )
    assert transfer_calls == 0

    reject(
        "reconciliation_required",
        gate.record_clean_scan,
        supervisor_epoch=1,
        attestation=make_attestation(exp_d, src_d),
        now=wall(3),
        now_monotonic_ns=monotonic(3),
    )


def test_reconcile_fences_open_dispatches_and_allows_fresh_dispatches():
    gate = ReleaseGate(supervisor_epoch=1)
    _, src_a, _ = register(gate, expected=make_expected(dispatch_id=DISPATCH_A, object_id=OBJECT_A))
    _, _, _ = register(gate, expected=make_expected(dispatch_id=DISPATCH_B, object_id=OBJECT_B))
    _, src_d, _ = register(gate, expected=make_expected(dispatch_id=DISPATCH_D, object_id=OBJECT_C))

    gate.release_stage(
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src_a,
        now=wall(1),
        now_monotonic_ns=monotonic(1),
        authority_check=lambda: True,
        transfer=lambda: True,
    )
    gate.release_stage(
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_D,
        stage="scanner",
        source_identity=src_d,
        now=wall(2),
        now_monotonic_ns=monotonic(2),
        authority_check=lambda: True,
        transfer=lambda: True,
    )

    reject(
        "reconciliation_required",
        gate.invalidate,
        supervisor_epoch=1,
        dispatch_id=DISPATCH_A,
        commit_check=lambda: False,
    )
    assert gate.is_reconciliation_required() is True

    fenced = gate.reconcile(supervisor_epoch=1)
    assert fenced == (DISPATCH_B, DISPATCH_D)
    assert gate.is_reconciliation_required() is False

    # Open dispatches were irreversibly fenced; active stage D got teardown obligation, B did not.
    assert gate.is_invalidated(DISPATCH_A) is True
    assert gate.has_pending_teardown(DISPATCH_A) is True
    assert gate.is_invalidated(DISPATCH_B) is True
    assert gate.has_pending_teardown(DISPATCH_B) is False
    assert gate.is_invalidated(DISPATCH_D) is True
    assert gate.has_pending_teardown(DISPATCH_D) is True

    # Fresh dispatch E works end-to-end after reconciliation.
    exp_e, src_e, _ = register(
        gate,
        expected=make_expected(dispatch_id=DISPATCH_E),
        now=wall(3),
        now_monotonic_ns=monotonic(3),
    )
    scanner_receipt = gate.release_stage(
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_E,
        stage="scanner",
        source_identity=src_e,
        now=wall(4),
        now_monotonic_ns=monotonic(4),
        authority_check=lambda: True,
        transfer=lambda: True,
    )
    assert scanner_receipt.stage == "scanner"
    gate.record_clean_scan(
        supervisor_epoch=1,
        attestation=make_attestation(exp_e, src_e, scan_expires_at=wall(30)),
        now=wall(5),
        now_monotonic_ns=monotonic(5),
    )
    parser_receipt = gate.release_stage(
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_E,
        stage="parser",
        source_identity=src_e,
        now=wall(6),
        now_monotonic_ns=monotonic(6),
        authority_check=lambda: True,
        transfer=lambda: True,
    )
    assert parser_receipt.stage == "parser"


# ---------------------------------------------------------------------------
# 6. Deadline & clock enforcement
# ---------------------------------------------------------------------------


def test_strict_less_than_expiry_at_scanner_and_parser_release_edges():
    # Scanner edge: now == job_expires_at is denied and fences dispatch.
    gate_scan = ReleaseGate(supervisor_epoch=1)
    _, src_a, _ = register(gate_scan, job_expires_at=wall(35))
    transfers = 0

    def xfer() -> bool:
        nonlocal transfers
        transfers += 1
        return True

    reject(
        "deadline_denied",
        gate_scan.release_stage,
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src_a,
        now=wall(35),
        now_monotonic_ns=monotonic(35),
        authority_check=lambda: True,
        transfer=xfer,
    )
    assert transfers == 0
    assert gate_scan.is_invalidated(DISPATCH_A) is True

    # Parser edge: just before scan_expires_at succeeds; equality at scan_expires_at is denied & fences.
    gate_parse_ok = ReleaseGate(supervisor_epoch=1)
    exp_ok, src_ok, _ = register(gate_parse_ok, job_expires_at=wall(35))
    just_before_scan = wall(20) - timedelta(microseconds=1)
    gate_parse_ok.release_stage(
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src_ok,
        now=wall(1),
        now_monotonic_ns=monotonic(1),
        authority_check=lambda: True,
        transfer=lambda: True,
    )
    gate_parse_ok.record_clean_scan(
        supervisor_epoch=1,
        attestation=make_attestation(exp_ok, src_ok, scan_expires_at=wall(20)),
        now=wall(2),
        now_monotonic_ns=monotonic(2),
    )
    receipt = gate_parse_ok.release_stage(
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="parser",
        source_identity=src_ok,
        now=just_before_scan,
        now_monotonic_ns=monotonic(10),
        authority_check=lambda: True,
        transfer=lambda: True,
    )
    assert receipt.remaining_ns == 1_000

    gate_parse_eq = ReleaseGate(supervisor_epoch=1)
    exp_eq, src_eq, _ = register(gate_parse_eq, job_expires_at=wall(35))
    gate_parse_eq.release_stage(
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src_eq,
        now=wall(1),
        now_monotonic_ns=monotonic(1),
        authority_check=lambda: True,
        transfer=lambda: True,
    )
    gate_parse_eq.record_clean_scan(
        supervisor_epoch=1,
        attestation=make_attestation(exp_eq, src_eq, scan_expires_at=wall(20)),
        now=wall(2),
        now_monotonic_ns=monotonic(2),
    )
    parser_transfers = 0

    def parser_xfer() -> bool:
        nonlocal parser_transfers
        parser_transfers += 1
        return True

    reject(
        "deadline_denied",
        gate_parse_eq.release_stage,
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="parser",
        source_identity=src_eq,
        now=wall(20),
        now_monotonic_ns=monotonic(10),
        authority_check=lambda: True,
        transfer=parser_xfer,
    )
    assert parser_transfers == 0
    assert gate_parse_eq.is_invalidated(DISPATCH_A) is True


def test_monotonic_elapsed_budget_exhaustion_denied_even_with_frozen_wall():
    gate = ReleaseGate(supervisor_epoch=1)
    dl = issue(cutoff=wall(20))
    _, src, _ = register(gate, deadline=dl, job_expires_at=wall(20))
    transfers = 0

    def xfer() -> bool:
        nonlocal transfers
        transfers += 1
        return True

    reject(
        "deadline_denied",
        gate.release_stage,
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src,
        now=ISSUED_AT,
        now_monotonic_ns=monotonic(20),
        authority_check=lambda: True,
        transfer=xfer,
    )
    assert transfers == 0
    assert gate.is_invalidated(DISPATCH_A) is True


def test_gate_wide_wall_and_monotonic_clock_rollback_denied():
    gate = ReleaseGate(supervisor_epoch=1)
    _, src_a, _ = register(
        gate,
        expected=make_expected(dispatch_id=DISPATCH_A),
        now=wall(10),
        now_monotonic_ns=monotonic(10),
    )
    _, src_b, _ = register(
        gate,
        expected=make_expected(dispatch_id=DISPATCH_B),
        now=wall(10),
        now_monotonic_ns=monotonic(10),
    )

    # Wall-clock rollback relative to gate's prior accepted sample (wall(10))
    reject(
        "deadline_denied",
        gate.release_stage,
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src_a,
        now=wall(9),
        now_monotonic_ns=monotonic(10),
        authority_check=lambda: True,
        transfer=lambda: True,
    )

    # Monotonic-clock rollback relative to gate's prior accepted sample (monotonic(10))
    reject(
        "deadline_denied",
        gate.release_stage,
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_B,
        stage="scanner",
        source_identity=src_b,
        now=wall(10),
        now_monotonic_ns=monotonic(9),
        authority_check=lambda: True,
        transfer=lambda: True,
    )


def test_non_exact_deadline_subclass_and_non_utc_datetime_rejected():
    gate = ReleaseGate(supervisor_epoch=1)
    sub_dl = EvilDeadline.issue(
        issued_at=ISSUED_AT,
        issued_monotonic_ns=ISSUED_MONOTONIC_NS,
        authority_cutoff=wall(60),
    )
    assert type(sub_dl) is EvilDeadline
    reject_any(
        {"invalid_argument", "deadline_denied"},
        register,
        gate,
        deadline=sub_dl,
    )

    non_utc = datetime(2026, 12, 1, 12, 0, tzinfo=timezone(timedelta(hours=2)))
    naive = datetime(2026, 12, 1, 10, 0)
    for bad_now in (non_utc, naive):
        reject_any(
            {"invalid_argument", "deadline_denied"},
            register,
            gate,
            now=bad_now,
        )
    for bad_job_expiry in (non_utc, naive):
        reject_any(
            {"invalid_argument", "deadline_denied"},
            register,
            gate,
            job_expires_at=bad_job_expiry,
        )


# ---------------------------------------------------------------------------
# 7. Owner & epoch fencing + authority_check
# ---------------------------------------------------------------------------


def test_wrong_supervisor_epoch_denied_across_all_mutating_methods():
    gate = ReleaseGate(supervisor_epoch=7)
    expected, src, _ = register(gate, epoch=7)

    reject("epoch_mismatch", register, gate, epoch=8, expected=make_expected(dispatch_id=DISPATCH_B))
    reject(
        "epoch_mismatch",
        gate.release_stage,
        supervisor_epoch=8,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src,
        now=wall(1),
        now_monotonic_ns=monotonic(1),
        authority_check=lambda: True,
        transfer=lambda: True,
    )
    reject(
        "epoch_mismatch",
        gate.record_clean_scan,
        supervisor_epoch=8,
        attestation=make_attestation(expected, src),
        now=wall(1),
        now_monotonic_ns=monotonic(1),
    )
    reject("epoch_mismatch", gate.invalidate, supervisor_epoch=8, dispatch_id=DISPATCH_A)
    reject("epoch_mismatch", gate.confirm_teardown, supervisor_epoch=8, dispatch_id=DISPATCH_A)
    reject("epoch_mismatch", gate.reconcile, supervisor_epoch=8)


def test_wrong_owner_id_on_release_stage_denied():
    gate = ReleaseGate(supervisor_epoch=1)
    _, src, _ = register(gate, owner_id=OWNER_A)

    auth_calls = 0
    transfer_calls = 0

    def auth_cb() -> bool:
        nonlocal auth_calls
        auth_calls += 1
        return True

    def xfer_cb() -> bool:
        nonlocal transfer_calls
        transfer_calls += 1
        return True

    reject(
        "owner_mismatch",
        gate.release_stage,
        supervisor_epoch=1,
        owner_id=OWNER_B,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src,
        now=wall(1),
        now_monotonic_ns=monotonic(1),
        authority_check=auth_cb,
        transfer=xfer_cb,
    )
    assert auth_calls == 0
    assert transfer_calls == 0


@pytest.mark.parametrize(
    "bad_auth",
    [
        pytest.param(lambda: False, id="returns-false"),
        pytest.param(lambda: 1, id="returns-truthy-int"),
        pytest.param(lambda: None, id="returns-none"),
        pytest.param(
            lambda: (_ for _ in ()).throw(RuntimeError("sensitive-authority-failure")),
            id="raises-runtime-error",
        ),
    ],
)
def test_authority_check_failure_fences_dispatch_with_zero_transfers(bad_auth):
    gate = ReleaseGate(supervisor_epoch=1)
    _, src, _ = register(gate)
    transfers = 0

    def xfer() -> bool:
        nonlocal transfers
        transfers += 1
        return True

    err = reject(
        "authority_denied",
        gate.release_stage,
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src,
        now=wall(1),
        now_monotonic_ns=monotonic(1),
        authority_check=bad_auth,
        transfer=xfer,
    )
    assert_private(err, "authority_denied", "sensitive-authority-failure")
    assert transfers == 0
    assert gate.is_invalidated(DISPATCH_A) is True

    # Subsequent release attempt is blocked as invalidated.
    reject(
        "dispatch_invalidated",
        gate.release_stage,
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src,
        now=wall(2),
        now_monotonic_ns=monotonic(2),
        authority_check=lambda: True,
        transfer=xfer,
    )
    assert transfers == 0


# ---------------------------------------------------------------------------
# 8. Exact-type enforcement, immutability & exception privacy
# ---------------------------------------------------------------------------


def test_bool_rejected_for_int_fields():
    sha = hashlib.sha256(PDF_A).hexdigest()

    reject("invalid_argument", ReleaseGate, supervisor_epoch=True)
    reject("invalid_argument", ReleaseGate, supervisor_epoch=False)
    reject("invalid_argument", ReleaseGate, supervisor_epoch=0)
    reject("invalid_argument", ReleaseGate, supervisor_epoch=-1)

    reject("invalid_argument", SourceIdentity, device=True, inode=1, byte_count=len(PDF_A), sha256=sha)
    reject("invalid_argument", SourceIdentity, device=1, inode=False, byte_count=len(PDF_A), sha256=sha)
    reject("invalid_argument", SourceIdentity, device=1, inode=1, byte_count=True, sha256=sha)
    reject("invalid_argument", SourceIdentity, device=-1, inode=1, byte_count=len(PDF_A), sha256=sha)
    reject("invalid_argument", SourceIdentity, device=1, inode=-1, byte_count=len(PDF_A), sha256=sha)
    reject("invalid_argument", SourceIdentity, device=1, inode=1, byte_count=0, sha256=sha)
    reject("invalid_argument", SourceIdentity, device=1, inode=1, byte_count=8_388_609, sha256=sha)

    gate = ReleaseGate(supervisor_epoch=1)
    reject("invalid_argument", register, gate, epoch=True)
    reject_any({"invalid_argument", "deadline_denied"}, register, gate, now_monotonic_ns=True)


def test_subclassed_str_and_int_and_bad_callbacks_rejected():
    sha = hashlib.sha256(PDF_A).hexdigest()
    expected = make_expected()
    src = make_source_identity(expected)

    reject("invalid_argument", ReleaseGate, supervisor_epoch=EvilInt(1))
    reject("invalid_argument", SourceIdentity, device=EvilInt(1), inode=1, byte_count=len(PDF_A), sha256=sha)
    reject("invalid_argument", SourceIdentity, device=1, inode=EvilInt(1), byte_count=len(PDF_A), sha256=sha)
    reject("invalid_argument", SourceIdentity, device=1, inode=1, byte_count=EvilInt(len(PDF_A)), sha256=sha)
    reject("invalid_argument", SourceIdentity, device=1, inode=1, byte_count=len(PDF_A), sha256=EvilStr(sha))

    reject(
        "invalid_argument",
        ScanAttestation,
        dispatch_id=EvilStr(DISPATCH_A),
        scanner_id=SCANNER_ID,
        expected=expected,
        source_identity=src,
        scan_expires_at=wall(30),
        status="clean",
    )
    reject(
        "invalid_argument",
        ScanAttestation,
        dispatch_id=DISPATCH_A,
        scanner_id=EvilStr(SCANNER_ID),
        expected=expected,
        source_identity=src,
        scan_expires_at=wall(30),
        status="clean",
    )
    reject(
        "invalid_argument",
        ScanAttestation,
        dispatch_id=DISPATCH_A,
        scanner_id=SCANNER_ID,
        expected=expected,
        source_identity=src,
        scan_expires_at=wall(30),
        status=EvilStr("clean"),
    )

    gate = ReleaseGate(supervisor_epoch=1)
    reject("invalid_argument", register, gate, owner_id=EvilStr(OWNER_A))
    register(gate, expected=expected, source_identity=src)

    reject(
        "invalid_argument",
        gate.release_stage,
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage=EvilStr("scanner"),
        source_identity=src,
        now=wall(1),
        now_monotonic_ns=monotonic(1),
        authority_check=lambda: True,
        transfer=lambda: True,
    )
    reject(
        "invalid_argument",
        gate.release_stage,
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="unknown",
        source_identity=src,
        now=wall(1),
        now_monotonic_ns=monotonic(1),
        authority_check=lambda: True,
        transfer=lambda: True,
    )
    reject(
        "invalid_argument",
        gate.release_stage,
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src,
        now=wall(1),
        now_monotonic_ns=monotonic(1),
        authority_check="not-callable",  # type: ignore[arg-type]
        transfer=lambda: True,
    )
    reject(
        "invalid_argument",
        gate.release_stage,
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src,
        now=wall(1),
        now_monotonic_ns=monotonic(1),
        authority_check=lambda: True,
        transfer=123,  # type: ignore[arg-type]
    )
    reject("invalid_argument", gate.invalidate, supervisor_epoch=1, dispatch_id=EvilStr(DISPATCH_A))


def test_scan_attestation_and_gate_expected_immune_to_caller_dict_mutation():
    gate = ReleaseGate(supervisor_epoch=1)
    caller_expected = make_expected()
    src = make_source_identity(caller_expected)

    register(gate, expected=caller_expected, source_identity=src)
    # Mutate caller dict after registration; gate snapshot must stay intact.
    caller_expected["object_id"] = OBJECT_B
    caller_expected["generation"] = 999

    gate.release_stage(
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src,
        now=wall(1),
        now_monotonic_ns=monotonic(1),
        authority_check=lambda: True,
        transfer=lambda: True,
    )

    att_expected = make_expected()
    attestation = make_attestation(att_expected, src)
    # Mutate caller dict after ScanAttestation construction; attestation must stay intact.
    att_expected["object_id"] = OBJECT_C
    att_expected["generation"] = 777

    # Direct mutation on attestation.expected must also fail (MappingProxyType or tuple).
    with pytest.raises(TypeError):
        attestation.expected["generation"] = 888  # type: ignore[index]

    gate.record_clean_scan(
        supervisor_epoch=1,
        attestation=attestation,
        now=wall(2),
        now_monotonic_ns=monotonic(2),
    )


def test_error_messages_never_leak_sensitive_sentinels():
    secret_owner = "SECRET_OWNER_PII_TOKEN_9988"
    secret_auth = "SECRET_AUTH_EXCEPTION_DETAIL_7766"
    secret_transfer = "SECRET_TRANSFER_EXCEPTION_DETAIL_5544"
    secret_commit = "SECRET_COMMIT_EXCEPTION_DETAIL_3322"

    gate = ReleaseGate(supervisor_epoch=1)
    _, src_a, _ = register(gate, owner_id=secret_owner, expected=make_expected(dispatch_id=DISPATCH_A))

    err_owner = reject(
        "owner_mismatch",
        gate.release_stage,
        supervisor_epoch=1,
        owner_id="WRONG_" + secret_owner,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src_a,
        now=wall(1),
        now_monotonic_ns=monotonic(1),
        authority_check=lambda: True,
        transfer=lambda: True,
    )
    assert_private(err_owner, "owner_mismatch", secret_owner)

    err_auth = reject(
        "authority_denied",
        gate.release_stage,
        supervisor_epoch=1,
        owner_id=secret_owner,
        dispatch_id=DISPATCH_A,
        stage="scanner",
        source_identity=src_a,
        now=wall(2),
        now_monotonic_ns=monotonic(2),
        authority_check=lambda: (_ for _ in ()).throw(ValueError(secret_auth)),
        transfer=lambda: True,
    )
    assert_private(err_auth, "authority_denied", secret_owner, secret_auth)

    _, src_b, _ = register(
        gate,
        owner_id=secret_owner,
        expected=make_expected(dispatch_id=DISPATCH_B),
        now=wall(2),
        now_monotonic_ns=monotonic(2),
    )
    err_transfer = reject(
        "transfer_failed",
        gate.release_stage,
        supervisor_epoch=1,
        owner_id=secret_owner,
        dispatch_id=DISPATCH_B,
        stage="scanner",
        source_identity=src_b,
        now=wall(3),
        now_monotonic_ns=monotonic(3),
        authority_check=lambda: True,
        transfer=lambda: (_ for _ in ()).throw(RuntimeError(secret_transfer)),
    )
    assert_private(err_transfer, "transfer_failed", secret_owner, secret_transfer)

    err_commit = reject(
        "reconciliation_required",
        gate.invalidate,
        supervisor_epoch=1,
        owner_id=secret_owner,
        commit_check=lambda: (_ for _ in ()).throw(RuntimeError(secret_commit)),
    )
    assert_private(err_commit, "reconciliation_required", secret_owner, secret_commit)
