"""Controller-signed scan result envelope (DEV-010 P3, AUTH-048 S1; standard library only).

The scanner controller (`ScannerController.attest_scan_run`) signs this envelope with a dedicated result key after
it has measured the input, mapped the raw run facts itself and bound the verdict to the registry. The broker
(`service._process`) and the authority bridge (`record_clean_scan`) accept a clean scan only through
`verify_scan_result` with the server-owned keyring, never a caller-built `ScanVerdict`, dict or other object.

The payload is exactly `FIELDS`; `schema` is a fixed domain separator, so the separate launcher scan envelope
(`contracts.verify_manifest` / `launcher_preflight.prepare_request`, which has a different field set and key) can
never verify here. HMAC-SHA256 over `modules.ingestion.contracts.canonical`; constant-time comparison.

Schema v2 (AUTH-042 P1) added the controller-pinned scanner image: `image_id`, `binaries_sha256` and
`positive_control`, supplied by the verifier from its registry row.

Schema v3 (AUTH-048 S1, key-custody proposal 2026-12-07 sections 4.1-4.3, 4.6, 4.8) adds `key_id` (the keyring
fingerprint, 32 lowercase hex) and `environment` (key-environment identifier), both inside the signed payload. The
signer takes one `KeyEntry` that must be usable for signing; the verifier takes the read-only keyring, looks an entry
up by `(scanner_id from the verifier's own state, payload key_id)` and takes the algorithm from the entry, never the
envelope. v1 and v2 envelopes are refused (schema and field set).

Verify order: well-formedness, key lookup and key state, entry environment, MAC, payload environment, binding,
expiry. Before the MAC only `key_id` is used (for lookup); no other payload field is trusted until the MAC holds.

Non-claims: this proves the holder of the result key produced the payload. HMAC custody separation is not a
boundary against hostile code in the same process, key provisioning is out of scope (no real key exists here), and
the controller still trusts the runner for the raw run facts it maps. It is not a malware clearance.
"""
from __future__ import annotations

import hashlib
import hmac
import math
import re
from types import MappingProxyType

from modules.ingestion.contracts import MAX_BYTES, canonical
from modules.ingestion.keyring import ALG_HMAC_SHA256, ENVIRONMENT_PATTERN, KEY_ID_PATTERN, KeyEntry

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

SCHEMA = "sebaverse.scan-result.v3"
FIELDS = frozenset({
    "schema", "dispatch_id", "source_sha256", "byte_count", "invocation_id", "scanner_id",
    "definitions_sha256", "scan_args_sha256", "image_id", "binaries_sha256", "positive_control", "status",
    "expires_at", "key_id", "environment",
})
# Values the verifier must supply from its own state; invocation_id is returned for replay tracking.
EXPECTED_FIELDS = frozenset({
    "dispatch_id", "source_sha256", "byte_count", "scanner_id", "definitions_sha256", "scan_args_sha256",
    "image_id", "binaries_sha256", "positive_control",
})
# Same window contracts.verify_manifest applies: now + 1 <= expires_at <= now + 120.
MAX_TTL_SECONDS = 120

REASON_CODES = frozenset({
    "invalid_key", "malformed", "signature_mismatch", "binding_mismatch", "expired",
    "unknown_key", "key_revoked", "key_expired", "environment_mismatch",
})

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


def _finite(now) -> bool:
    return type(now) in (int, float) and math.isfinite(now)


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
        and _str(payload["key_id"], KEY_ID_PATTERN)
        and _str(payload["environment"], ENVIRONMENT_PATTERN)
    )


def binaries_digest(binaries) -> str:
    """sha256 of the canonical JSON of a non-empty exact dict {relative binary path: sha256}, keys sorted."""
    if (type(binaries) is not dict or not binaries
            or not all(_str(k, _BINARY_PATH) and _str(v, _SHA256) for k, v in binaries.items())):
        raise ScanResultEnvelopeError("malformed")
    return hashlib.sha256(canonical({k: binaries[k] for k in sorted(binaries)})).hexdigest()


