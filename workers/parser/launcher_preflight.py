"""Trusted-parent verification for the authored keyless parser fixture."""

from datetime import datetime, timedelta, timezone

from .digital_pdf import _SCANNER_ID, _SHA256, _matches, _same_signing_key, _verify
from .dispatch_deadline import DispatchDeadline, _validate_clock
from .input_transport import _JOB_FIELDS, _SCAN_FIELDS
from .keyless_transport import _snapshot_expected, _snapshot_fields, _snapshot_record, encode_request

_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


class LauncherPreflightError(ValueError):
    """Denied fixture preparation with a fixed, content-free reason code."""


def _snapshot_envelope(envelope, fields):
    envelope = _snapshot_record(envelope, 2)
    if envelope.keys() != {"payload", "signature"} or not _matches(_SHA256, envelope["signature"]):
        raise ValueError
    envelope["payload"] = _snapshot_fields(envelope["payload"], fields)
    return envelope


def prepare_request(
    data, expected, job_envelope, job_key, scan_envelope, scan_key, scanner_id, *,
    deadline, now, now_monotonic_ns,
) -> bytes:
    """Check signed fixture bindings and timing at trusted samples before framing.

    The frame grants no source-release authority. A real launcher must enforce
    live permission, one-use claims and the deadline at the release boundary.
    """
    try:
        if type(deadline) is not DispatchDeadline:
            raise ValueError
        _validate_clock(now, now_monotonic_ns)
        if any(type(key) is not bytes or not 32 <= len(key) <= 4096 for key in (job_key, scan_key)):
            raise ValueError
        if _same_signing_key(job_key, scan_key) or not _matches(_SCANNER_ID, scanner_id):
            raise ValueError

        expected = _snapshot_expected(expected)
        job_envelope = _snapshot_envelope(job_envelope, _JOB_FIELDS)
        scan_envelope = _snapshot_envelope(scan_envelope, _SCAN_FIELDS)
        delta = now - _EPOCH
        timestamp = delta.days * 86_400 + delta.seconds
        _verify(job_envelope, job_key, expected, timestamp, "invalid_job")
        scan_binding = {**expected, "scanner_id": scanner_id, "status": "clean"}
        _verify(scan_envelope, scan_key, scan_binding, timestamp, "invalid_scan")

        deadline.remaining_ns(
            stage="parser",
            now=now,
            now_monotonic_ns=now_monotonic_ns,
            job_expires_at=_EPOCH + timedelta(seconds=job_envelope["payload"]["expires_at"]),
            scan_expires_at=_EPOCH + timedelta(seconds=scan_envelope["payload"]["expires_at"]),
        )
        return encode_request(data, expected=expected)
    except (AttributeError, OverflowError, RuntimeError, ValueError):
        # Errors from decoding, binding or timing checks must not attach input.
        pass
    raise LauncherPreflightError("launcher_preflight_denied")
