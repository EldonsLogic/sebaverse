"""Server-owned scan-result keyring (DEV-010, RISK-F3-004, AUTH-048 S1). Standard library only.

Design: development/evidence/scan-result-key-custody-proposal-2026-12-07.md (sections 4.1-4.8).

A keyring is a read-only `MappingProxyType` from `(scanner_id, key_id)` to `KeyEntry`. The verifier looks an entry up by
the scanner id taken from broker state and the `key_id` in the signed envelope; the algorithm always comes from the
entry, never from the envelope. An empty keyring refuses everything (every upload stays quarantined).

Only `hmac-sha256` is implemented. `ed25519` is a reserved name and every use of it is refused until a separately
authorized dependency adoption (R1). No real key exists in this repository; tests generate keys in-process.

Non-claims: HMAC custody separation is not a boundary against code in the same process, and Python cannot guarantee
erasure of transient key copies. `KeyEntry` never includes key material in `repr`, `str` or error text.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field

__all__ = (
    "ALG_HMAC_SHA256",
    "ALG_ED25519",
    "ALGORITHMS",
    "IMPLEMENTED_ALGORITHMS",
    "STATUSES",
    "KeyEntry",
    "KeyringError",
    "key_fingerprint",
)

ALG_HMAC_SHA256 = "hmac-sha256"
ALG_ED25519 = "ed25519"  # reserved, refused until R1
ALGORITHMS = frozenset({ALG_HMAC_SHA256, ALG_ED25519})
IMPLEMENTED_ALGORITHMS = frozenset({ALG_HMAC_SHA256})
STATUSES = frozenset({"active", "verify_only", "revoked"})

# HMAC result keys: 32-64 bytes from a CSPRNG (the loader cannot check entropy; R1 must generate them that way).
HMAC_MIN_BYTES = 32
HMAC_MAX_BYTES = 64

_FINGERPRINT_LABEL = b"sebaverse.scan-result.key-id.v1:"
KEY_ID_PATTERN = re.compile(r"[0-9a-f]{32}")
SCANNER_ID_PATTERN = re.compile(r"[A-Za-z0-9._-]{1,96}")
# Key-environment identifier, separate from SEBAVERSE_ENV (proposal 4.5): e.g. synthetic, staging-<name>, production.
ENVIRONMENT_PATTERN = re.compile(r"[a-z][a-z0-9-]{0,62}")
MAX_NOT_AFTER = 2**53

KEYRING_REASON_CODES = frozenset({
    "invalid_key",
    "keyring_unconfigured",
    "keyring_path",
    "keyring_file",
    "keyring_permissions",
    "keyring_parent",
    "keyring_size",
    "keyring_malformed",
    "keyring_duplicate",
    "keyring_environment",
})


class KeyringError(ValueError):
    """Content-free failure; `code` is from KEYRING_REASON_CODES and never echoes paths, JSON or key material."""

    def __init__(self, code: str) -> None:
        if type(code) is not str or code not in KEYRING_REASON_CODES:
            raise ValueError("invalid_reason_code")
        super().__init__(code)
        self.code = code


def key_fingerprint(alg: str, material: bytes) -> str:
    """128-bit hex key id: sha256(label || alg || ':' || material), truncated. Domain-separated by algorithm."""
    if type(alg) is not str or alg not in ALGORITHMS or type(material) is not bytes or not material:
        raise KeyringError("invalid_key")
    return hashlib.sha256(_FINGERPRINT_LABEL + alg.encode("ascii") + b":" + material).hexdigest()[:32]


@dataclass(frozen=True, slots=True)
class KeyEntry:
    """One keyring entry. Construction validates every field and that key_id is the material's fingerprint."""

    scanner_id: str
    key_id: str
    alg: str
    status: str
    environment: str
    not_after: int  # UTC epoch seconds; at or after it the key refuses for signing and verifying
    material: bytes = field(repr=False, compare=False)

    def __post_init__(self) -> None:
        ok = (
            type(self.scanner_id) is str and SCANNER_ID_PATTERN.fullmatch(self.scanner_id) is not None
            and type(self.key_id) is str and KEY_ID_PATTERN.fullmatch(self.key_id) is not None
            and type(self.alg) is str and self.alg in ALGORITHMS
            and type(self.status) is str and self.status in STATUSES
            and type(self.environment) is str and ENVIRONMENT_PATTERN.fullmatch(self.environment) is not None
            and type(self.not_after) is int and 1 <= self.not_after <= MAX_NOT_AFTER
            and type(self.material) is bytes
        )
        if ok and self.alg == ALG_HMAC_SHA256:
            ok = HMAC_MIN_BYTES <= len(self.material) <= HMAC_MAX_BYTES
        elif ok:  # ed25519: raw 32-byte public key; reserved, never used for signing or verifying in S1
            ok = len(self.material) == 32
        if not ok or key_fingerprint(self.alg, self.material) != self.key_id:
            raise KeyringError("invalid_key")

    def __reduce__(self):  # never pickle or copy key material out through pickling
        raise TypeError("KeyEntry is not serializable")

    def usable_for_signing(self, now: int | float) -> bool:
        return self.status == "active" and self.alg in IMPLEMENTED_ALGORITHMS and _before(now, self.not_after)

    def usable_for_verifying(self, now: int | float) -> bool:
        return (self.status in ("active", "verify_only") and self.alg in IMPLEMENTED_ALGORITHMS
                and _before(now, self.not_after))


def _before(now, not_after: int) -> bool:
    return type(now) in (int, float) and now == now and now not in (float("inf"), float("-inf")) and now < not_after


# --- Loader (worker A, AUTH-048) below this line. Do not change the contract above without root review. ---
