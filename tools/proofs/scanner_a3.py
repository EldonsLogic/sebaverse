"""AUTH-036 scanner Unit A3: binary identity check, restricted authored-data clamscan cases, host-side verdict mapper.

Scope (AUTH-036): clamscan runs ONLY with hand-authored test signatures against authored synthetic fixtures, on
--network none. No official database, no freshclam, no download. Results show fail-closed wiring behaviour and engine
execution on authored data only; they are NOT detection-quality evidence and never state the scanner is qualified.

The EICAR test string is assembled at runtime from split pieces and never appears as one literal in this source.

AUTH-042 P1 (prepared, NOT executed): `BoundScanLauncher` is the controller-side launcher that owns the run facts it
can (image ID, binary digests, definitions copy and measurement, input copy, argv, pipes, exit status, cleanup) and
`make_scan_run_runner` wires it into `ScannerController.attest_scan_run`. It has no default runner: a caller must
inject one, and nothing in this repository runs it against Docker. The AUTH-036 `run_cases` path below is historical
evidence and unchanged.
"""

from __future__ import annotations

import argparse
import dataclasses
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from infra.scanner.synthetic_fixtures import (  # noqa: E402
    CLEAN_CANDIDATE_FILENAME,
    DETECTION_TARGET_FILENAME,
    build_synthetic_fixture_bundle,
)
from workers.parser.scan_result_mapper import (  # noqa: E402
    DefinitionsMeasurementError,
    measure_definitions,
)

DEFAULT_OUT = ROOT / "work/scanner-a3"
EXPECTED_JSON = ROOT / "development/evidence/scanner-a2-run-47560170696/embedded-components.json"
EXPECTED_AUTHORITY = "AUTH-036"
IMAGE_TAG = "sebaverse-scanner-a3:candidate"

# Pinned copies of embedded-components.json 'file_sha256' (A2 run 47560170696); a test also compares them to the JSON.
EXPECTED_BINARY_SHA256 = {
    "usr/bin/clambc": "cf158521e57edf618a5485a53cccbdc8c5e45a54fc7cd533fb27111d2dbf5626",
    "usr/bin/clamscan": "09d2796668917992f6e24d8eac1056f37842a16c966d79657bfda1be68bfbf1f",
    "usr/bin/freshclam": "5cd5512aa81d9aed57f922b4b1d39fa34b02fd7d17fd4d4256ce2b7cb8014386",
    "usr/bin/sigtool": "be437044d0c0e0b45852b83ff316016e4cd569481991158606c7f33add7c7aec",
    "usr/lib/libclamav.so.12.0.3": "14ee6d9b1d89a1eadb55d5dcfa30602f248e39742f9ff19f4d44d0544ffd9105",
}

MAX_DEFINITIONS_AGE_SECONDS = 24 * 3600
MAX_CAPTURE = 8192
SHA256_RE = re.compile(r"[0-9a-f]{64}")
VERDICT_SCHEMA = "sebaverse.scan-verdict.v1"
STATUS_PRIORITY = ("infected", "error", "stale", "incomplete")

CLAMSCAN_LIMIT_ARGS = (
    "--max-filesize=1M",
    "--max-scansize=1M",
    "--max-scantime=5000",
    "--alert-exceeds-max=yes",
    "--stdout",
)

DOCKER_RESTRICTIONS = (
    "--network", "none",
    "--read-only",
    "--cap-drop", "ALL",
    "--security-opt", "no-new-privileges",
    "--pids-limit", "64",
    "--memory", "512m",
    "--cpus", "1",
    "--user", "65534:65534",
    "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",
    "--entrypoint", "/usr/bin/clamscan",
)

# Any of these anywhere in stdout/stderr (outside recognised summary lines) prevents a clean verdict.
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


# ---------------------------------------------------------------- fixtures

def _eicar() -> bytes:
    """Standard antivirus test string, assembled at runtime so no single literal exists in the repository."""
    pieces = (
        "X5O!P%@AP[4\\PZX54(P^)7CC)7}$",
        "EI", "CAR-STAND", "ARD-ANTI", "VIRUS-TEST-", "FILE!$H+H*",
    )
    return "".join(pieces).encode("ascii")


MARKER = b"SEBAVERSE-A3-TEST-RULE-MARKER-7f3a9c41"
NDB_SIGNATURE_NAME = "Sebaverse.TestOnly.A3Marker"
EICAR_HDB_NAME = "Sebaverse.TestOnly.A3RuntimeEicar"
HDB_FILENAME = "a3-authored.hdb"
NDB_FILENAME = "a3-authored.ndb"
INPUT_FILES = {
    "clean": "clean.pdf",
    "target": "target.pdf",
    "eicar": "runtime-eicar.bin",
    "marker": "test-rule.txt",
    "large": "large.bin",
}
ABSENT_INPUT = "absent.bin"


def materialize_fixtures(base: Path, clock=time.time) -> dict:
    """Write fixtures and authored signature sets under `base`; return metadata (paths, hashes, identity).

    Directories are 0755 and files 0644 so the non-root container user can read the bind mounts.
    """
    base = Path(base)
    dirs = {name: base / name for name in ("in", "sigs", "sigs-empty", "sigs-corrupt")}
    for d in dirs.values():
        d.mkdir(parents=True, exist_ok=True)
        d.chmod(0o755)
    bundle = build_synthetic_fixture_bundle()
    by_name = {a.filename: a.content for a in bundle.artifacts}
    clean = by_name[CLEAN_CANDIDATE_FILENAME]
    target = by_name[DETECTION_TARGET_FILENAME]
    eicar = _eicar()
    large = b"SEBAVERSE-A3-AUTHORED-OVERSIZE-FIXTURE\n" + b"\x00" * (3 * 1024 * 1024)
    inputs = {
        INPUT_FILES["clean"]: clean,
        INPUT_FILES["target"]: target,
        INPUT_FILES["eicar"]: eicar,
        INPUT_FILES["marker"]: b"authored plain text\n" + MARKER + b"\nend\n",
        INPUT_FILES["large"]: large,
    }
    hdb = (
        f"{hashlib.md5(target, usedforsecurity=False).hexdigest()}:{len(target)}:{by_name_rule_name(bundle)}\n"
        f"{hashlib.md5(eicar, usedforsecurity=False).hexdigest()}:{len(eicar)}:{EICAR_HDB_NAME}\n"
    ).encode("ascii")
    ndb = f"{NDB_SIGNATURE_NAME}:0:*:{MARKER.hex()}\n".encode("ascii")
    for name, data in inputs.items():
        _write(dirs["in"] / name, data)
    sigs = {HDB_FILENAME: hdb, NDB_FILENAME: ndb}
    for name, data in sigs.items():
        _write(dirs["sigs"] / name, data)
    _write(dirs["sigs-corrupt"] / "corrupt.hdb", b"this is not a signature database\x00\xff\xfe\n:::\n")
    identity = definitions_identity(dirs["sigs"], created_at=datetime.fromtimestamp(clock(), timezone.utc).isoformat())
    return {
        "dirs": {k: str(v) for k, v in dirs.items()},
        "input_sha256": {n: hashlib.sha256(d).hexdigest() for n, d in inputs.items()},
        "input_sizes": {n: len(d) for n, d in inputs.items()},
        "definitions": identity,
    }


def by_name_rule_name(bundle) -> str:
    """Signature name the existing authored .hdb rule uses (read from the fixture module's rule bytes)."""
    rule = next(a.content for a in bundle.artifacts if a.filename.endswith(".hdb"))
    return rule.decode("ascii").strip().split(":")[2]


def _write(path: Path, data: bytes) -> None:
    path.write_bytes(data)
    path.chmod(0o644)


