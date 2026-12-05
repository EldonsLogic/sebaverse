"""AUTH-036 scanner Unit A3: binary identity check, restricted authored-data clamscan cases, host-side verdict mapper.

Scope (AUTH-036): clamscan runs ONLY with hand-authored test signatures against authored synthetic fixtures, on
--network none. No official database, no freshclam, no download. Results show fail-closed wiring behaviour and engine
execution on authored data only; they are NOT detection-quality evidence and never state the scanner is qualified.

The EICAR test string is assembled at runtime from split pieces and never appears as one literal in this source.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from infra.scanner.synthetic_fixtures import (  # noqa: E402
    CLEAN_CANDIDATE_FILENAME,
    DETECTION_TARGET_FILENAME,
    build_synthetic_fixture_bundle,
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
    runner = runner or subprocess.run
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
