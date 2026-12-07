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
#
# Loader rules (proposal 4.4-4.5, 4.8). Every refusal raises KeyringError with a fixed code; the error is raised outside
# any `except` block so it carries no `__context__`/`__cause__` (no path, JSON text, decode position or material).
# - `alg == "ed25519"` entries are refused at load with `invalid_key` (S1 simplicity; reserved until R1).
# - A keyring file with zero entries is refused (`keyring_malformed`); an operator should not see "loaded" for nothing.
# - `forbidden_roots` (repository, upload and storage roots) is required and non-empty. The path is refused if it is
#   inside one by string (literal and realpath) or if the file or any ancestor up to "/" has the (st_dev, st_ino) of a
#   forbidden root, which also catches case-insensitive aliases on APFS.
# - Parent directories are checked from the file's directory up to and including `trust_root`; every component must
#   be a real directory (lstat, no symlink) owned by root or the euid and not group/other-writable.
#   `trust_root` is TEST-ONLY: production callers must not pass it (default "/"), and `configured_keyring` does not
#   expose it. The parent check runs before open and is not atomic with it.
# - The file must be a regular file with exactly one link, owned by the euid, with no group/other mode bits.
# - Raw bytes/text/JSON are local to `_load_keyring` and dropped on return. Python cannot guarantee their erasure.
import base64 as _base64
import binascii as _binascii
import json as _json
import logging as _logging
import os as _os
import stat as _stat
from types import MappingProxyType as _MappingProxyType

__all__ += ("load_keyring", "load_keyring_or_empty", "configured_keyring",
            "KEYRING_SCHEMA", "KEYRING_PATH_SETTING", "KEY_ENVIRONMENT_SETTING", "MAX_KEYRING_BYTES",
            "MAX_KEYRING_ENTRIES")

KEYRING_SCHEMA = "sebaverse.scan-result-keyring.v1"
KEYRING_PATH_SETTING = "SEBAVERSE_SCAN_RESULT_KEYRING"
KEY_ENVIRONMENT_SETTING = "SEBAVERSE_SCAN_RESULT_KEY_ENVIRONMENT"
MAX_KEYRING_BYTES = 65536
MAX_KEYRING_ENTRIES = 64
_MAX_INT_DIGITS = 16  # not_after <= 2**53 has 16 digits; longer integer literals are malformed
_SEBAVERSE_ENVS = frozenset({"local", "production"})
_TOP_FIELDS = frozenset({"schema", "keys"})
_ENTRY_FIELDS = frozenset({"scanner_id", "key_id", "alg", "status", "environment", "not_after", "material_b64"})
_STR_FIELDS = ("scanner_id", "key_id", "alg", "status", "environment", "material_b64")
_CONFIGURED_TRUST_ROOT = "/"  # private test seam; never configurable from settings or environment
_logger = _logging.getLogger("sebaverse.ingestion.keyring")


