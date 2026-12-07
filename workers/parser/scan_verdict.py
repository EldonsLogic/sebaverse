"""Typed scan verdict for the ingestion authority boundary (DEV-010, pure Python, no Django).

A `ScanVerdict` replaces the plain dict that `record_clean_scan` used to accept. It is an in-process type that
carries the scanner asset, the scanned source hash, the status, a definitions identity and a command digest.
The constructor only format-checks the two digests (64 lowercase hex); the digest reflects a validated clamscan
argument shape only when the verdict is built through `ScanVerdict.from_run`. Since AUTH-042 P3 (7 December 2026)
neither the broker (`service._process`) nor the authority bridge accepts a `ScanVerdict`: they accept only a
controller-signed result envelope (`workers/parser/scan_result_envelope.py`) whose digests equal a server-owned
registry row. The scanner controller builds verdicts only through `map_scan_run`. It is NOT a security boundary against hostile code in the same process and it
is NOT a malware clearance: only an independently qualified scanner may produce a `clean` verdict in production.
Nothing in this module runs a scanner.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import re

STATUSES = ("clean", "infected", "incomplete", "error", "stale")
_SHA256 = re.compile(r"[0-9a-f]{64}")
_SCANNER_ID = re.compile(r"[A-Za-z0-9._-]{1,96}")
_SIZE = re.compile(r"[1-9][0-9]{0,9}[KkMm]?")
_TIME = re.compile(r"[1-9][0-9]{0,8}")

# The single accepted clamscan flag shape (names fixed; only limit values and the database path vary).
REQUIRED_FLAGS = ("--alert-exceeds-max=yes", "--stdout")
VALUE_FLAGS = ("--database", "--max-filesize", "--max-scansize", "--max-scantime")


class ScanVerdictError(ValueError):
    """Content-free failure; never echoes argv, paths or scanner output."""


def clamscan_args_digest(argv) -> str:
    """Validate the clamscan argument shape and return a digest of its normalized form.

    Accepts exactly: the four value flags once each, `--alert-exceeds-max=yes`, `--stdout` and one target path,
    in any order. Rejects short options, repeated or extra flags (including --allmatch, --quiet, --infected,
    --remove, --move, --copy, --no-summary, --max-dir-recursion and any option not listed) and malformed values.
    The database path and target path are not part of the digest. `argv` must exclude the executable. Limit
    values must be positive integers (sizes may take a K/M suffix, case-normalised) but no ClamAV maximum is
    enforced. Paths only need a leading "/" and no NUL, so spaces, newlines and ".." pass: use list-argv exec,
    never a shell join. The digest identifies the command shape, not the binary, its version or defaults left
    unset on the command line.
    """
    if type(argv) not in (list, tuple) or not argv or any(type(a) is not str for a in argv):
        raise ScanVerdictError("invalid_command")
    flags: dict[str, str] = {}
    targets: list[str] = []
    for arg in argv:
        if arg.startswith("-"):
            if arg in REQUIRED_FLAGS:
                if arg in flags:
                    raise ScanVerdictError("invalid_command")
                flags[arg] = ""
                continue
            name, sep, value = arg.partition("=")
            if not sep or name not in VALUE_FLAGS or name in flags or not value:
                raise ScanVerdictError("invalid_command")
            if name == "--max-scantime":
                ok = _TIME.fullmatch(value)
            elif name == "--database":
                ok = value.startswith("/") and "\x00" not in value
            else:
                ok = _SIZE.fullmatch(value)
            if not ok:
                raise ScanVerdictError("invalid_command")
            flags[name] = value.upper() if name in ("--max-filesize", "--max-scansize") else value
        else:
            targets.append(arg)
    if (len(targets) != 1 or not targets[0].startswith("/") or "\x00" in targets[0]
            or set(flags) != set(REQUIRED_FLAGS) | set(VALUE_FLAGS)):
        raise ScanVerdictError("invalid_command")
    normalized = {k: ("<path>" if k == "--database" else v) for k, v in sorted(flags.items())}
    return hashlib.sha256(
        json.dumps(normalized, sort_keys=True, separators=(",", ":")).encode("ascii")
    ).hexdigest()


@dataclass(frozen=True, slots=True)
class ScanVerdict:
    scanner_id: str
    source_sha256: str
    status: str
    definitions_sha256: str
    scan_args_sha256: str

    def __post_init__(self) -> None:
        if (type(self.scanner_id) is not str or not _SCANNER_ID.fullmatch(self.scanner_id)
                or type(self.status) is not str or self.status not in STATUSES):
            raise ScanVerdictError("invalid_verdict")
        for value in (self.source_sha256, self.definitions_sha256, self.scan_args_sha256):
            if type(value) is not str or not _SHA256.fullmatch(value):
                raise ScanVerdictError("invalid_verdict")

    @classmethod
    def from_run(cls, *, scanner_id, source_sha256, status, definitions_sha256, argv) -> "ScanVerdict":
        """Build a verdict only after the clamscan argument shape validates."""
        return cls(scanner_id, source_sha256, status, definitions_sha256, clamscan_args_digest(argv))

    @property
    def is_clean(self) -> bool:
        return self.status == "clean"
