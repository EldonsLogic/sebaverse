"""Controller-signed scan result envelope (DEV-010 P3, standard library only).

The scanner controller (`ScannerController.attest_scan_run`) signs this envelope with a dedicated result key after
it has measured the input, mapped the raw run facts itself and bound the verdict to the registry. The broker
(`service._process`) and the authority bridge (`record_clean_scan`) accept a clean scan only through
`verify_scan_result` with a server-owned key, never a caller-built `ScanVerdict`, dict or other object.

The payload is exactly `FIELDS`; `schema` is a fixed domain separator, so the separate launcher scan envelope
(`contracts.verify_manifest` / `launcher_preflight.prepare_request`, which has a different field set and key) can
never verify here. HMAC-SHA256 over `modules.ingestion.contracts.canonical`; constant-time comparison.

Schema v2 (AUTH-042 P1) adds the controller-pinned scanner image: `image_id` (`sha256:<64 hex>`), `binaries_sha256`
(`binaries_digest` of the pinned binary-digest map) and `positive_control` (exact bool: the canary positive control
was applied). The verifier supplies all three from its registry row; v1 envelopes are refused (schema and field set).

Non-claims: this proves the holder of the result key produced the payload. The key is in-process (not a security
boundary against hostile code in the same process), key provisioning is out of scope, and the controller still
trusts the runner for the raw run facts it maps. It is not a malware clearance.
"""
from __future__ import annotations

import hashlib
import hmac
import math
import re

from modules.ingestion.contracts import MAX_BYTES, canonical

__all__ = (
    "FIELDS",
    "EXPECTED_FIELDS",
    "MAX_TTL_SECONDS",
    "REASON_CODES",
    "SCHEMA",
    "ScanResultEnvelopeError",
    "binaries_digest",
    "sign_scan_result",
    "verify_scan_result",
)

SCHEMA = "sebaverse.scan-result.v2"
FIELDS = frozenset({
    "schema", "dispatch_id", "source_sha256", "byte_count", "invocation_id", "scanner_id",
    "definitions_sha256", "scan_args_sha256", "image_id", "binaries_sha256", "positive_control", "status",
    "expires_at",
})
# Values the verifier must supply from its own state; invocation_id is returned for replay tracking.
EXPECTED_FIELDS = frozenset({
    "dispatch_id", "source_sha256", "byte_count", "scanner_id", "definitions_sha256", "scan_args_sha256",
    "image_id", "binaries_sha256", "positive_control",
})
# Same window contracts.verify_manifest applies: now + 1 <= expires_at <= now + 120.
MAX_TTL_SECONDS = 120
_MIN_KEY_BYTES = 32
_MAX_KEY_BYTES = 4096

REASON_CODES = frozenset({"invalid_key", "malformed", "signature_mismatch", "binding_mismatch", "expired"})

_SHA256 = re.compile(r"[0-9a-f]{64}")
_TOKEN = re.compile(r"[\x21-\x7e]{1,128}")
_INVOCATION = re.compile(r"[0-9a-f]{32}")
_SCANNER_ID = re.compile(r"[A-Za-z0-9._-]{1,96}")
_IMAGE_ID = re.compile(r"sha256:[0-9a-f]{64}")
_BINARY_PATH = re.compile(r"[A-Za-z0-9._+-][A-Za-z0-9._/+-]{0,255}")


class ScanResultEnvelopeError(ValueError):
    """Content-free failure; `code` is from REASON_CODES and never echoes payload, key or signature."""

    def __init__(self, code: str) -> None:
        if type(code) is not str or code not in REASON_CODES:
            raise ValueError("invalid_reason_code")
        super().__init__(code)
        self.code = code


def _str(value, pattern) -> bool:
    return type(value) is str and pattern.fullmatch(value) is not None


def _int(value, low, high) -> bool:
    return type(value) is int and low <= value <= high


def _check_key(key) -> None:
    if type(key) is not bytes or not _MIN_KEY_BYTES <= len(key) <= _MAX_KEY_BYTES:
        raise ScanResultEnvelopeError("invalid_key")


def _well_formed(payload) -> bool:
    return (
        type(payload) is dict and set(payload) == FIELDS and all(type(k) is str for k in payload)
        and type(payload["schema"]) is str and payload["schema"] == SCHEMA
        and _str(payload["dispatch_id"], _TOKEN)
        and _str(payload["source_sha256"], _SHA256)
        and _int(payload["byte_count"], 1, MAX_BYTES)
        and _str(payload["invocation_id"], _INVOCATION)
        and _str(payload["scanner_id"], _SCANNER_ID)
        and _str(payload["definitions_sha256"], _SHA256)
        and _str(payload["scan_args_sha256"], _SHA256)
        and _str(payload["image_id"], _IMAGE_ID)
        and _str(payload["binaries_sha256"], _SHA256)
        and type(payload["positive_control"]) is bool
        and type(payload["status"]) is str and payload["status"] == "clean"
        and _int(payload["expires_at"], 1, 2**53)
    )


def binaries_digest(binaries) -> str:
    """sha256 of the canonical JSON of a non-empty exact dict {relative binary path: sha256}, keys sorted."""
    if (type(binaries) is not dict or not binaries
            or not all(_str(k, _BINARY_PATH) and _str(v, _SHA256) for k, v in binaries.items())):
        raise ScanResultEnvelopeError("malformed")
    return hashlib.sha256(canonical({k: binaries[k] for k in sorted(binaries)})).hexdigest()


def _mac(payload: dict, key: bytes) -> str:
    return hmac.new(key, canonical(payload), hashlib.sha256).hexdigest()


def sign_scan_result(payload, key) -> dict:
    """Return {"payload": copy, "signature": hex} for a well-formed clean payload. Controller use only."""
    _check_key(key)
    if not _well_formed(payload):
        raise ScanResultEnvelopeError("malformed")
    copy = dict(payload)
    return {"payload": copy, "signature": _mac(copy, key)}


def verify_scan_result(envelope, key, *, expected, now) -> dict:
    """Verify signature, exact fields/types, binding to `expected` and a bounded expiry; return a payload copy.

    `expected` must hold exactly EXPECTED_FIELDS taken from the verifier's own state. `now` is the verifier's
    clock (int or float seconds). Any failure raises ScanResultEnvelopeError with a fixed code.
    """
    _check_key(key)
    if (type(expected) is not dict or set(expected) != EXPECTED_FIELDS
            or type(now) not in (int, float) or not math.isfinite(now)):
        raise ScanResultEnvelopeError("malformed")
    if type(envelope) is not dict or set(envelope) != {"payload", "signature"}:
        raise ScanResultEnvelopeError("malformed")
    payload, signature = envelope["payload"], envelope["signature"]
    if not _str(signature, _SHA256) or not _well_formed(payload):
        raise ScanResultEnvelopeError("malformed")
    if not hmac.compare_digest(_mac(payload, key), signature):
        raise ScanResultEnvelopeError("signature_mismatch")
    for name in EXPECTED_FIELDS:
        value = expected[name]
        if type(value) is not type(payload[name]) or value != payload[name]:
            raise ScanResultEnvelopeError("binding_mismatch")
    current = int(now)
    if not current + 1 <= payload["expires_at"] <= current + MAX_TTL_SECONDS:
        raise ScanResultEnvelopeError("expired")
    return dict(payload)

