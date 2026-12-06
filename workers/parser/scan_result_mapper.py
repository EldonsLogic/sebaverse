"""Production scan-verdict controller: raw clamscan run facts -> typed `ScanVerdict` plus machine reasons.

Port of the AUTH-036 A3 host-side mapper (tools/proofs/scanner_a3.py; workers/ must not import tools/) with the
scanned command line bound: argv must pass `clamscan_args_digest` (so a run missing --alert-exceeds-max=yes or any
other required flag can never be clean), its single target must equal the expected input path and its
--max-filesize is the size limit applied to the input.

Fail closed: status is 'clean' only when no reason was recorded. Everything else maps to infected / incomplete /
error / stale (all representable in `ScanVerdict.STATUSES`; no gap). Where a `ScanVerdict` cannot be constructed at
all (invalid argv, or a missing/malformed source or definitions hash) `ScanRunResult.verdict` is None and the status
is 'error'; that result is never clean. Callers must use `ScanRunResult.verdict`, never a dict.

Not bound here: the caller must derive `definitions_observed` from the same database directory named by argv
--database, and --max-scansize / --max-scantime are validated for shape only, not interpreted.

This is a pure function: it runs no scanner, touches no files or network, and is not wired into the broker. It is
NOT a malware clearance or scanner qualification.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import hashlib
import json
import math
import re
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


@dataclass(frozen=True, slots=True)
class ScanRunResult:
    status: str
    reasons: tuple
    verdict: "ScanVerdict | None"

    @property
    def is_clean(self) -> bool:
        return self.status == "clean" and not self.reasons and type(self.verdict) is ScanVerdict \
            and self.verdict.status == "clean"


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


def _definitions_digest(observed):
    files = observed.get("files") if type(observed) is dict else None
    if type(files) is not dict or not files or not all(type(k) is str and _valid_sha(v) for k, v in files.items()):
        return None
    return hashlib.sha256(json.dumps(files, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def _classify(*, exit_code, stdout, stderr, timed_out, expected_path, input_size, max_filesize, claimed_sha256,
              sha256_before, sha256_after, definitions_observed, definitions_expected,
              max_definitions_age_seconds, clock) -> list:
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
        or not math.isfinite(max_definitions_age_seconds) or max_definitions_age_seconds <= 0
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

    if not (
        type(definitions_observed) is dict and type(definitions_expected) is dict
        and type(definitions_observed.get("files")) is dict and type(definitions_expected.get("files")) is dict
        and definitions_expected["files"]
        and all(_valid_sha(v) for v in definitions_expected["files"].values())
    ):
        bad("error", "definitions_identity_unknown")
    else:
        if definitions_observed["files"] != definitions_expected["files"]:
            bad("error", "definitions_hash_mismatch")
        created = _parse_iso_epoch(definitions_observed.get("created_at"))
        if created is None:
            bad("error", "definitions_created_at_invalid")
        else:
            try:
                age = clock() - created
            except Exception:  # noqa: BLE001 - injectable clock must not break fail-closed
                age = None
            if type(age) not in (int, float) or not math.isfinite(age):
                bad("error", "clock_failure")
            elif age < -60:
                bad("error", "definitions_created_in_future")
            elif age > max_definitions_age_seconds:
                bad("stale", "definitions_stale")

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
    definitions_observed=None,
    definitions_expected=None,
    max_definitions_age_seconds=MAX_DEFINITIONS_AGE_SECONDS,
    clock=time.time,
) -> ScanRunResult:
    """Fail-closed mapping of one clamscan run to a `ScanRunResult` (see module docstring)."""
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
        sha256_before=sha256_before, sha256_after=sha256_after, definitions_observed=definitions_observed,
        definitions_expected=definitions_expected, max_definitions_age_seconds=max_definitions_age_seconds,
        clock=clock)
    if not reasons:
        status = "clean"
    else:
        statuses = {s for s, _ in reasons}
        status = next(s for s in STATUS_PRIORITY if s in statuses)
    defs_sha = _definitions_digest(definitions_observed)
    verdict = None
    if facts is not None and _valid_sha(sha256_before) and defs_sha is not None:
        try:
            verdict = ScanVerdict.from_run(scanner_id=scanner_id, source_sha256=sha256_before, status=status,
                                           definitions_sha256=defs_sha, argv=argv)
        except ScanVerdictError:
            reasons.append(("error", "invalid_verdict_fields"))
            status, verdict = "error", None
    elif status == "clean":  # unreachable guard: clean implies valid argv, hash and definitions
        reasons.append(("error", "verdict_unconstructible"))
        status = "error"
    return ScanRunResult(status, tuple(r for _, r in reasons), verdict)