class _Refuse(Exception):
    """Internal carrier so the public KeyringError can be raised without exception context."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _is_within(child: str, root: str) -> bool:
    try:
        return _os.path.commonpath([child, root]) == root
    except ValueError:
        return False


def _validate_forbidden_roots(forbidden_roots) -> tuple:
    if forbidden_roots is None or isinstance(forbidden_roots, (str, bytes)) or isinstance(forbidden_roots, _os.PathLike):
        raise _Refuse("keyring_path")
    try:
        roots = tuple(forbidden_roots)
    except TypeError:
        raise _Refuse("keyring_path") from None
    if not roots:
        raise _Refuse("keyring_path")
    out = []
    for root in roots:
        if type(root) is not str and not isinstance(root, _os.PathLike):
            raise _Refuse("keyring_path")
        root_s = _os.fspath(root)
        if type(root_s) is not str or not root_s or "\x00" in root_s or not _os.path.isabs(root_s):
            raise _Refuse("keyring_path")
        out.append(root_s)
    return tuple(out)


def _check_path(path, roots, trust_root) -> None:
    if type(path) is not str or not path or "\x00" in path or not _os.path.isabs(path):
        raise _Refuse("keyring_path")
    if _os.path.normpath(path) != path or ".." in path.split(_os.sep):
        raise _Refuse("keyring_path")
    if type(trust_root) is not str or not _os.path.isabs(trust_root) or _os.path.normpath(trust_root) != trust_root:
        raise _Refuse("keyring_path")
    if not _is_within(_os.path.dirname(path), trust_root):
        raise _Refuse("keyring_path")
    candidates = {path, _os.path.realpath(path)}
    for root_s in roots:
        resolved = {_os.path.normpath(root_s), _os.path.realpath(root_s)}
        if any(_is_within(c, r) for c in candidates for r in resolved):
            raise _Refuse("keyring_path")


def _root_ids(roots) -> set:
    ids = set()
    for root_s in roots:
        try:
            st = _os.stat(root_s)
        except OSError:  # a missing root cannot contain the keyring; the string check still applies
            continue
        ids.add((st.st_dev, st.st_ino))
    return ids


def _check_parents(path: str, euid: int, trust_root: str) -> set:
    """Judge ancestors up to trust_root; collect (st_dev, st_ino) of every ancestor up to "/"."""
    ids, judging = set(), True
    directory = _os.path.dirname(path)
    while True:
        try:
            st = _os.lstat(directory)
        except OSError:
            raise _Refuse("keyring_parent") from None
        ids.add((st.st_dev, st.st_ino))
        if judging and (not _stat.S_ISDIR(st.st_mode) or st.st_uid not in (0, euid) or st.st_mode & 0o022):
            raise _Refuse("keyring_parent")
        if directory == trust_root:
            judging = False
        parent = _os.path.dirname(directory)
        if parent == directory:
            if judging:  # reached "/" without meeting trust_root (already excluded by _check_path)
                raise _Refuse("keyring_parent")
            return ids
        directory = parent


def _read_file(path: str, euid: int, root_ids: set) -> bytes:
    flags = (_os.O_RDONLY | _os.O_NOFOLLOW | _os.O_CLOEXEC | getattr(_os, "O_NOCTTY", 0)
             | getattr(_os, "O_NONBLOCK", 0))
    try:
        fd = _os.open(path, flags)
    except OSError:  # ENOENT, ELOOP (final symlink), EACCES, ENOTDIR, ...
        raise _Refuse("keyring_file") from None
    try:
        st = _os.fstat(fd)
        if (st.st_dev, st.st_ino) in root_ids:
            raise _Refuse("keyring_path")
        if not _stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
            raise _Refuse("keyring_file")
        if st.st_uid != euid or st.st_mode & 0o077:
            raise _Refuse("keyring_permissions")
        size = st.st_size
        if not 1 <= size <= MAX_KEYRING_BYTES:
            raise _Refuse("keyring_size")
        chunks, total = [], 0
        while total <= size:
            try:
                chunk = _os.read(fd, size + 1 - total)
            except OSError:  # no retry on EAGAIN/EINTR: refuse
                raise _Refuse("keyring_file") from None
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
        if total != size:  # grew (or shrank) after fstat
            raise _Refuse("keyring_size")
        return b"".join(chunks)
    finally:
        _os.close(fd)


def _no_duplicates(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise _Refuse("keyring_malformed")
        out[k] = v
    return out


def _no_constants(_name):
    raise _Refuse("keyring_malformed")


def _bounded_int(literal: str) -> int:
    if len(literal.lstrip("-")) > _MAX_INT_DIGITS:
        raise _Refuse("keyring_malformed")
    return int(literal)


def _decode_material(text) -> bytes:
    try:
        material = _base64.b64decode(text, validate=True)
    except (ValueError, _binascii.Error):
        raise _Refuse("keyring_malformed") from None
    if not material or _base64.b64encode(material).decode("ascii") != text:
        raise _Refuse("keyring_malformed")
    return material


def _load_keyring(path, environment, sebaverse_env, euid, forbidden_roots, trust_root):
    if type(sebaverse_env) is not str or sebaverse_env not in _SEBAVERSE_ENVS:
        raise _Refuse("keyring_environment")
    if type(environment) is not str or ENVIRONMENT_PATTERN.fullmatch(environment) is None:
        raise _Refuse("keyring_environment")
    if environment == "production" and sebaverse_env != "production":
        raise _Refuse("keyring_environment")
    if euid is None:
        euid = _os.geteuid()
    if type(euid) is not int or euid < 0:
        raise _Refuse("keyring_permissions")
    roots = _validate_forbidden_roots(forbidden_roots)
    _check_path(path, roots, trust_root)
    root_ids = _root_ids(roots)
    if _check_parents(path, euid, trust_root) & root_ids:
        raise _Refuse("keyring_path")
    raw = _read_file(path, euid, root_ids)
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        raise _Refuse("keyring_malformed") from None
    del raw
    try:
        doc = _json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_no_constants,
                          parse_int=_bounded_int)
    except _Refuse:
        raise
    except (ValueError, RecursionError):
        raise _Refuse("keyring_malformed") from None
    del text
    if type(doc) is not dict or set(doc) != _TOP_FIELDS or doc["schema"] != KEYRING_SCHEMA:
        raise _Refuse("keyring_malformed")
    items = doc["keys"]
    if type(items) is not list or not 1 <= len(items) <= MAX_KEYRING_ENTRIES:
        raise _Refuse("keyring_malformed")
    entries, key_ids = {}, set()
    for item in items:
        if type(item) is not dict or set(item) != _ENTRY_FIELDS:
            raise _Refuse("keyring_malformed")
        if any(type(item[name]) is not str for name in _STR_FIELDS) or type(item["not_after"]) is not int:
            raise _Refuse("keyring_malformed")
        material = _decode_material(item["material_b64"])
        if item["environment"] != environment:
            raise _Refuse("keyring_environment")
        if item["alg"] == ALG_ED25519:
            raise _Refuse("invalid_key")
        try:
            entry = KeyEntry(scanner_id=item["scanner_id"], key_id=item["key_id"], alg=item["alg"],
                             status=item["status"], environment=item["environment"],
                             not_after=item["not_after"], material=material)
        except KeyringError:
            raise _Refuse("invalid_key") from None
        del material
        if entry.environment == "production" and sebaverse_env != "production":  # defence in depth
            raise _Refuse("keyring_environment")
        ref = (entry.scanner_id, entry.key_id)
        if ref in entries or entry.key_id in key_ids:
            raise _Refuse("keyring_duplicate")
        entries[ref] = entry
        key_ids.add(entry.key_id)
    del doc, items
    return _MappingProxyType(entries)


def load_keyring(path, *, environment: str, sebaverse_env: str, euid: int | None = None, forbidden_roots,
                 trust_root: str = "/") -> _MappingProxyType:
    """Load a read-only `(scanner_id, key_id) -> KeyEntry` keyring or raise a content-free KeyringError.

    `forbidden_roots` is required and must be a non-empty iterable of absolute path strings/PathLikes.
    `trust_root` is test-only; production callers must not pass it.
    """
    code = None
    try:
        return _load_keyring(path, environment, sebaverse_env, euid, forbidden_roots, trust_root)
    except _Refuse as exc:
        code = exc.code
    except KeyringError as exc:
        code = exc.code
    except Exception:  # unexpected failure: fail closed without echoing anything
        code = "keyring_malformed"
    raise KeyringError(code)  # outside the except block: no __context__ / traceback frames with content


def load_keyring_or_empty(path, *, environment: str, sebaverse_env: str, euid: int | None = None,
                          forbidden_roots, trust_root: str = "/"):
    """Return `(keyring, None)` or `(empty keyring, code)`; only the fixed code is logged. `trust_root` is test-only."""
    try:
        return load_keyring(path, environment=environment, sebaverse_env=sebaverse_env, euid=euid,
                            forbidden_roots=forbidden_roots, trust_root=trust_root), None
    except KeyringError as exc:
        code = exc.code
    _logger.warning("scan_result_keyring_refused code=%s", code)
    return _MappingProxyType({}), code


def configured_keyring(env, *, forbidden_roots):
    """Default-disabled: no path setting -> `(empty, None, "keyring_unconfigured")` without touching the filesystem.

    `forbidden_roots` is required; empty or invalid -> `(empty, None, "keyring_path")` before any filesystem access.
    Otherwise `(keyring, key_environment, None)` on success or `(empty, None, code)` on refusal. Key bytes are
    never read from environment variables; only the path and the key-environment identifier are.
    """
    path = env.get(KEYRING_PATH_SETTING)
    if not path:
        return _MappingProxyType({}), None, "keyring_unconfigured"
    try:
        roots = _validate_forbidden_roots(forbidden_roots)
    except _Refuse as exc:
        code = exc.code
    else:
        code = None
    if code is not None:
        _logger.warning("scan_result_keyring_refused code=%s", code)
        return _MappingProxyType({}), None, code
    environment = env.get(KEY_ENVIRONMENT_SETTING, "")
    keyring, code = load_keyring_or_empty(path, environment=environment,
                                          sebaverse_env=env.get("SEBAVERSE_ENV", "production"),
                                          forbidden_roots=roots, trust_root=_CONFIGURED_TRUST_ROOT)
    return keyring, (environment if code is None else None), code
