"""Authored fixtures for parent validation and keyless parser framing."""

import hashlib
import io
import os
import sys
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from modules.ingestion.contracts import MAX_BYTES, canonical, sign_manifest
from workers.parser.keyless_transport import KeylessTransportError, encode_request, read_request
from workers.parser.launcher_preflight import LauncherPreflightError, prepare_request
from workers.parser.process_guard import WorkerProgram
from workers.parser.result_transport import ResultTransportError, decode_result

from .fixtures import keyless_worker_fixture
from .test_digital_pdf import (
    OTHER_ID,
    binding,
    job_envelope,
    scan_envelope,
)
from .test_dispatch_deadline import ISSUED_AT, ISSUED_MONOTONIC_NS, issue, monotonic, wall
from .test_input_transport import run_pdf
from .test_process_guard import assert_cleaned, spawned


EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
JOB_KEY = b"authored-launcher-job-key".ljust(32, b" ")
SCAN_KEY = b"authored-launcher-scan-key".ljust(32, b" ")
SCANNER = "authored-launcher-scanner.v1"
MARKER = "اِحْسِبْ ص = −٢٫٥ + ⁦x²⁩. Prüfe fu\u0308nf · x ≤ 3,5."
PRIVATE_MARKER = "synthetic-launcher-private-marker"
PDF = b"%PDF-1.0\n" + MARKER.encode("utf-8")
HEADER_LIMIT = 4096
POSIX_ONLY = pytest.mark.skipif(os.name != "posix", reason="Authored guard fixtures require POSIX")


def utc_second(instant):
    elapsed = instant - EPOCH
    return elapsed.days * 86_400 + elapsed.seconds


def arguments(data=PDF, *, expected=None, job_changes=None, scan_changes=None, **overrides):
    expected = binding(data) if expected is None else expected
    job_payload = {"expires_at": utc_second(wall(120)), **(job_changes or {})}
    scan_payload = {
        "expires_at": utc_second(wall(30)), "scanner_id": SCANNER, **(scan_changes or {}),
    }
    return {
        "expected": expected,
        "job_envelope": job_envelope(expected, JOB_KEY, **job_payload),
        "job_key": JOB_KEY,
        "scan_envelope": scan_envelope(expected, SCAN_KEY, **scan_payload),
        "scan_key": SCAN_KEY,
        "scanner_id": SCANNER,
        "deadline": issue(),
        "now": ISSUED_AT,
        "now_monotonic_ns": ISSUED_MONOTONIC_NS,
        **overrides,
    }


def assert_private(error, reason, *additional_private):
    assert str(error) == reason
    details = "".join(traceback.format_exception(error))
    for marker in (
        PRIVATE_MARKER, MARKER, JOB_KEY.decode().strip(), SCAN_KEY.decode().strip(),
        *additional_private,
    ):
        assert marker not in details
    assert error.__cause__ is None
    assert error.__context__ is None


def reject_preflight(data=PDF, **supplied):
    with pytest.raises(LauncherPreflightError) as caught:
        prepare_request(data, **supplied)
    assert_private(caught.value, "launcher_preflight_denied")


def reject_wire(wire):
    stream = io.BytesIO(wire)
    with pytest.raises(KeylessTransportError) as caught:
        read_request(stream)
    assert_private(caught.value, "invalid_keyless_request")
    return stream.tell()


def frame(header, data=PDF):
    return b"SKP1" + len(header).to_bytes(4, "big") + header + data


@pytest.fixture
def keyless_program():
    script = Path(keyless_worker_fixture.__file__).resolve()
    return WorkerProgram(sys.executable, script, hashlib.sha256(script.read_bytes()).hexdigest())