def _mac(payload: dict, entry: KeyEntry) -> str:
    # The algorithm comes from the keyring entry; only HMAC-SHA256 is implemented (ed25519 is refused earlier).
    if entry.alg != ALG_HMAC_SHA256:
        raise ScanResultEnvelopeError("invalid_key")
    return hmac.new(entry.material, canonical(payload), hashlib.sha256).hexdigest()


def sign_scan_result(payload, signing_key, *, now) -> dict:
    """Return {"payload": copy, "signature": hex} for a well-formed clean v3 payload. Controller use only.

    `signing_key` must be an exact `KeyEntry` usable for signing at `now` (active, implemented algorithm, before
    `not_after`). The payload must carry that entry's `key_id`, `environment` and `scanner_id`, and its `expires_at`
    must not exceed the entry's `not_after`.
    """
    if type(signing_key) is not KeyEntry or not _finite(now) or not signing_key.usable_for_signing(now):
        raise ScanResultEnvelopeError("invalid_key")
    if not _well_formed(payload):
        raise ScanResultEnvelopeError("malformed")
    if (payload["key_id"] != signing_key.key_id or payload["environment"] != signing_key.environment
            or payload["scanner_id"] != signing_key.scanner_id or payload["expires_at"] > signing_key.not_after):
        raise ScanResultEnvelopeError("binding_mismatch")
    copy = dict(payload)
    return {"payload": copy, "signature": _mac(copy, signing_key)}


def _entry_for(keyring, scanner_id: str, key_id: str, now) -> KeyEntry:
    if type(keyring) is not MappingProxyType:
        raise ScanResultEnvelopeError("invalid_key")
    entry = keyring.get((scanner_id, key_id))
    if entry is None:
        raise ScanResultEnvelopeError("unknown_key")
    if type(entry) is not KeyEntry or entry.scanner_id != scanner_id or entry.key_id != key_id:
        raise ScanResultEnvelopeError("invalid_key")
    if entry.status == "revoked":
        raise ScanResultEnvelopeError("key_revoked")
    if now >= entry.not_after:
        raise ScanResultEnvelopeError("key_expired")
    if not entry.usable_for_verifying(now):  # unimplemented algorithm (ed25519) or any other unusable state
        raise ScanResultEnvelopeError("invalid_key")
    return entry


def verify_scan_result(envelope, keyring, *, expected, environment, now) -> dict:
    """Verify key, environment, signature, exact fields/types, binding and a bounded expiry; return a payload copy.

    `keyring` is the exact read-only `MappingProxyType` {(scanner_id, key_id): KeyEntry}. `expected` must hold
    exactly EXPECTED_FIELDS taken from the verifier's own state; the key is selected by `expected["scanner_id"]`,
    never the envelope's scanner id. `environment` is the configured key-environment identifier. `now` is the
    verifier's clock (int or float seconds). Any failure raises ScanResultEnvelopeError with a fixed code.
    """
    if (type(expected) is not dict or set(expected) != EXPECTED_FIELDS
            or not _str(expected["scanner_id"], _SCANNER_ID)
            or not _str(environment, ENVIRONMENT_PATTERN) or not _finite(now)):
        raise ScanResultEnvelopeError("malformed")
    if type(envelope) is not dict or set(envelope) != {"payload", "signature"}:
        raise ScanResultEnvelopeError("malformed")
    payload, signature = envelope["payload"], envelope["signature"]
    if not _str(signature, _SHA256) or not _well_formed(payload):
        raise ScanResultEnvelopeError("malformed")
    entry = _entry_for(keyring, expected["scanner_id"], payload["key_id"], now)
    if entry.environment != environment:
        raise ScanResultEnvelopeError("environment_mismatch")
    if not hmac.compare_digest(_mac(payload, entry), signature):
        raise ScanResultEnvelopeError("signature_mismatch")
    if payload["environment"] != environment:
        raise ScanResultEnvelopeError("environment_mismatch")
    for name in EXPECTED_FIELDS:
        value = expected[name]
        if type(value) is not type(payload[name]) or value != payload[name]:
            raise ScanResultEnvelopeError("binding_mismatch")
    current = int(now)
    if not current + 1 <= payload["expires_at"] <= current + MAX_TTL_SECONDS:
        raise ScanResultEnvelopeError("expired")
    return dict(payload)
