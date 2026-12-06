"""attest_scan_run: the controller maps raw run facts itself and trusts no runner-asserted verdict."""

import atexit
import dataclasses
import hashlib
import shutil
import tempfile
from pathlib import Path

import pytest

from workers.parser.scan_result_mapper import measure_definitions
from workers.parser.scanner_controller import (
    REASON_CODES,
    ScannerController,
    ScannerControllerError,
    ScanRunRecord,
    SignedScanResult,
)

from .test_scanner_controller import (
    EPOCH_1,
    ISSUED_AT,
    ISSUED_MONOTONIC_NS,
    SCAN_KEY_A,
    SECOND_NS,
    _clean_pdf_bytes,
    _make_grant,
)
from datetime import timedelta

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
NOW_BEFORE = ISSUED_AT + timedelta(seconds=2)
NOW_AFTER = ISSUED_AT + timedelta(seconds=5)
CREATED = (ISSUED_AT + timedelta(seconds=1)).isoformat()
PIN = {"files": {n: hashlib.sha256(b).hexdigest() for n, b in SIGS_BYTES.items()}}
ARGV = ["--database=/sigs", "--max-filesize=1M", "--max-scansize=1M", "--max-scantime=5000",
        "--alert-exceeds-max=yes", "--stdout", "/in/clean.pdf"]


def _snap():
    return measure_definitions(SIGS, scan_path="/sigs", created_at=CREATED)


def _ok(path="/in/clean.pdf"):
    return (f"{path}: OK\n\n----------- SCAN SUMMARY -----------\nKnown viruses: 3\nEngine version: 1.4.7\n"
            "Scanned directories: 0\nScanned files: 1\nInfected files: 0\nData scanned: 0.00 MB\n"
            "Time: 0.010 sec (0 m 0 s)\n")


def _record(raw, inv=None, **over):
    h = hashlib.sha256(raw).hexdigest()
    base = dict(invocation_id=inv, exit_code=0, stdout=_ok(), stderr="", timed_out=False, argv=list(ARGV),
                expected_path="/in/clean.pdf", input_size=len(raw), sha256_before=h, sha256_after=h,
                claimed_sha256=h, definitions_before=_snap(), definitions_after=_snap())
    base.update(over)
    return ScanRunRecord(**base)


def _rules_digest():
    return _snap().files_sha256


def _go(record_fn, *, pin=PIN, rules_digest=None, raw=None, controller=None):
    raw = raw or _clean_pdf_bytes()
    grant = _make_grant(raw, expected_rules_digest=rules_digest or _rules_digest())
    ctrl = controller or ScannerController(supervisor_epoch=EPOCH_1, definitions_expected=pin)
    calls = []

    def runner(invocation_id):
        calls.append(invocation_id)
        if not callable(record_fn):
            return record_fn
        return record_fn(raw, invocation_id)

    def call():
        return ctrl.attest_scan_run(
            supervisor_epoch=EPOCH_1, grant=grant, scan_key=SCAN_KEY_A, source_reader=lambda: raw,
            scan_run_runner=runner, now_before=NOW_BEFORE, now_before_monotonic_ns=ISSUED_MONOTONIC_NS + 2 * SECOND_NS,
            now_after=NOW_AFTER, now_after_monotonic_ns=ISSUED_MONOTONIC_NS + 5 * SECOND_NS)

    return ctrl, grant, calls, call


def test_clean_run_record_signs_and_binds_measured_hash() -> None:
    ctrl, grant, calls, call = _go(_record)
    result = call()
    assert type(result) is SignedScanResult
    assert result.measured_sha256 == hashlib.sha256(_clean_pdf_bytes()).hexdigest()
    assert result.attestation.status == "clean"
    assert result.rules_digest == _rules_digest()
    assert len(calls) == 1 and ctrl.is_dispatch_consumed(grant.dispatch_id)
    with pytest.raises(ScannerControllerError) as dup:
        call()
    # Clean success advanced the clock watermark, so the identical replay is denied there first.
    assert dup.value.code == "deadline_denied" and len(calls) == 1


def _other_hash(raw):
    return hashlib.sha256(raw + b"x").hexdigest()