@POSIX_ONLY
def test_guarded_child_receives_only_keyless_frame_and_preserves_authored_text(keyless_program, spawned):
    supplied = arguments()
    wire = prepare_request(PDF, **supplied)
    expected = supplied["expected"]
    metadata = {"expected": expected}
    assert wire == frame(canonical(metadata))
    header = wire[8:8 + int.from_bytes(wire[4:8], "big")]
    for field in ("signature", "payload", "job_envelope", "scan_envelope",
                  "expires_at", "scanner_id", "status", "job_key", "scan_key"):
        assert field.encode() not in header
    for marker in (JOB_KEY, SCAN_KEY, SCANNER.encode(),
                   supplied["job_envelope"]["signature"].encode(),
                   supplied["scan_envelope"]["signature"].encode()):
        assert marker not in header
    assert read_request(io.BytesIO(wire)) == (PDF, expected)

    child = run_pdf(wire, keyless_program)
    provenance = {key: value for key, value in expected.items() if key not in {"byte_count", "scope_digest"}}
    result = {
        **provenance, "quality": "needs_review", "page_count": 1,
        "blocks": [{"page": 1, "anchor": "p1-c0", "text": MARKER}],
    }
    assert child.output == canonical(result)
    assert child.stderr_bytes == 0
    assert decode_result(child.output, expected) == result

    with pytest.raises(ResultTransportError) as caught:
        decode_result(child.output, {**expected, "dispatch_id": OTHER_ID})
    assert_private(caught.value, "invalid_worker_output")
    assert_cleaned(spawned)


@pytest.mark.parametrize("envelope", ["job_changes", "scan_changes"])
@pytest.mark.parametrize(("field", "changed"), [
    ("object_id", OTHER_ID),
    ("dispatch_id", OTHER_ID),
    ("source_sha256", "0" * 64),
    ("generation", 2),
    ("parser_id", "another-parser"),
    ("media_type", "image/png"),
    ("byte_count", len(PDF) + 1),
    ("scope_digest", "c" * 64),
])
def test_independently_signed_binding_drift_is_rejected(envelope, field, changed):
    reject_preflight(**arguments(**{envelope: {field: changed}}))


@pytest.mark.parametrize("envelope", ["job_envelope", "scan_envelope"])
def test_signature_content_and_shape_deny_with_no_private_details(envelope):
    supplied = arguments()
    original = supplied[envelope]
    for signature in ("0" * 64, PRIVATE_MARKER, original["signature"].encode()):
        supplied[envelope] = {**original, "signature": signature}
        with pytest.raises(LauncherPreflightError) as caught:
            prepare_request(PDF, **supplied)
        assert_private(caught.value, "launcher_preflight_denied", original["signature"])


@POSIX_ONLY
@pytest.mark.parametrize("scan", ["missing", "dirty", "unavailable", "expired", "wrong-scanner"])
def test_invalid_scan_prevents_child_invocation(scan, keyless_program, spawned):
    if scan == "missing":
        supplied = arguments(scan_envelope=None)
    else:
        changes = {
            "dirty": {"status": "infected"},
            "unavailable": {"status": "unavailable"},
            "expired": {"expires_at": utc_second(ISSUED_AT)},
            "wrong-scanner": {"scanner_id": PRIVATE_MARKER},
        }
        supplied = arguments(scan_changes=changes[scan])
    with pytest.raises(LauncherPreflightError) as caught:
        run_pdf(prepare_request(PDF, **supplied), keyless_program)
    assert_private(caught.value, "launcher_preflight_denied")
    assert spawned == []


@pytest.mark.parametrize(("job_key", "scan_key"), [
    pytest.param(JOB_KEY, JOB_KEY, id="same-key"),
    pytest.param(JOB_KEY, JOB_KEY + b"\0", id="same-hmac-padded-key"),
    pytest.param(b"a" * 65, hashlib.sha256(b"a" * 65).digest(), id="same-hmac-hashed-key"),
])
def test_valid_signatures_cannot_share_an_effective_key(job_key, scan_key):
    supplied = arguments(job_key=job_key, scan_key=scan_key)
    for field, key in (("job_envelope", job_key), ("scan_envelope", scan_key)):
        supplied[field] = sign_manifest(supplied[field]["payload"], key)
    reject_preflight(**supplied)


