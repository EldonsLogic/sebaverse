"""Production scan-verdict controller: raw clamscan run facts -> typed `ScanVerdict` plus machine reasons.

Port of the AUTH-036 A3 host-side mapper (tools/proofs/scanner_a3.py; workers/ must not import tools/) with the
scanned command line bound: argv must pass `clamscan_args_digest` (so a run missing --alert-exceeds-max=yes or any
other required flag can never be clean), its single target must equal the expected input path and its
--max-filesize is the size limit applied to the input.

Fail closed: status is 'clean' only when no reason was recorded. Everything else maps to infected / incomplete /
error / stale (all representable in `ScanVerdict.STATUSES`; no gap). Where a `ScanVerdict` cannot be constructed at
all (invalid argv, or a missing/malformed source or definitions hash) `ScanRunResult.verdict` is None and the status
is 'error'; that result is never clean. Callers must use `ScanRunResult.verdict`, never a dict.

Definitions binding. The launcher measures the signature directory with `measure_definitions(host_dir,
scan_path=..., created_at=...)` immediately before and after the scan and passes both `DefinitionsSnapshot`s. A
snapshot can only be minted by that function (sealed with a process-local secret; dicts, hand-built or copied
objects are refused as `definitions_not_measured`). `map_scan_run` then requires: both snapshots equal in files
(`definitions_drift`), argv carries exactly one --database whose value equals the snapshot `scan_path`
(`definitions_path_mismatch`), and the files equal the pinned `definitions_expected`. What IS bound: the regular-file
content of `host_dir` at the two measurement instants, and that the scanner was told to read `scan_path`. What is NOT
bound and stays a launcher contract: that the launcher actually mounts `host_dir` read-only at `scan_path` (mapping
host_dir -> scan_path is unverifiable here), that nothing changed between the measurements and the scanner's reads
beyond the before/after equality, and that the seal secret is not read by in-process hostile code.
--max-scansize / --max-scantime are validated for shape only, not interpreted.

Trust boundary: the runner-supplied run facts (exit code, stdout, stderr, timed_out, argv, before/after input
hashes, input size) are trusted facts from the launcher; only invocation binding (argv digest, target, --database),
the source hash, and the pinned definitions are controller-owned checks. `created_at` is launcher-asserted (not
derived from file mtimes), so freshness is only as honest as the launcher. `max_definitions_age_seconds` must be
finite, positive and at most 30 days (else `malformed_input`). `argv` is copied once at entry. An invalid
`scanner_id` yields verdict None; the status is kept if already non-clean (infected stays infected), else 'error'.

This is a pure function: it runs no scanner, touches no files or network, and is not wired into the broker. It is
NOT a malware clearance or scanner qualification.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import hashlib
import json
import math
import os
import posixpath
import re
import secrets
import stat
import time

from workers.parser.scan_verdict import ScanVerdict, ScanVerdictError, clamscan_args_digest

MAX_DEFINITIONS_AGE_SECONDS = 24 * 3600
STATUS_PRIORITY = ("infected", "error", "stale", "incomplete")
_SHA256_RE = re.compile(r"[0-9a-f]{64}")
SUSPECT_TEXT = re.compile(
    r"size limit|exceed|warning|error|can't|cannot|failed|fail|limit|time ?out|timed out|skipp|truncat|unsupported|"
    r"malformed|corrupt|encrypted|denied|not found|no such|unable",
    re.IGNORECASE,
)
SUMMARY_HEADER = "----------- SCAN SUMMARY -----------"
SUMMARY_LINE = re.compile(r"^([A-Za-z][A-Za-z ]*): (.*)$")
FILE_LINE = re.compile(r"^(?P<path>.+): (?P<result>OK|.+ FOUND)$")
KNOWN_SUMMARY_KEYS = {
    "Known viruses", "Engine version", "Scanned directories", "Scanned files", "Infected files", "Total errors",
    "Data scanned", "Data read", "Time", "Start Date", "End Date",
}
INT_SUMMARY_KEYS = ("Scanned files", "Infected files", "Total errors", "Scanned directories")
_SIZE_ARG = re.compile(r"([1-9][0-9]{0,9})([KkMm]?)")


MAX_DEFINITIONS_FILE_BYTES = 1 << 30
MAX_DEFINITIONS_FILES = 64
MAX_DEFINITIONS_TOTAL_BYTES = 2 << 30
MAX_DEFINITIONS_AGE_CAP_SECONDS = 30 * 24 * 3600
_SEAL_SECRET = secrets.token_bytes(32)
_MINT = object()


class DefinitionsMeasurementError(Exception):
    """The signature directory could not be measured safely."""


def _files_digest(files: dict) -> str:
    return hashlib.sha256(json.dumps(files, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def _seal(files_items, created_at, scan_path) -> str:
    payload = json.dumps([list(files_items), created_at, scan_path], separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(_SEAL_SECRET + payload).hexdigest()


class DefinitionsSnapshot:
    """Measured identity of a signature directory. Mintable only by `measure_definitions`."""

    __slots__ = ("_files", "created_at", "scan_path", "_seal_value")

    def __new__(cls, *args, **kwargs):
        if cls is not DefinitionsSnapshot or kwargs.get("_mint") is not _MINT:
            raise TypeError("DefinitionsSnapshot can only be created by measure_definitions()")
        return object.__new__(cls)

    def __init_subclass__(cls, **kw):
        raise TypeError("DefinitionsSnapshot cannot be subclassed")

    def __init__(self, files_items, created_at, scan_path, *, _mint=None):
        for name, value in (("_files", tuple(files_items)), ("created_at", created_at), ("scan_path", scan_path),
                            ("_seal_value", _seal(tuple(files_items), created_at, scan_path))):
            object.__setattr__(self, name, value)

    def __setattr__(self, name, value):
        raise AttributeError("DefinitionsSnapshot is immutable")

    def __delattr__(self, name):
        raise AttributeError("DefinitionsSnapshot is immutable")

    def __reduce__(self):
        raise TypeError("DefinitionsSnapshot cannot be copied or pickled")

    @property
    def files(self) -> dict:
        return dict(self._files)

    @property
    def files_sha256(self) -> str:
        return _files_digest(dict(self._files))

    def __repr__(self):
        return f"DefinitionsSnapshot(files={len(self._files)}, scan_path={self.scan_path!r})"


def _snapshot_valid(snap) -> bool:
    """True only for an untampered snapshot minted by `measure_definitions` in this process."""
    if type(snap) is not DefinitionsSnapshot:
        return False
    try:
        items, created, path, seal = snap._files, snap.created_at, snap.scan_path, snap._seal_value
        return (
            type(items) is tuple and items and all(
                type(i) is tuple and len(i) == 2 and type(i[0]) is str and _valid_sha(i[1]) for i in items)
            and _parse_iso_epoch(created) is not None and _scan_path_ok(path)
            and type(seal) is str and secrets.compare_digest(seal, _seal(items, created, path)))
    except Exception:  # noqa: BLE001 - unset slots / tampering
        return False


def _scan_path_ok(path) -> bool:
    return type(path) is str and path.startswith("/") and "\x00" not in path and path == posixpath.normpath(path) \
        and path != "/" and not path.startswith("//")


def measure_definitions(host_dir, *, scan_path, created_at, max_file_bytes=MAX_DEFINITIONS_FILE_BYTES,
                        max_files=MAX_DEFINITIONS_FILES,
                        max_total_bytes=MAX_DEFINITIONS_TOTAL_BYTES) -> DefinitionsSnapshot:
    """Hash every regular file in `host_dir` (each read once, size-bounded) into a sealed snapshot.

    `host_dir` is opened with O_DIRECTORY|O_NOFOLLOW and its entries are listed and opened relative to that
    descriptor (dir_fd, O_NOFOLLOW|O_NONBLOCK); each file's (dev, ino, size, mtime_ns) must be identical before and
    after it is read. Rejects (DefinitionsMeasurementError): relative/odd/'//'-prefixed `scan_path`, bad
    `created_at`, a `host_dir` that is a symlink or not a directory, symlinks, subdirectories or other non-regular
    entries, an empty directory, too many files, unreadable, oversized or changing files, and a total over
    `max_total_bytes`. Ordering is by file name. Runs no scanner and uses no network.

    `created_at` is launcher-asserted, not derived from file mtimes: freshness is only as honest as the launcher.
    """
    if not _scan_path_ok(scan_path):
        raise DefinitionsMeasurementError("scan_path must be a normalized absolute POSIX path")
    if _parse_iso_epoch(created_at) is None:
        raise DefinitionsMeasurementError("created_at must be a timezone-aware ISO-8601 string")
    if any(type(v) is not int or v <= 0 for v in (max_file_bytes, max_files, max_total_bytes)):
        raise DefinitionsMeasurementError("invalid limits")
    try:
        host = os.fspath(host_dir)
    except TypeError:
        raise DefinitionsMeasurementError("host_dir must be a path") from None
    if type(host) is not str or not os.path.isabs(host) or "\x00" in host:
        raise DefinitionsMeasurementError("host_dir must be an absolute path")
    try:
        dfd = os.open(host, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0))
    except OSError as exc:
        raise DefinitionsMeasurementError(f"cannot open host_dir: {type(exc).__name__}") from None
    try:
        try:
            with os.scandir(dfd) as it:
                entries = sorted(it, key=lambda e: e.name)
        except OSError as exc:
            raise DefinitionsMeasurementError(f"cannot list host_dir: {type(exc).__name__}") from None
        if not entries:
            raise DefinitionsMeasurementError("host_dir is empty")
        if len(entries) > max_files:
            raise DefinitionsMeasurementError("too many entries")
        items, grand_total = [], 0
        for entry in entries:
            name = entry.name
            try:
                if entry.is_symlink() or not entry.is_file(follow_symlinks=False):
                    raise DefinitionsMeasurementError(f"non-regular entry: {name}")
                fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0)
                             | getattr(os, "O_CLOEXEC", 0), dir_fd=dfd)
            except DefinitionsMeasurementError:
                raise
            except OSError as exc:
                raise DefinitionsMeasurementError(f"cannot open {name}: {type(exc).__name__}") from None
            try:
                st0 = os.fstat(fd)
                if not stat.S_ISREG(st0.st_mode):
                    raise DefinitionsMeasurementError(f"non-regular entry: {name}")
                digest, total = hashlib.sha256(), 0
                while True:
                    chunk = os.read(fd, 1 << 20)
                    if not chunk:
                        break
                    total += len(chunk)
                    grand_total += len(chunk)
                    if total > max_file_bytes:
                        raise DefinitionsMeasurementError(f"file too large: {name}")
                    if grand_total > max_total_bytes:
                        raise DefinitionsMeasurementError("definitions total too large")
                    digest.update(chunk)
                st1 = os.fstat(fd)
            except DefinitionsMeasurementError:
                raise
            except OSError as exc:
                raise DefinitionsMeasurementError(f"cannot read {name}: {type(exc).__name__}") from None
            finally:
                os.close(fd)
            key = lambda st: (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns)  # noqa: E731
            if key(st0) != key(st1) or total != st1.st_size:
                raise DefinitionsMeasurementError(f"file changed while measuring: {name}")
            items.append((name, digest.hexdigest()))
    finally:
        os.close(dfd)
    return DefinitionsSnapshot(tuple(items), created_at, scan_path, _mint=_MINT)


def _database_values(argv):
    if type(argv) is not list:
        return None
    return [a[len("--database="):] if a.startswith("--database=") else a for a in argv
            if type(a) is str and (a == "--database" or a.startswith("--database"))]


@dataclass(frozen=True, slots=True)
class ScanRunResult:
    status: str
    reasons: tuple
    verdict: "ScanVerdict | None"

    @property
    def is_clean(self) -> bool:
        return self.status == "clean" and not self.reasons and type(self.verdict) is ScanVerdict \
            and self.verdict.status == "clean"


def _finite(value) -> bool:
    try:
        return math.isfinite(value)
    except (OverflowError, TypeError, ValueError):
        return False


def _valid_sha(value) -> bool:
    return type(value) is str and _SHA256_RE.fullmatch(value) is not None


def _parse_iso_epoch(value):
    if type(value) is not str:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return None if parsed.tzinfo is None else parsed.timestamp()


def parse_clamscan_output(stdout: str) -> dict:
    """Split clamscan stdout into file lines, summary fields and non-summary text lines. Pure, never raises."""
    body, summary, duplicate_keys, in_summary = [], {}, [], False
    for raw in stdout.splitlines():
        line = raw.rstrip("\r")
        if line.strip() == SUMMARY_HEADER:
            in_summary = True
            continue
        if not line.strip():
            continue
        if in_summary:
            m = SUMMARY_LINE.match(line)
            if m and m.group(1) in KNOWN_SUMMARY_KEYS:
                if m.group(1) in summary:
                    duplicate_keys.append(m.group(1))
                summary[m.group(1)] = m.group(2).strip()
                continue
        body.append(line)
    return {"body": body, "summary": summary, "has_summary": in_summary, "duplicate_keys": duplicate_keys}


def _argv_facts(argv):
    """Return (target, max_filesize_bytes) for an argv that validates, else None."""
    try:
        clamscan_args_digest(argv)
    except ScanVerdictError:
        return None
    target = next(a for a in argv if not a.startswith("-"))
    raw = next(a for a in argv if a.startswith("--max-filesize=")).partition("=")[2]
    m = _SIZE_ARG.fullmatch(raw)
    mult = {"": 1, "k": 1024, "m": 1024 * 1024}[m.group(2).lower()]
    return target, int(m.group(1)) * mult


def _classify(*, exit_code, stdout, stderr, timed_out, expected_path, input_size, max_filesize, claimed_sha256,
              sha256_before, sha256_after, definitions_before, definitions_after,
              definitions_expected, argv, max_definitions_age_seconds, clock) -> list:
    reasons: list = []

    def bad(status, reason):
        reasons.append((status, reason))

    if (
        type(stdout) is not str or type(stderr) is not str
        or not (exit_code is None or type(exit_code) is int)
        or type(timed_out) is not bool
        or type(expected_path) is not str or not expected_path
        or type(input_size) is not int or input_size < 0
        or type(max_definitions_age_seconds) not in (int, float)
        or not _finite(max_definitions_age_seconds) or max_definitions_age_seconds <= 0
        or max_definitions_age_seconds > MAX_DEFINITIONS_AGE_CAP_SECONDS
        or not callable(clock)
    ):
        return [("error", "malformed_input")]

    if timed_out:
        bad("incomplete", "timeout")
    if exit_code is None:
        if not timed_out:
            bad("error", "no_exit_code")
    elif exit_code == 1:
        pass
    elif exit_code != 0:
        bad("error", f"exit_code_{exit_code}")

    parsed = parse_clamscan_output(stdout)
    body, summary = parsed["body"], parsed["summary"]
    if stderr.strip():
        bad("incomplete", "stderr_not_empty")
    body_for_text = []
    for line in body:
        m = FILE_LINE.match(line)
        body_for_text.append(m.group("result") if m else line)
    if SUSPECT_TEXT.search("\n".join(body_for_text) + "\n" + stderr):
        bad("incomplete", "warning_or_limit_text")

    file_lines = [FILE_LINE.match(line) for line in body]
    found_line = False
    limit_alert_only = False
    if len(body) != 1 or file_lines[0] is None:
        bad("incomplete", "file_line_count_or_shape")
        if any(m and m.group("result").endswith("FOUND") for m in file_lines):
            found_line = True
            bad("infected", "found_line_present")
    else:
        match = file_lines[0]
        if match.group("path") != expected_path:
            bad("error", "file_line_path_mismatch")
        result = match.group("result")
        if result != "OK":
            found_line = True
            if result[: -len(" FOUND")].startswith("Heuristics.Limits.Exceeded"):
                limit_alert_only = True
                bad("incomplete", "limit_exceeded_alert")
            else:
                bad("infected", "signature_found")
    if exit_code == 1 and not found_line:
        bad("error", "exit_one_without_found_line")
    if exit_code == 0 and (limit_alert_only or any(s == "infected" for s, _ in reasons)):
        bad("error", "found_line_with_exit_zero")

    if not parsed["has_summary"]:
        bad("incomplete", "summary_missing")
    else:
        if parsed["duplicate_keys"]:
            bad("error", "summary_duplicate_field")
        numbers: dict = {}
        for key in INT_SUMMARY_KEYS:
            if key in summary:
                if re.fullmatch(r"[0-9]+", summary[key]):
                    numbers[key] = int(summary[key])
                else:
                    bad("error", f"summary_malformed_{key.lower().replace(' ', '_')}")
        if "Scanned files" not in summary:
            bad("incomplete", "summary_scanned_files_missing")
        elif numbers.get("Scanned files") != 1:
            bad("incomplete", "scanned_files_not_one")
        if "Infected files" not in summary:
            bad("incomplete", "summary_infected_files_missing")
        elif numbers.get("Infected files", 0) != 0:
            if limit_alert_only and numbers.get("Infected files") == 1:
                bad("incomplete", "infected_files_counts_limit_alert")
            else:
                bad("infected", "infected_files_nonzero")
        if numbers.get("Total errors", 0) != 0:
            bad("error", "total_errors_nonzero")

    if max_filesize is not None and input_size > max_filesize:
        bad("incomplete", "input_over_max_filesize")

    if not (_snapshot_valid(definitions_before) and _snapshot_valid(definitions_after)):
        bad("error", "definitions_not_measured")
        measured = False
    else:
        measured = True
        if definitions_before.files != definitions_after.files:
            bad("error", "definitions_drift")
        if definitions_before.scan_path != definitions_after.scan_path:
            bad("error", "definitions_path_mismatch")
        dbs = _database_values(argv)
        if dbs is None or len(dbs) != 1 or dbs[0] != definitions_before.scan_path:
            if "definitions_path_mismatch" not in [r for _, r in reasons]:
                bad("error", "definitions_path_mismatch")
    if not (
        type(definitions_expected) is dict and type(definitions_expected.get("files")) is dict
        and definitions_expected["files"]
        and all(type(k) is str and _valid_sha(v) for k, v in definitions_expected["files"].items())
    ):
        bad("error", "definitions_identity_unknown")
    elif measured and definitions_before.files != definitions_expected["files"]:
        bad("error", "definitions_hash_mismatch")
    if measured:
        for snap in (definitions_before, definitions_after):
            created = _parse_iso_epoch(snap.created_at)
            try:
                age = clock() - created
            except Exception:  # noqa: BLE001 - injectable clock must not break fail-closed
                age = None
            if type(age) not in (int, float) or not _finite(age):
                bad("error", "clock_failure")
            elif age < -60:
                bad("error", "definitions_created_in_future")
            elif age > max_definitions_age_seconds:
                bad("stale", "definitions_stale")
        seen = []
        reasons[:] = [r for r in reasons if not (r in seen or seen.append(r))]

    if not (_valid_sha(claimed_sha256) and _valid_sha(sha256_before) and _valid_sha(sha256_after)):
        bad("error", "input_hash_missing_or_malformed")
    elif not (claimed_sha256 == sha256_before == sha256_after):
        bad("error", "input_hash_mismatch")
    return reasons


def map_scan_run(
    *,
    scanner_id,
    exit_code,
    stdout,
    stderr,
    timed_out=False,
    argv,
    expected_path,
    input_size,
    claimed_sha256=None,
    sha256_before=None,
    sha256_after=None,
    definitions_before=None,
    definitions_after=None,
    definitions_expected=None,
    max_definitions_age_seconds=MAX_DEFINITIONS_AGE_SECONDS,
    clock=time.time,
) -> ScanRunResult:
    """Fail-closed mapping of one clamscan run to a `ScanRunResult` (see module docstring)."""
    if type(argv) in (list, tuple):  # snapshot once: validation, digest and verdict must see the same args
        argv = list(argv)
    facts = _argv_facts(argv)
    reasons: list = []
    if facts is None:
        reasons.append(("error", "invalid_command"))
        target, max_filesize = None, None
    else:
        target, max_filesize = facts
        if type(expected_path) is not str or target != expected_path:
            reasons.append(("error", "argv_target_mismatch"))
    reasons += _classify(
        exit_code=exit_code, stdout=stdout, stderr=stderr, timed_out=timed_out, expected_path=expected_path,
        input_size=input_size, max_filesize=max_filesize, claimed_sha256=claimed_sha256,
        sha256_before=sha256_before, sha256_after=sha256_after, definitions_before=definitions_before,
        definitions_after=definitions_after, definitions_expected=definitions_expected, argv=argv,
        max_definitions_age_seconds=max_definitions_age_seconds,
        clock=clock)
    if not reasons:
        status = "clean"
    else:
        statuses = {s for s, _ in reasons}
        status = next(s for s in STATUS_PRIORITY if s in statuses)
    defs_sha = definitions_before.files_sha256 \
        if _snapshot_valid(definitions_before) and _snapshot_valid(definitions_after) else None
    verdict = None
    if facts is not None and _valid_sha(sha256_before) and defs_sha is not None:
        try:
            verdict = ScanVerdict.from_run(scanner_id=scanner_id, source_sha256=sha256_before, status=status,
                                           definitions_sha256=defs_sha, argv=argv)
        except ScanVerdictError:
            # No typed verdict can be built (e.g. invalid scanner_id), but a non-clean status already earned is
            # kept (an infected run stays 'infected' with its signature reason, verdict None); only a would-be
            # clean run is downgraded to 'error'.
            reasons.append(("error", "invalid_verdict_fields"))
            verdict = None
            if status == "clean":
                status = "error"
    elif status == "clean":  # unreachable guard: clean implies valid argv, hash and definitions
        reasons.append(("error", "verdict_unconstructible"))
        status = "error"
    return ScanRunResult(status, tuple(r for _, r in reasons), verdict)