def sha256_file(path: Path) -> str | None:
    path = Path(path)
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def definitions_identity(sigs_dir: Path, created_at: str) -> dict:
    sigs_dir = Path(sigs_dir)
    files = {p.name: sha256_file(p) for p in sorted(sigs_dir.iterdir()) if p.is_file()} if sigs_dir.is_dir() else {}
    return {"files": files, "created_at": created_at}


# ---------------------------------------------------------------- verdict mapper

def _parse_iso_epoch(value) -> float | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.timestamp()


def _valid_sha(value) -> bool:
    return isinstance(value, str) and SHA256_RE.fullmatch(value) is not None


def parse_clamscan_output(stdout: str) -> dict:
    """Split clamscan stdout into file lines, summary fields and non-summary text lines. Pure, never raises."""
    body: list[str] = []
    summary: dict[str, str] = {}
    duplicate_keys: list[str] = []
    in_summary = False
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


def map_scan_result(
    *,
    exit_code,
    stdout,
    stderr,
    timed_out=False,
    expected_path=None,
    input_size=None,
    max_filesize=1024 * 1024,
    claimed_sha256=None,
    sha256_before=None,
    sha256_after=None,
    definitions_observed=None,
    definitions_expected=None,
    max_definitions_age_seconds=MAX_DEFINITIONS_AGE_SECONDS,
    clock=time.time,
) -> dict:
    """Host-side fail-closed verdict. status == 'clean' ONLY if every positive condition holds.

    NOTE: the mapper does not bind the scanned command line (e.g. --alert-exceeds-max=yes); bind it when wiring into
    ingestion.

    Everything else maps to infected / incomplete / error / stale with machine reasons; any malformed or unknown
    input shape yields status 'error'.
    """
    reasons: list[tuple[str, str]] = []

    def bad(status: str, reason: str) -> None:
        reasons.append((status, reason))

    def finish() -> dict:
        if not reasons:
            return {"schema": VERDICT_SCHEMA, "status": "clean", "clean": True, "reasons": []}
        statuses = {s for s, _ in reasons}
        status = next(s for s in STATUS_PRIORITY if s in statuses)
        return {
            "schema": VERDICT_SCHEMA,
            "status": status,
            "clean": False,
            "reasons": [r for _, r in reasons],
        }

    # Shape validation: anything unexpected fails closed.
    if (
        not isinstance(stdout, str) or not isinstance(stderr, str)
        or isinstance(exit_code, bool) or not (exit_code is None or isinstance(exit_code, int))
        or not isinstance(timed_out, bool)
        or not isinstance(expected_path, str) or not expected_path
        or not isinstance(input_size, int) or isinstance(input_size, bool) or input_size < 0
        or not isinstance(max_filesize, int) or isinstance(max_filesize, bool) or max_filesize <= 0
        or not isinstance(max_definitions_age_seconds, (int, float)) or isinstance(max_definitions_age_seconds, bool)
        or max_definitions_age_seconds < 0
        or not callable(clock)
    ):
        bad("error", "malformed_input")
        return finish()

    if timed_out:
        bad("incomplete", "timeout")
    if exit_code is None:
        if not timed_out:
            bad("error", "no_exit_code")
    elif exit_code == 1:
        pass  # evaluated below from FOUND lines
    elif exit_code != 0:
        bad("error", f"exit_code_{exit_code}")

    parsed = parse_clamscan_output(stdout)
    body = parsed["body"]
    summary = parsed["summary"]

    if stderr.strip():
        bad("incomplete", "stderr_not_empty")
    # The file line's own path is ignored by the text check; everything else is scanned.
    body_for_text = []
    for line in body:
        m = FILE_LINE.match(line)
        body_for_text.append(m.group("result") if m else line)
    if SUSPECT_TEXT.search("\n".join(body_for_text) + "\n" + stderr):
        bad("incomplete", "warning_or_limit_text")

    file_lines = [FILE_LINE.match(l) for l in body]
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
            signature = result[: -len(" FOUND")]
            found_line = True
            if signature.startswith("Heuristics.Limits.Exceeded"):
                # clamscan reports a limit alert as a FOUND line and counts it under "Infected files"; it is an
                # incomplete scan, not a detection. A real signature on the same single file line cannot occur.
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
        numbers: dict[str, int] = {}
        for key in INT_SUMMARY_KEYS:
            if key in summary:
                if re.fullmatch(r"\d+", summary[key]):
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
        # clamscan prints 'Total errors' only when errors occurred; absence together with exit 0 means zero.
        if numbers.get("Total errors", 0) != 0:
            bad("error", "total_errors_nonzero")

    if input_size > max_filesize:
        bad("incomplete", "input_over_max_filesize")

    # Definitions identity: pinned authored set plus freshness.
    if not (
        isinstance(definitions_observed, dict) and isinstance(definitions_expected, dict)
        and isinstance(definitions_observed.get("files"), dict) and isinstance(definitions_expected.get("files"), dict)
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
            if age is None:
                bad("error", "clock_failure")
            elif age < -60:
                bad("error", "definitions_created_in_future")
            elif age > max_definitions_age_seconds:
                bad("stale", "definitions_stale")

    if not (_valid_sha(claimed_sha256) and _valid_sha(sha256_before) and _valid_sha(sha256_after)):
        bad("error", "input_hash_missing_or_malformed")
    elif not (claimed_sha256 == sha256_before == sha256_after):
        bad("error", "input_hash_mismatch")

    return finish()


class CountingParser:
    """Test/harness helper wrapping a parser callable with an invocation counter."""

    def __init__(self, fn=None):
        self.fn = fn or (lambda _data: "parsed")
        self.calls = 0

    def __call__(self, data=None):
        self.calls += 1
        return self.fn(data)


def release_to_parser(verdict, parser_callable, payload=None) -> dict:
    """HARNESS-LEVEL release gate (AUTH-036 unit only; wiring into backend/modules/ingestion is a later unit).

    Invokes `parser_callable` only when `verdict` is a mapper-produced clean verdict (schema, status 'clean',
    clean True, no reasons). Any other shape or verdict releases zero parser invocations.
    """
    ok = (
        isinstance(verdict, dict)
        and verdict.get("schema") == VERDICT_SCHEMA
        and verdict.get("status") == "clean"
        and verdict.get("clean") is True
        and verdict.get("reasons") == []
        and callable(parser_callable)
    )
    if not ok:
        return {"released": False, "result": None}
    return {"released": True, "result": parser_callable(payload)}


# ---------------------------------------------------------------- docker commands

def build_scan_command(image: str, name: str, fixtures_dir, sigs_dir, clamscan_args) -> list[str]:
    """Exact restricted `docker run` argv. No env, no network, no freshclam, no update."""
    return [
        "docker", "run", "--rm", "--name", name,
        *DOCKER_RESTRICTIONS,
        "-v", f"{fixtures_dir}:/in:ro",
        "-v", f"{sigs_dir}:/sigs:ro",
        image,
        *clamscan_args,
    ]


def clamscan_args_for(database: str, target: str) -> list[str]:
    return [f"--database={database}", *CLAMSCAN_LIMIT_ARGS, target]


def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return str(value)


def _docker_run(runner, cmd, timeout):
    """Return (exit_code, stdout, stderr, timed_out, duration)."""
    start = time.monotonic()
    try:
        proc = runner(cmd, capture_output=True, text=True, timeout=timeout)
        return proc.returncode, _text(proc.stdout), _text(proc.stderr), False, time.monotonic() - start
    except subprocess.TimeoutExpired as exc:
        return None, _text(exc.stdout), _text(exc.stderr), True, time.monotonic() - start


def _force_remove(runner, name: str) -> None:
    try:
        runner(["docker", "rm", "-f", name], capture_output=True, text=True, timeout=60)
    except Exception:  # noqa: BLE001 - final docker ps assertion catches leftovers
        pass


def _settle(runner, names, ps_filter, sleep=None, monotonic=None, budget: float = 12.0, interval: float = 0.5,
            quiet: float = 3.0) -> None:
    """Remove containers until none match for `quiet` seconds (and >= 6 consecutive probes at 0.5 s).

    After a client-side timeout the daemon may still create the container later, so absence must persist.
    Raises RuntimeError if that is not reached within `budget` seconds.
    """
    sleep = sleep or time.sleep
    monotonic = monotonic or time.monotonic
    needed = max(2, int(quiet / interval + 0.999))
    start = monotonic()
    quiet_since = None
    absent_in_a_row = 0
    while True:
        try:
            for name in names:
                runner(["docker", "rm", "-f", name], capture_output=True, text=True, timeout=60)
            probe = runner(["docker", "ps", "-aq", "--filter", ps_filter],
                           capture_output=True, text=True, timeout=60)
            present = probe.returncode != 0 or bool(_text(probe.stdout).strip())
        except Exception:  # noqa: BLE001 - treat as still present
            present = True
        now = monotonic()
        if present:
            absent_in_a_row, quiet_since = 0, None
        else:
            absent_in_a_row += 1
            quiet_since = now if quiet_since is None else quiet_since
            if absent_in_a_row >= needed and now - quiet_since >= quiet:
                return
        if now - start >= budget:
            raise RuntimeError(f"containers {list(names)} still present or not quiet after cleanup budget")
        sleep(interval)


def _settle_remove(runner, name: str, sleep=None, monotonic=None, **kw) -> None:
    _settle(runner, [name], f"name=^/{name}$", sleep=sleep, monotonic=monotonic, **kw)


def _settle_all(runner, names, sleep=None, monotonic=None, **kw) -> None:
    """Final pass over every container name this run used, before the global `docker ps -aq` assertion."""
    _settle(runner, sorted(set(names)), "name=^/sebaverse-a3-", sleep=sleep, monotonic=monotonic, **kw)


# ---------------------------------------------------------------- cases

def build_cases() -> list[dict]:
    t = {"incomplete", "error"}
    return [
        {"id": "clean_pdf", "input": INPUT_FILES["clean"], "sigs": "sigs", "expected": {"clean"}},
        {"id": "outer_timeout", "input": INPUT_FILES["clean"], "sigs": "sigs", "expected": {"incomplete"},
         "timeout": 0.05},
        {"id": "hdb_detection_target_pdf", "input": INPUT_FILES["target"], "sigs": "sigs", "expected": {"infected"},
         "signature": by_name_rule_name(build_synthetic_fixture_bundle())},
        {"id": "hdb_runtime_eicar", "input": INPUT_FILES["eicar"], "sigs": "sigs", "expected": {"infected"},
         "signature": EICAR_HDB_NAME},
        {"id": "ndb_marker_file", "input": INPUT_FILES["marker"], "sigs": "sigs", "expected": {"infected"},
         "signature": NDB_SIGNATURE_NAME},
        {"id": "over_limit_file", "input": INPUT_FILES["large"], "sigs": "sigs", "expected": {"incomplete", "error"}},
        {"id": "db_dir_missing", "observed_only": True, "input": INPUT_FILES["clean"], "sigs": "sigs", "database": "/sigs-does-not-exist",
         "observed_defs": "none", "expected": {"error"}},
        {"id": "db_dir_empty", "observed_only": True, "input": INPUT_FILES["clean"], "sigs": "sigs-empty", "expected": {"error"}},
        {"id": "db_corrupt", "observed_only": True, "input": INPUT_FILES["clean"], "sigs": "sigs-corrupt", "expected": {"error"}},
        {"id": "input_nonexistent", "observed_only": True, "input": ABSENT_INPUT, "sigs": "sigs", "expected": {"error"}},
    ]


def run_case(case: dict, *, image: str, meta: dict, runner=None, clock=time.time, default_timeout=60,
             sleep=None) -> dict:
    runner = runner or subprocess.run
    dirs = meta["dirs"]
    name = f"sebaverse-a3-{case['id'].replace('_', '-')}-{uuid.uuid4().hex[:8]}"
    input_name = case["input"]
    host_input = Path(dirs["in"]) / input_name
    before = sha256_file(host_input)
    cmd = build_scan_command(
        image, name, dirs["in"], dirs[case["sigs"]],
        clamscan_args_for(case.get("database", "/sigs"), f"/in/{input_name}"),
    )
    try:
        exit_code, out, err, timed_out, duration = _docker_run(runner, cmd, case.get("timeout", default_timeout))
    except BaseException:
        _force_remove(runner, name)
        raise
    if timed_out:
        _settle_remove(runner, name, sleep=sleep)
    else:
        _force_remove(runner, name)
    after = sha256_file(host_input)
    if case.get("observed_defs") == "none":
        observed = {"files": {}, "created_at": meta["definitions"]["created_at"]}
    else:
        observed = definitions_identity(Path(dirs[case["sigs"]]), meta["definitions"]["created_at"])
    verdict = map_scan_result(
        exit_code=exit_code, stdout=out, stderr=err, timed_out=timed_out,
        expected_path=f"/in/{input_name}",
        input_size=host_input.stat().st_size if host_input.is_file() else 0,
        claimed_sha256=meta["input_sha256"].get(input_name),
        sha256_before=before, sha256_after=after,
        definitions_observed=observed, definitions_expected=meta["definitions"],
        clock=clock,
    )
    signature_ok = case.get("signature") is None or case["signature"] in out
    ok = verdict["status"] in case["expected"] and signature_ok
    gate = CountingParser()
    released = release_to_parser(verdict, gate)["released"]
    ok = ok and (released == (verdict["status"] == "clean")) and gate.calls == (1 if released else 0)
    return {
        "case": case["id"],
        "container_name": name,
        "command": cmd,
        "expected_statuses": sorted(case["expected"]),
        "expected_signature": case.get("signature"),
        "exit_code": exit_code,
        "observed_exit_code": exit_code,
        "observed_only": bool(case.get("observed_only")),
        "timed_out": timed_out,
        "duration_seconds": round(duration, 3),
        "stdout": out[:MAX_CAPTURE],
        "stderr": err[:MAX_CAPTURE],
        "input_sha256_before": before,
        "input_sha256_after": after,
        "verdict": verdict,
        "parser_invocations": gate.calls,
        "ok": ok,
    }


def run_version_probe(image: str, runner=None, sleep=None) -> dict:
    runner = runner or subprocess.run
    name = f"sebaverse-a3-version-{uuid.uuid4().hex[:8]}"
    # Same restrictions as scan cases; bind sources are empty temp dirs because --version needs no inputs.
    with tempfile.TemporaryDirectory() as tmp:
        cmd = build_scan_command(image, name, tmp, tmp, ["--version"])
        try:
            exit_code, out, err, timed_out, duration = _docker_run(runner, cmd, 60)
        except BaseException:
            _force_remove(runner, name)
            raise
        if timed_out:
            _settle_remove(runner, name, sleep=sleep)
        else:
            _force_remove(runner, name)
    return {
        "container_name": name, "mount_source": tmp,
        "command": cmd, "exit_code": exit_code, "stdout": out[:MAX_CAPTURE], "stderr": err[:MAX_CAPTURE],
        "timed_out": timed_out, "duration_seconds": round(duration, 3),
        "ok": exit_code == 0 and out.startswith("ClamAV"),
    }


def docker_ps_all(runner=None) -> list[str]:
    runner = runner or subprocess.run
    proc = runner(["docker", "ps", "-aq"], capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        raise RuntimeError("docker ps -aq failed")
    return [line for line in _text(proc.stdout).split() if line]


def derive_run_flags(commands: list[list[str]], image: str | None = None, allowed_sources=None) -> dict:
    """Derive safety flags from the docker commands actually recorded. Unsafe/unknown shapes report the unsafe state.

    Returns official_databases_used, freshclam_invoked, network_enabled, unexpected_mounts (True = unsafe).
    Only `--database` values /sigs and the deliberately nonexistent /sigs-does-not-exist are treated as authored.
    """
    allowed_db = {"/sigs", "/sigs-does-not-exist"}
    flags = {"official_databases_used": False, "freshclam_invoked": False, "network_enabled": False,
             "unexpected_mounts": False}
    if not commands or image is None:
        return {k: True for k in flags}
    for cmd in commands:
        if not isinstance(cmd, list) or not all(isinstance(a, str) for a in cmd) or image not in cmd:
            return {k: True for k in flags}
        idx = cmd.index(image)
        pre = cmd[:idx]
        # network: exactly one network flag in the whole command, before the image, spelled `--network none`/`=none`
        net_flags = [a for a in cmd if a in {"--net", "--network"} or a.startswith(("--net=", "--network="))]
        ok_net = (
            len(net_flags) == 1
            and ((pre.count("--network") == 1 and "--network" in pre
                  and pre[pre.index("--network") + 1:pre.index("--network") + 2] == ["none"])
                 or "--network=none" in pre)
        )
        if not ok_net:
            flags["network_enabled"] = True
        # databases
        for n, arg in enumerate(cmd):
            value = None
            if arg.startswith("--database="):
                value = arg.split("=", 1)[1]
            elif arg in {"-d", "--database"}:
                value = cmd[n + 1] if n + 1 < len(cmd) else ""
            elif re.fullmatch(r"-d.+", arg) and not arg.startswith("--"):
                value = arg[2:]
            if value is not None and value not in allowed_db:
                flags["official_databases_used"] = True
            if re.search(r"\.(?:cvd|cld|cud)\b", arg, re.IGNORECASE):
                flags["official_databases_used"] = True
            if "freshclam" in arg or arg == "update" or arg.startswith("--" + "update"):
                flags["freshclam_invoked"] = True
        # mounts: only `-v <host>:/in:ro` and `-v <host>:/sigs:ro` from authored sources
        n = 0
        while n < len(cmd):
            arg = cmd[n]
            if arg in {"--mount", "--volumes-from"} or arg.startswith(("--mount=", "--volumes-from=")):
                flags["unexpected_mounts"] = True
            vol = None
            if arg in {"-v", "--volume"}:
                vol = cmd[n + 1] if n + 1 < len(cmd) else ""
                n += 1
            elif arg.startswith("--volume="):
                vol = arg.split("=", 1)[1]
            elif arg.startswith("-v") and len(arg) > 2 and not arg.startswith("--"):
                vol = arg[2:]
            if vol is not None:
                parts = vol.split(":")
                if (
                    len(parts) != 3 or parts[1] not in {"/in", "/sigs"} or parts[2] != "ro"
                    or (allowed_sources is not None and parts[0] not in allowed_sources)
                ):
                    flags["unexpected_mounts"] = True
            n += 1
        if sum(1 for a in cmd if a in {"-v", "--volume"} or a.startswith("--volume=")) != 2 or any(
                a.startswith("-v") and len(a) > 2 and not a.startswith("--") for a in cmd):
            flags["unexpected_mounts"] = True
    return flags


def run_cases(image: str, out_dir: Path, runner=None, clock=time.time, workdir: Path | None = None,
              sleep=None) -> dict:
    """Run all cases; receipts are written in a finally block so evidence survives exceptions (which re-raise).

    Verdicts for the missing/empty/corrupt database and nonexistent input cases are host-mapper outcomes; the
    engine's observed exit code is recorded but not asserted as proof the engine failed closed.
    The mapper does not bind the scanned command line (for example --alert-exceeds-max=yes); that binding is for the
    ingestion wiring unit.
    """
    runner = runner or subprocess.run
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    owns_tmp = workdir is None
    base = Path(workdir) if workdir else Path(tempfile.mkdtemp(prefix="sebaverse-a3-"))
    results: list[dict] = []
    version: dict = {}
    remaining: list[str] = ["unchecked"]
    error: str | None = None
    meta = None
    try:
        meta = materialize_fixtures(base, clock=clock)
        version = run_version_probe(image, runner, sleep=sleep)
        for case in build_cases():
            results.append(run_case(case, image=image, meta=meta, runner=runner, clock=clock, sleep=sleep))
        _settle_all(runner, [version["container_name"]] + [r["container_name"] for r in results], sleep=sleep)
        remaining = docker_ps_all(runner)
    except BaseException as exc:
        error = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        if owns_tmp:
            shutil.rmtree(base, ignore_errors=True)
        failed = [r["case"] for r in results if not r["ok"]]
        passed = (
            error is None and bool(results) and len(results) == len(build_cases()) and not failed
            and bool(version.get("ok")) and remaining == []
        )
        allowed_sources = set(meta["dirs"].values()) | {version.get("mount_source")} if meta else None
        commands = ([version["command"]] if version.get("command") else []) + [r["command"] for r in results]
        cases_doc = {
            "schema_version": 1,
            "authority": EXPECTED_AUTHORITY,
            "image": image,
            "version_probe": version,
            "cases": results,
            "containers_remaining_after_run": remaining,
            "error": error,
        }
        summary = {
            "schema_version": 1,
            "authority": EXPECTED_AUTHORITY,
            "scanner_qualified": False,
            "note": (
                "Results show fail-closed behaviour and engine execution on authored data only (test signatures and "
                "synthetic fixtures, no official database); they are not detection-quality evidence and do not "
                "qualify the scanner."
            ),
            "host_mapper_outcome_cases": [c["id"] for c in build_cases() if c.get("observed_only")],
            "host_mapper_outcome_note": (
                "For these cases the verdict is a host-mapper outcome; clamscan's exit code is recorded as observed, "
                "not asserted as proof that the engine failed closed."
            ),
            "mapper_binds_command_line": False,
            "mapper_binding_note": (
                "The mapper does not bind the scanned command line (for example --alert-exceeds-max=yes); to be "
                "bound when wiring into ingestion."
            ),
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "case_count": len(results),
            "failed_cases": failed,
            "version_probe_ok": bool(version.get("ok")),
            "containers_remaining_after_run": remaining,
            "error": error,
            "all_assertions_passed": passed,
            **derive_run_flags(commands, image, allowed_sources),
        }
        (out_dir / "cases.json").write_text(json.dumps(cases_doc, indent=2) + "\n", encoding="utf-8")
        (out_dir / "scan-a3-summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


# ---------------------------------------------------------------- binary verification

def load_expected_binaries(path: Path = EXPECTED_JSON) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    expected = data.get("file_sha256")
    if expected != EXPECTED_BINARY_SHA256:
        raise ValueError("A2 embedded-components.json file_sha256 differs from pinned constants")
    return dict(expected)


def verify_binaries(image: str, out_dir: Path, runner=None, expected_path: Path = EXPECTED_JSON,
                    archive: Path | None = None) -> dict:
    if runner is None:  # never `runner or ...`: a falsy injected runner must not fall back to the real executor
        runner = subprocess.run
    """docker create + docker cp + docker rm; the image is never started."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    expected = load_expected_binaries(expected_path)
    results: dict[str, dict] = {}
    error: str | None = None
    cid = None
    tmp = Path(tempfile.mkdtemp(prefix="sebaverse-a3-bin-"))
    try:
        if archive is not None:
            loaded = runner(["docker", "load", "-i", str(archive)], capture_output=True, text=True, timeout=300)
            if loaded.returncode != 0:
                raise RuntimeError("docker load failed")
            m = re.search(r"Loaded image(?: ID)?: (\S+)", _text(loaded.stdout))
            if not m:
                raise RuntimeError("docker load output not understood")
            image = m.group(1)
        created = runner(["docker", "create", "--network", "none", "--entrypoint", "/usr/bin/clamscan", image],
                         capture_output=True, text=True, timeout=120)
        if created.returncode != 0 or not _text(created.stdout).strip():
            raise RuntimeError("docker create failed")
        cid = _text(created.stdout).strip().splitlines()[-1]
        for index, (rel, want) in enumerate(sorted(expected.items())):
            dest = tmp / f"{index}-{Path(rel).name}"
            copied = runner(["docker", "cp", f"{cid}:/{rel}", str(dest)], capture_output=True, text=True, timeout=120)
            actual = sha256_file(dest) if copied.returncode == 0 else None
            results[rel] = {"expected": want, "actual": actual, "match": actual == want}
    except Exception as exc:  # noqa: BLE001 - fail closed, receipt still written
        error = f"{type(exc).__name__}: {exc}"
    finally:
        if cid:
            try:
                runner(["docker", "rm", "-f", cid], capture_output=True, text=True, timeout=60)
            except Exception:  # noqa: BLE001
                pass
        shutil.rmtree(tmp, ignore_errors=True)
    all_match = (
        error is None and set(results) == set(expected) and all(r["match"] for r in results.values())
    )
    receipt = {
        "schema_version": 1,
        "authority": EXPECTED_AUTHORITY,
        "image": image,
        "expected_source": "development/evidence/scanner-a2-run-47560170696/embedded-components.json",
        "container_executed": False,
        "results": results,
        "error": error,
        "all_match": all_match,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    (out_dir / "binary-verification.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


# ---------------------------------------------------------------- AUTH-042 P1 bound launcher (prepared; not executed)
#
# Controller-side launcher that owns every run fact it can instead of trusting a runner. The injected `runner`
# (`subprocess.run`-compatible, control commands) and `popen` (the scan, streamed) are only process executors; they
# never supply argv, paths, hashes or definitions. The scan's exit code, stdout and stderr are what the docker CLI and
# daemon report through those executors: they are TRUSTED facts, bounded but not independently verified. Still assumed: the Docker daemon, host kernel and controller
# process are trusted; clamscan reports honestly; the canary and Known-viruses count are supporting evidence only (not
# proof that every pinned definition loaded); definitions rights are unresolved; no OS isolation is qualified.

BOUND_INPUT_MOUNT = "/in"
BOUND_SIGS_MOUNT = "/sigs"
BOUND_INPUT_NAME = "input.bin"
BOUND_CANARY_NAME = "canary.bin"
BOUND_EXPECTED_PATH = f"{BOUND_INPUT_MOUNT}/{BOUND_INPUT_NAME}"
BOUND_CANARY_PATH = f"{BOUND_INPUT_MOUNT}/{BOUND_CANARY_NAME}"
BOUND_CLAMSCAN_ARGV = (f"--database={BOUND_SIGS_MOUNT}", *CLAMSCAN_LIMIT_ARGS, BOUND_EXPECTED_PATH, BOUND_CANARY_PATH)
BOUND_NAME_PREFIX = "sebaverse-p1-"
BOUND_MAX_OUTPUT_BYTES = 64 * 1024
# Bind-mount modes. The container runs as 65534:65534 and the copies are owned by the controller uid, so 0500/0400
# would make them unreadable inside the container unless chowned to 65534 (needs root). Chosen: no write bit for
# anyone, world-readable (dirs 0555, files 0444), inside a 0700 mkdtemp session root so other host users cannot
# traverse to them.
BOUND_DIR_MODE = 0o555
BOUND_FILE_MODE = 0o444
DOCKER_FAILURE_EXIT_CODES = (125, 126, 127)
IMAGE_ID_RE = re.compile(r"sha256:[0-9a-f]{64}")
DIGEST_REF_RE = re.compile(r"[a-z0-9][a-z0-9._/:-]{0,254}@sha256:[0-9a-f]{64}")
INVOCATION_RE = re.compile(r"[A-Za-z0-9]{1,64}")
DEFINITION_NAME_RE = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9._-]{0,127}")
CANARY_SIGNATURE_RE = re.compile(r"Sebaverse\.Canary\.[A-Za-z0-9_]{1,64}")
COUNTED_SIGNATURE_SUFFIXES = (".hdb", ".hsb", ".ndb", ".ldb", ".mdb", ".msb")
MAX_BOUND_DEFINITION_BYTES = 64 * 1024 * 1024
BOUND_AUTHORITY = "AUTH-042"
# Receipt labels a bound launcher may carry: AUTH-042 (prepared launcher) or AUTH-051 (S2 diagnostic preparation).
BOUND_RECEIPT_AUTHORITIES = frozenset({BOUND_AUTHORITY, "AUTH-051"})

LAUNCH_REFUSAL_CODES = frozenset({
    "image_ref_not_immutable", "image_unresolved", "image_id_changed", "binary_mismatch", "not_prepared",
    "invalid_invocation", "canary_config_invalid", "definitions_pin_invalid", "definitions_source_mismatch",
    "definitions_unmeasurable", "definitions_differ_before", "canary_signature_not_pinned",
    "known_signatures_underivable", "input_source_mismatch", "input_copy_mismatch", "canary_copy_mismatch",
    "command_unbound", "invalid_config", "image_id_not_pinned",
})
LAUNCH_ERROR_CODES = frozenset({
    "timeout", "docker_exit_125", "docker_exit_126", "docker_exit_127", "exit_code_invalid", "output_truncated",
    "output_invalid", "runner_args_mismatch", "container_leftover", "definitions_unmeasurable_after",
    "definitions_differ_after", "input_changed", "canary_changed",
})


class ScanLaunchRefused(RuntimeError):
    """The bound launcher refused before any `docker run`. `.code` is from `LAUNCH_REFUSAL_CODES`."""

    def __init__(self, code: str):
        if code not in LAUNCH_REFUSAL_CODES:
            raise ValueError("invalid_launch_refusal_code")
        super().__init__(code)
        self.code = code


class ScanLaunchError(RuntimeError):
    """A bound launch ran but recorded launcher errors; such a run is never handed to the controller."""

    def __init__(self, codes):
        codes = tuple(codes)
        if not codes or any(c not in LAUNCH_ERROR_CODES for c in codes):
            raise ValueError("invalid_launch_error_codes")
        super().__init__(",".join(codes))
        self.codes = codes


@dataclasses.dataclass(frozen=True)
class BoundScanRun:
    """Facts of one bound launch. Argv, paths, image ID, binary digests, definitions snapshots and input hashes are
    produced by the launcher itself; exit code, stdout and stderr are reported by the docker CLI/daemon through the
    injected executor and are trusted (bounded, not independently verified)."""

    invocation_id: str
    container_name: str
    image_id: str
    binary_sha256: dict
    docker_argv: tuple
    clamscan_argv: list
    exit_code: int | None
    stdout: str
    stderr: str
    timed_out: bool
    output_truncated: bool
    sha256_before: str | None
    sha256_after: str | None
    definitions_before: object
    definitions_after: object
    known_signatures: int
    launcher_errors: tuple


def bound_clamscan_args() -> list[str]:
    """Fresh list of the fixed bound clamscan argv: one `--database=/sigs`, the limits, the input, then the canary."""
    return list(BOUND_CLAMSCAN_ARGV)


def canary_hdb_line(canary: bytes, signature: str) -> bytes:
    """The authored .hdb line (md5:size:name) that must be present in the pinned set for the canary to match."""
    return f"{hashlib.md5(canary, usedforsecurity=False).hexdigest()}:{len(canary)}:{signature}".encode("ascii")


def derive_known_signatures(files: dict) -> int | None:
    """Expected `Known viruses` for one-signature-per-line ClamAV text formats; None if any file is another format.

    Counts non-empty lines not starting with '#'. Inferred from the formats, not verified against a clamscan run.
    """
    total = 0
    for name, data in files.items():
        if not name.endswith(COUNTED_SIGNATURE_SUFFIXES):
            return None
        for line in data.split(b"\n"):
            line = line.strip()
            if line and not line.startswith(b"#"):
                total += 1
    return total or None


def _validate_pin(pin) -> tuple[dict, str]:
    if type(pin) is not dict or set(pin) != {"files", "created_at"}:
        raise ScanLaunchRefused("definitions_pin_invalid")
    files, created = pin["files"], pin["created_at"]
    if (
        type(files) is not dict or not files
        or not all(type(k) is str and DEFINITION_NAME_RE.fullmatch(k) and _valid_sha(v) for k, v in files.items())
        or type(created) is not str or _parse_iso_epoch(created) is None
    ):
        raise ScanLaunchRefused("definitions_pin_invalid")
    return dict(files), created


def _read_regular(path: Path, limit: int) -> bytes:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_CLOEXEC", 0))
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size > limit:
            raise OSError("not a bounded regular file")
        chunks, total = [], 0
        while chunk := os.read(fd, 1 << 20):
            total += len(chunk)
            if total > limit:
                raise OSError("file grew past limit")
            chunks.append(chunk)
        return b"".join(chunks)
    finally:
        os.close(fd)


def _load_pinned_definitions(source_dir: Path, files_pin: dict) -> dict:
    """Read exactly the pinned file names from `source_dir`; every file's sha256 must equal the pin."""
    out = {}
    for name in sorted(files_pin):
        try:
            data = _read_regular(source_dir / name, MAX_BOUND_DEFINITION_BYTES)
        except OSError:
            raise ScanLaunchRefused("definitions_source_mismatch") from None
        if hashlib.sha256(data).hexdigest() != files_pin[name]:
            raise ScanLaunchRefused("definitions_source_mismatch")
        out[name] = data
    return out


def _positive_control_count(files: dict, canary: bytes, signature: str) -> int:
    line = canary_hdb_line(canary, signature)
    if not any(name.endswith(".hdb") and line in [l.strip() for l in data.split(b"\n")]
               for name, data in files.items()):
        raise ScanLaunchRefused("canary_signature_not_pinned")
    known = derive_known_signatures(files)
    if known is None:
        raise ScanLaunchRefused("known_signatures_underivable")
    return known


def _write_ro(path: Path, data: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0), 0o600)
    try:
        view = memoryview(data)
        while view:
            view = view[os.write(fd, view):]
    finally:
        os.close(fd)
    os.chmod(path, BOUND_FILE_MODE)


def bound_command_problems(cmd, *, image_id: str, name: str, input_dir, sigs_dir) -> list[str]:
    """Reasons a `docker run` argv is not the exact bound command (empty list = bound). Pure."""
    if type(cmd) is not list or any(type(a) is not str for a in cmd):
        return ["argv_not_list_of_str"]
    problems = [k for k, v in derive_run_flags([cmd], image_id, {str(input_dir), str(sigs_dir)}).items() if v]
    databases = [a for a in cmd if a.startswith("--database") or a == "-d" or (a.startswith("-d") and not
                                                                                 a.startswith("--"))]
    if databases != [f"--database={BOUND_SIGS_MOUNT}"]:
        problems.append("database_not_single_sigs")
    if cmd.count(image_id) != 1 or any(IMAGE_ID_RE.fullmatch(a) or DIGEST_REF_RE.fullmatch(a)
                                       for a in cmd if a != image_id):
        problems.append("image_not_bound")
    canonical = [
        "docker", "run", "--rm", "--name", name, *DOCKER_RESTRICTIONS,
        "-v", f"{input_dir}:{BOUND_INPUT_MOUNT}:ro", "-v", f"{sigs_dir}:{BOUND_SIGS_MOUNT}:ro",
        image_id, *BOUND_CLAMSCAN_ARGV,
    ]
    if cmd != canonical:
        problems.append("not_canonical")
    return problems


class BoundScanLauncher:
    """One launcher session: resolve the image to an ID, verify its binaries, then run bound scans against that ID.

    Every scan: copies the pinned definitions into a fresh controller-owned directory, measures it before and after
    (must equal the pin), copies the controller-measured input bytes and a controller-generated canary into a fresh
    private directory, re-hashes them, runs exactly the canonical `docker run` (image ID, fixed entrypoint, two
    read-only mounts, one `--database=/sigs`, container name carrying the invocation id), reads exit status and
    stdout/stderr streamed from the docker CLI pipes with a hard cap, force-removes the container and checks
    `docker ps -aq` is empty.

    Executors (no defaults; nothing here falls back to the real subprocess module):
    - `runner(argv, *, capture_output=True, text=..., timeout=...)` -> object with `returncode`, `stdout`, `stderr`;
      used for `docker image inspect/create/cp/rm/ps` only.
    - `popen(argv, *, stdout=PIPE, stderr=PIPE)` -> object with binary `stdout`/`stderr` streams (`read(n)`), `poll()`,
      `wait(timeout)`, `kill()`, `returncode` and `args`; used for the one `docker run`. Each pipe is read in its own
      thread and reading stops at `max_output_bytes + 1`; reaching that kills the client and records
      `output_truncated`.
    `pinned_image_id` is the reviewed image ID: the resolved ID must equal it (`image_id_not_pinned`).
    """

    def __init__(self, *, image_ref, pinned_image_id, definitions_source_dir, definitions_pin, canary_bytes,
                 canary_signature, runner, popen, receipts_dir, scan_timeout=60,
                 max_output_bytes=BOUND_MAX_OUTPUT_BYTES, sleep=None, monotonic=None,
                 receipt_authority=BOUND_AUTHORITY):
        if not callable(runner) or not callable(popen):
            raise TypeError("BoundScanLauncher needs explicit runner and popen executors; there are no defaults")
        if type(image_ref) is not str or not (IMAGE_ID_RE.fullmatch(image_ref) or DIGEST_REF_RE.fullmatch(image_ref)):
            raise ScanLaunchRefused("image_ref_not_immutable")
        if type(pinned_image_id) is not str or IMAGE_ID_RE.fullmatch(pinned_image_id) is None:
            raise ScanLaunchRefused("invalid_config")
        if (type(canary_bytes) is not bytes or not canary_bytes or type(canary_signature) is not str
                or CANARY_SIGNATURE_RE.fullmatch(canary_signature) is None):
            raise ScanLaunchRefused("canary_config_invalid")
        if (type(scan_timeout) not in (int, float) or not math.isfinite(scan_timeout) or scan_timeout <= 0
                or type(max_output_bytes) is not int or max_output_bytes <= 0):
            raise ScanLaunchRefused("invalid_config")
        if receipt_authority not in BOUND_RECEIPT_AUTHORITIES:
            raise ScanLaunchRefused("invalid_config")
        files, created = _validate_pin(definitions_pin)
        source = Path(definitions_source_dir)
        if not source.is_absolute() or not source.is_dir():
            raise ScanLaunchRefused("definitions_source_mismatch")
        self._known = _positive_control_count(_load_pinned_definitions(source, files), canary_bytes,
                                              canary_signature)
        self._runner = runner
        self._popen = popen
        self._pinned_image_id = pinned_image_id
        self._image_ref = image_ref
        self._source_dir = source
        self._files = files
        self._created_at = created
        self._canary = canary_bytes
        self._canary_sha = hashlib.sha256(canary_bytes).hexdigest()
        self._canary_signature = canary_signature
        self._receipts_dir = Path(receipts_dir)
        self._timeout = scan_timeout
        self._max_output = max_output_bytes
        self._sleep = sleep
        self._monotonic = monotonic
        self._verified: tuple[str, dict] | None = None
        self._authority = receipt_authority

    # -- controller-owned configuration derived from the pin (never from a run)
    def controller_binding(self) -> dict:
        """`ScannerController(launch_binding=...)` value: fixed paths, canary, derived count, pinned created_at."""
        return {
            "expected_path": BOUND_EXPECTED_PATH,
            "canary_path": BOUND_CANARY_PATH,
            "canary_signature": self._canary_signature,
            "expected_known_signatures": self._known,
            "definitions_created_at": self._created_at,
        }

    def definitions_expected(self) -> dict:
        return {"files": dict(self._files)}

    def controller_image_pin(self) -> dict:
        """`ScannerController(image_pin=...)` value from reviewed configuration (pinned ID, pinned binary digests)."""
        return {"image_id": self._pinned_image_id, "binary_sha256": dict(load_expected_binaries())}

    # -- executable
    def _resolve(self) -> str:
        try:
            proc = self._runner(["docker", "image", "inspect", "--format", "{{.Id}}", self._image_ref],
                                capture_output=True, text=False, timeout=60)
            rc, out = proc.returncode, proc.stdout
            text = out.decode("ascii") if type(out) is bytes else None
        except Exception:  # noqa: BLE001 - unresolved fails closed
            raise ScanLaunchRefused("image_unresolved") from None
        if type(rc) is not int or rc != 0 or text is None:
            raise ScanLaunchRefused("image_unresolved")
        image_id = text.strip()
        if IMAGE_ID_RE.fullmatch(image_id) is None:
            raise ScanLaunchRefused("image_unresolved")
        if IMAGE_ID_RE.fullmatch(self._image_ref) and image_id != self._image_ref:
            raise ScanLaunchRefused("image_unresolved")
        if image_id != self._pinned_image_id:
            raise ScanLaunchRefused("image_id_not_pinned")
        return image_id

    def prepare(self) -> dict:
        """Resolve the image ID and run `verify_binaries` against that same ID; any mismatch means no scan."""
        self._verified = None
        image_id = self._resolve()
        self._receipts_dir.mkdir(parents=True, exist_ok=True)
        receipt = verify_binaries(image_id, self._receipts_dir, runner=self._runner)
        results = receipt.get("results") if type(receipt) is dict else None
        if not (
            type(receipt) is dict and receipt.get("all_match") is True and receipt.get("error") is None
            and receipt.get("image") == image_id and type(results) is dict and results
            and all(type(r) is dict and r.get("match") is True and _valid_sha(r.get("actual"))
                    and r.get("actual") == r.get("expected") for r in results.values())
        ):
            raise ScanLaunchRefused("binary_mismatch")
        binaries = {rel: r["actual"] for rel, r in sorted(results.items())}
        self._verified = (image_id, binaries)
        return {"image_id": image_id, "binary_sha256": dict(binaries)}

    # -- one bound scan
    def _stream(self, argv: list) -> dict:
        """Run the scan through `popen`, reading each pipe in a thread up to `max_output_bytes + 1` bytes.

        If reading itself fails (for example a thread cannot start), the client process is killed and reaped
        before the exception propagates; `launch` still removes the container and runs the settle check.
        """
        proc = self._popen(list(argv), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            return self._pump(proc)
        except BaseException:
            try:
                proc.kill()
            except Exception:  # noqa: BLE001 - removal and settle follow in launch()
                pass
            try:
                proc.wait(timeout=5)
            except Exception:  # noqa: BLE001
                pass
            raise

    def _pump(self, proc) -> dict:
        cap = self._max_output
        bufs = {"stdout": bytearray(), "stderr": bytearray()}
        over, bad = threading.Event(), threading.Event()

        def pump(name):
            buf = bufs[name]
            try:
                stream = getattr(proc, name)
                while len(buf) <= cap:
                    chunk = stream.read(min(1 << 16, cap + 1 - len(buf)))
                    if not chunk:
                        break
                    if type(chunk) is not bytes:
                        bad.set()
                        break
                    buf += chunk
            except BaseException:  # noqa: BLE001 - any reader failure (even SystemExit) is invalid output
                bad.set()
            if len(buf) > cap:
                over.set()

        threads = [threading.Thread(target=pump, args=(n,), daemon=True) for n in bufs]
        for t in threads:
            t.start()
        deadline = time.monotonic() + self._timeout
        truncated = timed_out = False
        while True:
            if over.is_set():
                truncated = True
                break
            try:
                exited = proc.poll() is not None
            except Exception:  # noqa: BLE001
                exited = False
            if exited and not any(t.is_alive() for t in threads):
                break
            if time.monotonic() >= deadline:
                timed_out = True
                break
            over.wait(0.005)
        if truncated or timed_out:
            try:
                proc.kill()
            except Exception:  # noqa: BLE001 - container removal and settle follow regardless
                pass
        try:
            proc.wait(timeout=5)
        except Exception:  # noqa: BLE001
            timed_out = timed_out or not truncated
        # Join readers before closing: closing a pipe while a reader is blocked in read() can block forever.
        # A reader still alive after the join keeps its stream open (daemon thread) and marks the output invalid,
        # so container removal and the settle check always run.
        for t in threads:
            t.join(timeout=1)
        for name, t in zip(bufs, threads):
            if t.is_alive():
                bad.set()
                continue
            try:
                getattr(proc, name).close()
            except Exception:  # noqa: BLE001
                pass
        return {"proc": proc, "stdout": bytes(bufs["stdout"][:cap]), "stderr": bytes(bufs["stderr"][:cap]),
                "truncated": truncated or len(bufs["stdout"]) > cap or len(bufs["stderr"]) > cap,
                "timed_out": timed_out, "invalid": bad.is_set()}

    def _settled(self, name: str) -> bool:
        try:
            _settle_remove(self._runner, name, sleep=self._sleep, monotonic=self._monotonic)
            return True
        except RuntimeError:
            return False

    def launch(self, source_bytes, *, expected_sha256, invocation_id) -> BoundScanRun:
        if self._verified is None:
            raise ScanLaunchRefused("not_prepared")
        if type(invocation_id) is not str or INVOCATION_RE.fullmatch(invocation_id) is None:
            raise ScanLaunchRefused("invalid_invocation")
        if (type(source_bytes) is not bytes or not _valid_sha(expected_sha256)
                or hashlib.sha256(source_bytes).hexdigest() != expected_sha256):
            raise ScanLaunchRefused("input_source_mismatch")
        image_id, binaries = self._verified
        name = f"{BOUND_NAME_PREFIX}{invocation_id}"
        receipt: dict = {
            "schema_version": 1, "authority": self._authority, "scanner_qualified": False,
            "note": ("Prepared bound launcher receipt. The canary and Known-viruses count are supporting evidence "
                     "only, not proof that every pinned definition loaded; this is not a scanner qualification."),
            "invocation_id": invocation_id, "container_name": name, "image_ref": self._image_ref,
            "image_id": image_id, "binary_sha256": dict(binaries), "definitions_files": dict(self._files),
            "definitions_created_at": self._created_at, "known_signatures": self._known,
            "canary_sha256": self._canary_sha, "expected_sha256": expected_sha256, "refused": None,
        }
        session = Path(tempfile.mkdtemp(prefix=BOUND_NAME_PREFIX))  # 0700, controller-owned
        sigs_dir, in_dir = session / "sigs", session / "in"
        try:
            if self._resolve() != image_id:
                raise ScanLaunchRefused("image_id_changed")
            files = _load_pinned_definitions(self._source_dir, self._files)
            sigs_dir.mkdir(mode=0o700)
            in_dir.mkdir(mode=0o700)
            for fname, data in files.items():
                _write_ro(sigs_dir / fname, data)
            _write_ro(in_dir / BOUND_INPUT_NAME, source_bytes)
            _write_ro(in_dir / BOUND_CANARY_NAME, self._canary)
            sigs_dir.chmod(BOUND_DIR_MODE)
            in_dir.chmod(BOUND_DIR_MODE)
            try:
                before = measure_definitions(sigs_dir, scan_path=BOUND_SIGS_MOUNT, created_at=self._created_at)
            except DefinitionsMeasurementError:
                raise ScanLaunchRefused("definitions_unmeasurable") from None
            if before.files != self._files:
                raise ScanLaunchRefused("definitions_differ_before")
            sha_before = sha256_file(in_dir / BOUND_INPUT_NAME)
            if sha_before != expected_sha256:
                raise ScanLaunchRefused("input_copy_mismatch")
            if sha256_file(in_dir / BOUND_CANARY_NAME) != self._canary_sha:
                raise ScanLaunchRefused("canary_copy_mismatch")
            clamscan_argv = bound_clamscan_args()
            cmd = build_scan_command(image_id, name, in_dir, sigs_dir, clamscan_argv)
            if (bound_command_problems(cmd, image_id=image_id, name=name, input_dir=in_dir, sigs_dir=sigs_dir)
                    or clamscan_argv != list(BOUND_CLAMSCAN_ARGV)):
                raise ScanLaunchRefused("command_unbound")
            executed = tuple(cmd)
            receipt["docker_argv"] = list(executed)
            errors: list[str] = []
            exit_code = None
            try:
                streamed = self._stream(list(executed))
            except BaseException:
                self._settled(name)
                raise
            proc, timed_out, truncated = streamed["proc"], streamed["timed_out"], streamed["truncated"]
            if timed_out:
                errors.append("timeout")
            if truncated:
                errors.append("output_truncated")
            if not (timed_out or truncated):
                rc = getattr(proc, "returncode", None)
                if type(rc) is int:
                    exit_code = rc
                else:
                    errors.append("exit_code_invalid")
            if getattr(proc, "args", None) != list(executed):
                errors.append("runner_args_mismatch")
            if exit_code in DOCKER_FAILURE_EXIT_CODES:
                errors.append(f"docker_exit_{exit_code}")
            try:
                stdout = streamed["stdout"].decode("utf-8")
                stderr = streamed["stderr"].decode("utf-8")
                invalid = streamed["invalid"]
            except UnicodeDecodeError:
                stdout = streamed["stdout"].decode("utf-8", "replace")
                stderr = streamed["stderr"].decode("utf-8", "replace")
                invalid = True
            if invalid:
                errors.append("output_invalid")
            if not self._settled(name):
                errors.append("container_leftover")
            try:
                after = measure_definitions(sigs_dir, scan_path=BOUND_SIGS_MOUNT, created_at=self._created_at)
            except DefinitionsMeasurementError:
                after = None
                errors.append("definitions_unmeasurable_after")
            if after is not None and after.files != self._files:
                errors.append("definitions_differ_after")
            sha_after = sha256_file(in_dir / BOUND_INPUT_NAME)
            if sha_after != sha_before:
                errors.append("input_changed")
            if sha256_file(in_dir / BOUND_CANARY_NAME) != self._canary_sha:
                errors.append("canary_changed")
            receipt.update({
                "exit_code": exit_code, "timed_out": timed_out, "output_truncated": truncated,
                "stdout": stdout, "stderr": stderr, "input_sha256_before": sha_before,
                "input_sha256_after": sha_after, "launcher_errors": list(errors),
            })
            return BoundScanRun(
                invocation_id=invocation_id, container_name=name, image_id=image_id, binary_sha256=dict(binaries),
                docker_argv=executed, clamscan_argv=clamscan_argv, exit_code=exit_code, stdout=stdout,
                stderr=stderr, timed_out=timed_out, output_truncated=truncated, sha256_before=sha_before,
                sha256_after=sha_after, definitions_before=before, definitions_after=after,
                known_signatures=self._known, launcher_errors=tuple(errors),
            )
        except ScanLaunchRefused as exc:
            receipt["refused"] = exc.code
            raise
        finally:
            for d in (sigs_dir, in_dir, session):
                try:
                    d.chmod(0o700)
                except OSError:
                    pass
            shutil.rmtree(session, ignore_errors=True)
            try:
                self._receipts_dir.mkdir(parents=True, exist_ok=True)
                (self._receipts_dir / f"bound-launch-{invocation_id}.json").write_text(
                    json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            except OSError:
                pass


def make_scan_run_runner(launcher: BoundScanLauncher, *, source_reader, expected_sha256: str):
    """Build a `scan_run_runner` for `ScannerController.attest_scan_run` from a prepared bound launcher.

    The returned callable reads the source, runs one bound launch and returns a `ScanRunRecord` whose argv is the
    launcher's own clamscan argv list object, whose expected path is the fixed `BOUND_EXPECTED_PATH`, and whose
    image ID, binary digests, definitions snapshots and input hashes come from the launcher. Exit status, stdout and
    stderr are what the docker CLI/daemon reported through the injected executor: trusted, bounded, not independently
    verified. Launcher errors raise `ScanLaunchError` (the controller then reports `runner_failed`). Pair it with
    `ScannerController(definitions_expected=launcher.definitions_expected(),
    launch_binding=launcher.controller_binding(), image_pin=launcher.controller_image_pin())`.
    """
    from workers.parser.scanner_controller import ScanRunRecord  # lazy: needs backend `modules` on sys.path

    if type(launcher) is not BoundScanLauncher or not callable(source_reader) or not _valid_sha(expected_sha256):
        raise TypeError("make_scan_run_runner needs a BoundScanLauncher, a source reader and a sha256")

    def scan_run_runner(invocation_id: str):
        raw = source_reader()
        run = launcher.launch(raw, expected_sha256=expected_sha256, invocation_id=invocation_id)
        if run.launcher_errors:
            raise ScanLaunchError(run.launcher_errors)
        return ScanRunRecord(
            invocation_id=invocation_id, exit_code=run.exit_code, stdout=run.stdout, stderr=run.stderr,
            timed_out=run.timed_out, argv=run.clamscan_argv, expected_path=BOUND_EXPECTED_PATH,
            input_size=len(raw), sha256_before=run.sha256_before, sha256_after=run.sha256_after,
            claimed_sha256=expected_sha256, definitions_before=run.definitions_before,
            definitions_after=run.definitions_after, image_id=run.image_id,
            binary_sha256=dict(run.binary_sha256), docker_argv=run.docker_argv,
        )

    return scan_run_runner


# ---------------------------------------------------------------- CLI

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AUTH-036 scanner A3: binary verification and authored-data cases.")
    sub = parser.add_subparsers(dest="command", required=True)
    p_ver = sub.add_parser("verify-binaries", help="Compare binary hashes extracted without executing the image.")
    p_ver.add_argument("--image-id", "--image", dest="image", default=None)
    p_ver.add_argument("--archive", type=Path, default=None)
    p_ver.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    p_run = sub.add_parser("run-cases", help="Run restricted clamscan cases with authored signatures only.")
    p_run.add_argument("--image", required=True)
    p_run.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)

    if args.command == "verify-binaries":
        if not args.image and not args.archive:
            parser.error("verify-binaries needs --image-id or --archive")
        result = verify_binaries(args.image or "", args.out_dir, archive=args.archive)
        print(json.dumps(result, indent=2))
        return 0 if result["all_match"] else 1
    result = run_cases(args.image, args.out_dir)
    print(json.dumps(result, indent=2))
    return 0 if result["all_assertions_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