CASES = {
    "runner_hashes_differ_from_measured": (
        lambda raw, inv: _record(raw, inv, sha256_before=_other_hash(raw), sha256_after=_other_hash(raw),
                            claimed_sha256=_other_hash(raw)), None),
    "hash_drift_before_after": (lambda raw, inv: _record(raw, inv, sha256_after=_other_hash(raw)), "input_hash_mismatch"),
    "definitions_dict_not_snapshot": (
        lambda raw, inv: _record(raw, inv, definitions_before={"files": PIN["files"]},
                            definitions_after={"files": PIN["files"]}), "definitions_not_measured"),
    "database_mismatch": (
        lambda raw, inv: _record(raw, inv, argv=[a.replace("/sigs", "/other") if a.startswith("--database") else a
                                       for a in ARGV]), "definitions_path_mismatch"),
    "stale_definitions": (
        lambda raw, inv: _record(raw, inv, definitions_before=measure_definitions(
            SIGS, scan_path="/sigs", created_at=(ISSUED_AT - timedelta(days=3)).isoformat()),
            definitions_after=measure_definitions(
                SIGS, scan_path="/sigs", created_at=(ISSUED_AT - timedelta(days=3)).isoformat())),
        "definitions_stale"),
    "timeout": (lambda raw, inv: _record(raw, inv, timed_out=True, exit_code=None), "timeout"),
    "infected": (lambda raw, inv: _record(
        raw, inv, exit_code=1,
        stdout=_ok().replace("clean.pdf: OK", "clean.pdf: Eicar.Test FOUND").replace("Infected files: 0",
                                                                                   "Infected files: 1")),
        "signature_found"),
    "malformed_missing_fields": (lambda raw, inv: _record(raw, inv, stdout=None, exit_code="0"), "malformed_input"),
    "not_a_record": (lambda raw, inv: {"status": "clean"}, None),
    "legacy_verdict_object": (lambda raw, inv: object(), None),
}


@pytest.mark.parametrize("name", sorted(CASES))
def test_non_clean_or_forged_runs_fail_closed_and_burn_dispatch(name: str) -> None:
    fn, reason = CASES[name]
    ctrl, grant, calls, call = _go(fn)
    with pytest.raises(ScannerControllerError) as exc:
        call()
    assert exc.value.code in REASON_CODES
    assert exc.value.code in ("verdict_rejected", "runner_failed")
    if reason:
        assert reason in exc.value.scan_reasons
    assert len(calls) == 1
    assert ctrl.is_dispatch_consumed(grant.dispatch_id)
    with pytest.raises(ScannerControllerError) as dup:
        call()
    assert dup.value.code == "duplicate_dispatch" and len(calls) == 1


def test_runner_hashes_all_matching_but_not_measured_hash_rejected() -> None:
    _, _, _, call = _go(CASES["runner_hashes_differ_from_measured"][0])
    with pytest.raises(ScannerControllerError) as exc:
        call()
    assert exc.value.scan_reasons == ("verdict_binding_mismatch",)


def test_missing_controller_pin_and_wrong_pin_fail_closed() -> None:
    _, _, _, call = _go(_record, pin=None)
    with pytest.raises(ScannerControllerError) as exc:
        call()
    assert "definitions_identity_unknown" in exc.value.scan_reasons
    bad = {"files": {**PIN["files"], "a.hdb": "e" * 64}}
    _, _, _, call = _go(_record, pin=bad)
    with pytest.raises(ScannerControllerError) as exc:
        call()
    assert "definitions_hash_mismatch" in exc.value.scan_reasons


def test_rules_digest_must_match_measured_definitions() -> None:
    _, _, _, call = _go(_record, rules_digest="b" * 64)
    with pytest.raises(ScannerControllerError) as exc:
        call()
    assert exc.value.scan_reasons == ("verdict_binding_mismatch",)


def test_runner_exception_and_bad_pin_argument() -> None:
    def boom(raw, inv):
        raise RuntimeError("secret detail")

    ctrl, grant, calls, call = _go(boom)
    with pytest.raises(ScannerControllerError) as exc:
        call()
    assert exc.value.code == "runner_failed" and ctrl.is_dispatch_consumed(grant.dispatch_id)
    for bad in ({"files": "x"}, "x", 5):
        with pytest.raises(ScannerControllerError):
            ScannerController(supervisor_epoch=EPOCH_1, definitions_expected=bad)  # type: ignore[arg-type]


def test_record_is_frozen_and_reason_codes_unchanged() -> None:
    rec = _record(_clean_pdf_bytes())
    with pytest.raises(dataclasses.FrozenInstanceError):
        rec.exit_code = 1  # type: ignore[misc]
    assert len(REASON_CODES) == 7


def test_invocation_token_mismatch_replay_and_missing_fail_closed() -> None:
    raw = _clean_pdf_bytes()
    stash: list = []

    def first(r, inv):
        rec = _record(r, inv)
        stash.append(rec)
        return rec

    _, _, _, call = _go(first)
    call()  # earlier invocation succeeds
    replay = stash[0]
    for name, fn in {
        "replayed_record": lambda r, inv: replay,
        "wrong_token": lambda r, inv: _record(r, "0" * 32),
        "missing_token": lambda r, inv: _record(r, None),
        "non_str_token": lambda r, inv: _record(r, 123),
        "unicode_token": lambda r, inv: _record(r, "\u00e9" * 32),
    }.items():
        ctrl, grant, calls, call = _go(fn)
        with pytest.raises(ScannerControllerError) as exc:
            call()
        assert exc.value.code == "verdict_rejected", name
        assert exc.value.scan_reasons == ("invocation_mismatch",), name
        assert len(calls) == 1 and ctrl.is_dispatch_consumed(grant.dispatch_id), name