@pytest.mark.parametrize("field", ["job_key", "scan_key"])
@pytest.mark.parametrize("key", [
    pytest.param(lambda key: key[:31], id="too-short"),
    pytest.param(lambda key: key.ljust(4097, b"a"), id="too-long"),
    pytest.param(bytearray, id="mutable"),
])
def test_keys_are_bounded_exact_bytes(field, key):
    supplied = arguments()
    bad_key = key(supplied[field])
    if type(bad_key) is bytes and len(bad_key) >= 32:
        envelope = field.replace("_key", "_envelope")
        supplied[envelope] = sign_manifest(supplied[envelope]["payload"], bad_key)
    supplied[field] = bad_key
    reject_preflight(**supplied)


def test_role_keys_cannot_be_swapped():
    reject_preflight(**arguments(job_key=SCAN_KEY, scan_key=JOB_KEY))


@pytest.mark.parametrize(("record", "field"), [
    ("expected", "object_id"),
    ("job_envelope", "object_id"),
    ("job_envelope", "payload"),
    ("scan_envelope", "object_id"),
    ("scan_envelope", "payload"),
])
def test_record_rejects_nonexact_string_keys_without_comparing_them(record, field):
    class NonExactKey(str):
        __hash__ = str.__hash__

        def __eq__(self, other):
            pytest.fail("Preflight compared an untrusted key")

    supplied = arguments()
    nested = record != "expected" and field == "object_id"
    original = supplied[record]["payload"] if nested else supplied[record]
    replacement = {
        (NonExactKey(name) if name == field else name): value for name, value in original.items()
    }
    if nested:
        supplied[record] = {**supplied[record], "payload": replacement}
    else:
        supplied[record] = replacement
    reject_preflight(**supplied)


@pytest.mark.parametrize("envelope", ["job_changes", "scan_changes"])
def test_envelope_deadline_cannot_extend_original_dispatch(envelope):
    supplied = arguments(
        now=wall(20), now_monotonic_ns=monotonic(20),
        **{envelope: {"expires_at": utc_second(wall(121))}},
    )
    reject_preflight(**supplied)


@pytest.mark.parametrize("envelope", ["job_changes", "scan_changes"])
def test_exact_wall_clock_expiry_denies_after_microsecond_before_passes(envelope):
    expiry = wall(10)
    supplied = arguments(
        now=expiry - timedelta(microseconds=1), now_monotonic_ns=monotonic(9),
        **{envelope: {"expires_at": utc_second(expiry)}},
    )
    assert prepare_request(PDF, **supplied) == encode_request(PDF, expected=binding(PDF))
    reject_preflight(**{**supplied, "now": expiry})


def test_elapsed_monotonic_budget_denies_at_equality_with_wall_still_before_expiry():
    supplied = arguments(now=wall(10), now_monotonic_ns=monotonic(30) - 1)
    assert read_request(io.BytesIO(prepare_request(PDF, **supplied))) == (PDF, binding(PDF))
    reject_preflight(**{**supplied, "now_monotonic_ns": monotonic(30)})


def test_exact_expiry_conversion_at_end_of_datetime_range():
    expiry = datetime.max.replace(tzinfo=timezone.utc, microsecond=0)
    issued_at = expiry - timedelta(seconds=2)
    supplied = arguments(
        deadline=issue(cutoff=expiry, at=issued_at),
        now=expiry - timedelta(microseconds=1),
        job_changes={"expires_at": utc_second(expiry)},
        scan_changes={"expires_at": utc_second(expiry)},
    )
    assert read_request(io.BytesIO(prepare_request(PDF, **supplied))) == (PDF, binding(PDF))
    reject_preflight(**{**supplied, "now": expiry})
    for envelope in ("job_envelope", "scan_envelope"):
        key = supplied[envelope.replace("_envelope", "_key")]
        invalid = sign_manifest({**supplied[envelope]["payload"], "expires_at": utc_second(expiry) + 1}, key)
        reject_preflight(**{**supplied, envelope: invalid})


@pytest.mark.parametrize("overrides", [
    pytest.param({"deadline": {"expires_at": wall(120)}}, id="untrusted-deadline"),
    pytest.param({"now": wall(-1)}, id="wall-before-issuance"),
    pytest.param({"now": ISSUED_AT.replace(tzinfo=None)}, id="naive-clock"),
    pytest.param({"now_monotonic_ns": ISSUED_MONOTONIC_NS - 1}, id="monotonic-before-issuance"),
    pytest.param({"now_monotonic_ns": True}, id="bool-monotonic"),
])
def test_malformed_or_rolled_back_trusted_inputs_deny(overrides):
    reject_preflight(**arguments(**overrides))


@pytest.mark.parametrize("prefix", [
    pytest.param(b"SDP1\x00\x00\x00\x01", id="signed-version"),
    pytest.param(b"SKP1\x00\x00", id="short-prefix"),
    pytest.param(b"SKP1\x00\x00\x00\x00", id="zero-header"),
    pytest.param(b"SKP1" + (HEADER_LIMIT + 1).to_bytes(4, "big"), id="oversize-header"),
])
def test_invalid_prefix_never_reads_header_or_source(prefix):
    wire = prefix + b"unexpected" if len(prefix) == 8 else prefix
    assert reject_wire(wire) <= 8


@pytest.mark.parametrize("build_header", [
    pytest.param(lambda h: b'{"expected":null,' + h[1:], id="duplicate-root"),
    pytest.param(lambda h: h.replace(b'"generation":1', b'"generation":2,"generation":1'), id="duplicate-nested"),
    pytest.param(lambda h: h[:-1] + b',"policy":"fixture"}', id="extra-root"),
    pytest.param(lambda h: h.replace(b'"generation":1', b'"generation":1,"signature":"extra"'), id="extra-nested"),
    pytest.param(lambda h: h.replace(b'"generation":1', b'"generation":1.0'), id="float"),
    pytest.param(lambda h: h.replace(b'"generation":1', b'"generation":NaN'), id="constant"),
    pytest.param(lambda h: h.replace(b'"generation":1', b'"generation":true'), id="bool"),
    pytest.param(lambda h: h.replace(b'"generation":1', b'"generation":' + b"9" * 80), id="huge-integer"),
    pytest.param(lambda h: b"[" * 1200 + b"]" * 1200, id="deep-json"),
    pytest.param(lambda h: b'{"' + PRIVATE_MARKER.encode() + b'\xff":null}', id="invalid-utf8"),
    pytest.param(lambda h: h[:-1], id="incomplete-json"),
    pytest.param(lambda h: h.replace(b'"generation":1', b'"generation":"\\ud800"'), id="surrogate"),
])
def test_malformed_metadata_is_rejected_before_source_read(build_header):
    original = canonical({"expected": binding(PDF)})
    header = build_header(original)
    assert header != original
    assert reject_wire(frame(header)) == 8 + len(header)


def test_short_header_source_and_any_trailer_are_rejected():
    header = canonical({"expected": binding(PDF)})
    for wire in (frame(header)[:8 + len(header) - 1], frame(header, PDF[:-1]), frame(header, PDF + b"\0")):
        reject_wire(wire)


def test_exact_header_and_source_caps_and_one_byte_over_rejection():
    data = b"%PDF-" + b"x" * (MAX_BYTES - 5)
    expected = binding(data)
    header = canonical({"expected": expected}).ljust(HEADER_LIMIT)
    assert read_request(io.BytesIO(frame(header, data))) == (data, expected)

    too_large = data + b"x"
    too_large_header = canonical({"expected": binding(too_large)})
    assert reject_wire(frame(too_large_header, b"")) == 8 + len(too_large_header)
    with pytest.raises(KeylessTransportError) as caught:
        encode_request(too_large, expected=binding(too_large))
    assert_private(caught.value, "invalid_keyless_request")


@pytest.mark.parametrize(("data", "expected"), [
    pytest.param(PDF[:-1] + b"x", binding(PDF), id="same-size-wrong-hash"),
    pytest.param(b"%bad-" + PDF[5:], binding(b"%bad-" + PDF[5:]), id="wrong-pdf-signature"),
    pytest.param(PDF, binding(PDF + b"x"), id="wrong-size"),
])
def test_codec_and_parent_require_matching_bounded_pdf_bytes(data, expected):
    with pytest.raises(KeylessTransportError) as caught:
        encode_request(data, expected=expected)
    assert_private(caught.value, "invalid_keyless_request")
    reject_wire(frame(canonical({"expected": expected}), data))
    supplied = arguments(expected=expected)
    reject_preflight(data, **supplied)
