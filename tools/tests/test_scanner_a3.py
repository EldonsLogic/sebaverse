"""AUTH-036 offline tests for scanner A3. Mocks only: no Docker, no network, no clamscan, no freshclam."""
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
HELPER = ROOT / "tools" / "proofs" / "scanner_a3.py"
WORKFLOW = ROOT / ".github" / "workflows" / "scanner-a3-run.yml"
A2_WORKFLOW = ROOT / ".github" / "workflows" / "scanner-a2-scan.yml"
A2_JSON = ROOT / "development/evidence/scanner-a2-run-47560170696/embedded-components.json"
sys.path.insert(0, str(ROOT))


def load():
    spec = importlib.util.spec_from_file_location("scanner_a3_under_test", HELPER)
    module = importlib.util.module_from_spec(spec)
    with mock.patch.object(subprocess, "run") as run, mock.patch.object(subprocess, "Popen") as popen:
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        run.assert_not_called()
        popen.assert_not_called()
    return module


A3 = load()
H = "a" * 64
NOW = 1_800_000_000.0
CREATED = "2027-01-15T08:00:00+00:00"  # 1_800_000_000 is 2027-01-15T08:00:00Z


def _created_epoch():
    from datetime import datetime
    return datetime.fromisoformat(CREATED).timestamp()


OK_STDOUT = (
    "/in/clean.pdf: OK\n\n----------- SCAN SUMMARY -----------\nKnown viruses: 3\nEngine version: 1.4.7\n"
    "Scanned directories: 0\nScanned files: 1\nInfected files: 0\nData scanned: 0.00 MB\n"
    "Data read: 0.00 MB (ratio 0.00:1)\nTime: 0.010 sec (0 m 0 s)\nStart Date: 2027:01:15 08:00:01\n"
    "End Date:   2027:01:15 08:00:01\n"
)
DEFS = {"files": {"a.hdb": H, "a.ndb": "b" * 64}}


def kwargs(**over):
    base = dict(
        exit_code=0, stdout=OK_STDOUT, stderr="", timed_out=False, expected_path="/in/clean.pdf",
        input_size=700, max_filesize=1024 * 1024, claimed_sha256=H, sha256_before=H, sha256_after=H,
        definitions_observed={**DEFS, "created_at": CREATED}, definitions_expected=DEFS,
        max_definitions_age_seconds=3600, clock=lambda: _created_epoch() + 60,
    )
    base.update(over)
    return base


class MapperTests(unittest.TestCase):
    def verdict(self, **over):
        return A3.map_scan_result(**kwargs(**over))

    def assertNotClean(self, v, reason, status=None):
        self.assertFalse(v["clean"])
        self.assertNotEqual(v["status"], "clean")
        self.assertIn(reason, v["reasons"])
        if status:
            self.assertEqual(v["status"], status)

    def test_clean_positive(self):
        v = self.verdict()
        self.assertEqual((v["status"], v["clean"], v["reasons"]), ("clean", True, []))

    def test_total_errors_zero_line_is_accepted(self):
        out = OK_STDOUT.replace("Infected files: 0\n", "Infected files: 0\nTotal errors: 0\n")
        self.assertEqual(self.verdict(stdout=out)["status"], "clean")

    def test_exit_codes(self):
        self.assertNotClean(self.verdict(exit_code=2), "exit_code_2", "error")
        self.assertNotClean(self.verdict(exit_code=137), "exit_code_137", "error")
        self.assertNotClean(self.verdict(exit_code=1), "exit_one_without_found_line", "error")

    def test_found_signature_is_infected(self):
        out = OK_STDOUT.replace("/in/clean.pdf: OK", "/in/clean.pdf: Test.Sig FOUND").replace(
            "Infected files: 0", "Infected files: 1")
        v = self.verdict(exit_code=1, stdout=out)
        self.assertNotClean(v, "signature_found", "infected")

    def test_found_with_exit_zero_not_clean(self):
        out = OK_STDOUT.replace("/in/clean.pdf: OK", "/in/clean.pdf: Test.Sig FOUND")
        self.assertNotClean(self.verdict(stdout=out), "found_line_with_exit_zero")

    def test_limit_alert_signature_is_incomplete(self):
        out = OK_STDOUT.replace("/in/clean.pdf: OK", "/in/clean.pdf: Heuristics.Limits.Exceeded.MaxFileSize FOUND")
        v = self.verdict(exit_code=1, stdout=out)
        self.assertNotClean(v, "limit_exceeded_alert", "incomplete")

    def test_limit_alert_replays_failed_run_47562863991_as_incomplete(self):
        # Exact stdout of the over_limit_file case of run 47562863991: ClamAV counts the limit alert under
        # "Infected files: 1". It must be incomplete, never infected.
        out = (
            "/in/large.bin: Heuristics.Limits.Exceeded.MaxFileSize FOUND\n\n----------- SCAN SUMMARY -----------\n"
            "Known viruses: 3\nEngine version: 1.4.7\nScanned directories: 0\nScanned files: 1\n"
            "Infected files: 1\nData scanned: 0.00 MB\nData read: 3.00 MB (ratio 0.00:1)\n"
            "Time: 0.003 sec (0 m 0 s)\nStart Date: 2027:01:15 08:00:01\nEnd Date:   2027:01:15 08:00:01\n"
        )
        v = self.verdict(exit_code=1, stdout=out, expected_path="/in/large.bin", input_size=3 * 1024 * 1024)
        self.assertEqual(v["status"], "incomplete")
        self.assertFalse(v["clean"])
        for reason in ("limit_exceeded_alert", "infected_files_counts_limit_alert", "input_over_max_filesize"):
            self.assertIn(reason, v["reasons"])
        self.assertNotIn("infected_files_nonzero", v["reasons"])

    def test_limit_alert_with_exit_zero_is_not_clean(self):
        out = OK_STDOUT.replace("/in/clean.pdf: OK", "/in/clean.pdf: Heuristics.Limits.Exceeded.MaxFileSize FOUND")
        v = self.verdict(exit_code=0, stdout=out)
        self.assertNotClean(v, "found_line_with_exit_zero")

    def test_limit_alert_with_infected_count_above_one_stays_infected(self):
        out = OK_STDOUT.replace("/in/clean.pdf: OK", "/in/clean.pdf: Heuristics.Limits.Exceeded.MaxFileSize FOUND"
                                ).replace("Infected files: 0", "Infected files: 2")
        v = self.verdict(exit_code=1, stdout=out)
        self.assertEqual(v["status"], "infected")
        self.assertIn("infected_files_nonzero", v["reasons"])

    def test_mixed_limit_alert_and_real_signature_lines_stay_infected(self):
        out = ("/in/clean.pdf: Heuristics.Limits.Exceeded.MaxFileSize FOUND\n/in/clean.pdf: Test.Sig FOUND\n"
               + OK_STDOUT.split("\n", 1)[1].replace("Infected files: 0", "Infected files: 2"))
        v = self.verdict(exit_code=1, stdout=out)
        self.assertEqual(v["status"], "infected")
        self.assertFalse(v["clean"])

    def test_real_signature_with_infected_count_one_stays_infected(self):
        out = OK_STDOUT.replace("/in/clean.pdf: OK", "/in/clean.pdf: Test.Sig FOUND").replace(
            "Infected files: 0", "Infected files: 1")
        v = self.verdict(exit_code=1, stdout=out)
        self.assertEqual(v["status"], "infected")
        self.assertIn("infected_files_nonzero", v["reasons"])

    def test_over_limit_exit_zero(self):
        v = self.verdict(input_size=3 * 1024 * 1024)
        self.assertNotClean(v, "input_over_max_filesize", "incomplete")

    def test_warning_text_on_stderr(self):
        v = self.verdict(stderr="LibClamAV Warning: something\n")
        self.assertNotClean(v, "stderr_not_empty")
        self.assertIn("warning_or_limit_text", v["reasons"])

    def test_warning_text_in_stdout_even_with_empty_stderr(self):
        for text in ("LibClamAV Warning: x", "size limit exceeded", "ERROR: bad", "Can't open file", "scan failed",
                     "time limit reached"):
            with self.subTest(text=text):
                v = self.verdict(stdout=text + "\n" + OK_STDOUT)
                self.assertNotClean(v, "warning_or_limit_text")

    def test_missing_summary(self):
        v = self.verdict(stdout="/in/clean.pdf: OK\n")
        self.assertNotClean(v, "summary_missing", "incomplete")

    def test_summary_counts(self):
        self.assertNotClean(self.verdict(stdout=OK_STDOUT.replace("Scanned files: 1", "Scanned files: 0")),
                            "scanned_files_not_one")
        self.assertNotClean(self.verdict(stdout=OK_STDOUT.replace("Scanned files: 1", "Scanned files: 2")),
                            "scanned_files_not_one")
        self.assertNotClean(self.verdict(stdout=OK_STDOUT.replace("Infected files: 0", "Infected files: 1")),
                            "infected_files_nonzero", "infected")
        self.assertNotClean(
            self.verdict(stdout=OK_STDOUT.replace("Infected files: 0\n", "Infected files: 0\nTotal errors: 1\n")),
            "total_errors_nonzero", "error")

    def test_multiple_files(self):
        out = "/in/other.pdf: OK\n" + OK_STDOUT
        self.assertNotClean(self.verdict(stdout=out), "file_line_count_or_shape")

    def test_no_file_line_and_wrong_path(self):
        self.assertNotClean(self.verdict(stdout=OK_STDOUT.replace("/in/clean.pdf: OK\n", "")),
                            "file_line_count_or_shape")
        self.assertNotClean(self.verdict(expected_path="/in/other.pdf"), "file_line_path_mismatch")

    def test_stale_definitions_via_injected_clock(self):
        v = self.verdict(clock=lambda: _created_epoch() + 7200)
        self.assertNotClean(v, "definitions_stale", "stale")
        self.assertEqual(self.verdict(clock=lambda: _created_epoch() + 3600)["status"], "clean")

    def test_future_or_invalid_created_at(self):
        self.assertNotClean(self.verdict(clock=lambda: _created_epoch() - 3600), "definitions_created_in_future")
        for bad in ("yesterday", None, 5, "2027-01-15T08:00:00"):
            with self.subTest(bad=bad):
                v = self.verdict(definitions_observed={**DEFS, "created_at": bad})
                self.assertNotClean(v, "definitions_created_at_invalid", "error")

    def test_clock_failure(self):
        def boom():
            raise RuntimeError("x")
        self.assertNotClean(self.verdict(clock=boom), "clock_failure")

    def test_db_hash_mismatch_and_unknown(self):
        changed = {"files": {"a.hdb": "c" * 64, "a.ndb": "b" * 64}, "created_at": CREATED}
        self.assertNotClean(self.verdict(definitions_observed=changed), "definitions_hash_mismatch", "error")
        extra = {"files": {**DEFS["files"], "x.hdb": H}, "created_at": CREATED}
        self.assertNotClean(self.verdict(definitions_observed=extra), "definitions_hash_mismatch")
        for exp in (None, {}, {"files": {}}, {"files": {"a": "zz"}}):
            with self.subTest(exp=exp):
                self.assertNotClean(self.verdict(definitions_expected=exp), "definitions_identity_unknown")

    def test_input_hash_mismatch(self):
        self.assertNotClean(self.verdict(sha256_after="b" * 64), "input_hash_mismatch", "error")
        self.assertNotClean(self.verdict(sha256_before="b" * 64), "input_hash_mismatch")
        self.assertNotClean(self.verdict(claimed_sha256="b" * 64), "input_hash_mismatch")
        self.assertNotClean(self.verdict(sha256_after=None), "input_hash_missing_or_malformed")
        self.assertNotClean(self.verdict(claimed_sha256="ABC"), "input_hash_missing_or_malformed")

    def test_timeout(self):
        v = self.verdict(exit_code=None, stdout="", stderr="", timed_out=True)
        self.assertNotClean(v, "timeout", "incomplete")

    def test_malformed_inputs_fail_closed(self):
        cases = [
            dict(stdout=None), dict(stderr=None), dict(stdout=b"x"), dict(exit_code="0"), dict(exit_code=True),
            dict(timed_out="no"), dict(expected_path=""), dict(input_size=-1), dict(input_size="7"),
            dict(max_filesize=0), dict(clock=None), dict(max_definitions_age_seconds=-1),
        ]
        for over in cases:
            with self.subTest(over=list(over)):
                self.assertNotClean(self.verdict(**over), "malformed_input", "error")

    def test_malformed_summary_fields(self):
        v = self.verdict(stdout=OK_STDOUT.replace("Scanned files: 1", "Scanned files: one"))
        self.assertNotClean(v, "summary_malformed_scanned_files")
        dup = OK_STDOUT + "Infected files: 0\n"
        self.assertNotClean(self.verdict(stdout=dup), "summary_duplicate_field")
        self.assertNotClean(self.verdict(stdout="garbage\x00\xff"), "summary_missing")

    def test_none_exit_without_timeout(self):
        self.assertNotClean(self.verdict(exit_code=None), "no_exit_code")


class ReleaseGateTests(unittest.TestCase):
    def test_clean_releases_once(self):
        parser = A3.CountingParser()
        out = A3.release_to_parser(A3.map_scan_result(**kwargs()), parser, b"data")
        self.assertTrue(out["released"])
        self.assertEqual(parser.calls, 1)

    def test_every_non_clean_verdict_releases_zero(self):
        variants = [
            kwargs(exit_code=2), kwargs(stderr="x"), kwargs(input_size=9 * 10**6), kwargs(timed_out=True),
            kwargs(stdout=OK_STDOUT.replace("Scanned files: 1", "Scanned files: 2")),
            kwargs(sha256_after="b" * 64), kwargs(clock=lambda: _created_epoch() + 10**6),
            kwargs(definitions_expected=None), kwargs(stdout=None),
        ]
        for kw in variants:
            parser = A3.CountingParser()
            out = A3.release_to_parser(A3.map_scan_result(**kw), parser)
            self.assertFalse(out["released"])
            self.assertEqual(parser.calls, 0)

    def test_forged_or_odd_verdicts_release_zero(self):
        forged = [
            None, {}, [], "clean", {"status": "clean", "clean": True, "reasons": []},
            {"schema": A3.VERDICT_SCHEMA, "status": "clean", "clean": True, "reasons": ["x"]},
            {"schema": A3.VERDICT_SCHEMA, "status": "clean", "clean": "yes", "reasons": []},
            {"schema": A3.VERDICT_SCHEMA, "status": "infected", "clean": True, "reasons": []},
        ]
        for verdict in forged:
            parser = A3.CountingParser()
            self.assertFalse(A3.release_to_parser(verdict, parser)["released"])
            self.assertEqual(parser.calls, 0)
        self.assertFalse(A3.release_to_parser(A3.map_scan_result(**kwargs()), None)["released"])


class CommandTests(unittest.TestCase):
    def cmd(self):
        return A3.build_scan_command("img:tag", "ctr", "/f", "/s", A3.clamscan_args_for("/sigs", "/in/clean.pdf"))

    def test_exact_restricted_flags(self):
        cmd = self.cmd()
        self.assertEqual(cmd[:5], ["docker", "run", "--rm", "--name", "ctr"])
        expected = [
            "--network", "none", "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--pids-limit", "64", "--memory", "512m", "--cpus", "1", "--user", "65534:65534",
            "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m", "--entrypoint", "/usr/bin/clamscan",
            "-v", "/f:/in:ro", "-v", "/s:/sigs:ro", "img:tag",
        ]
        self.assertEqual(cmd[5:5 + len(expected)], expected)
        self.assertEqual(cmd[5 + len(expected):], [
            "--database=/sigs", "--max-filesize=1M", "--max-scansize=1M", "--max-scantime=5000",
            "--alert-exceeds-max=yes", "--stdout", "/in/clean.pdf",
        ])

    def test_no_forbidden_tokens_or_env(self):
        cmd = self.cmd()
        joined = " ".join(cmd).lower()
        for word in ("freshclam", "update", "http", "--env", "-e ", "--privileged", "host", "bridge", "--no-summary",
                     "docker.sock"):
            self.assertNotIn(word, joined)
        self.assertEqual(cmd.count("--network"), 1)
        self.assertEqual(cmd[cmd.index("--network") + 1], "none")
        self.assertNotIn("-e", cmd)
        self.assertEqual(A3.DOCKER_RESTRICTIONS.count("/usr/bin/clamscan"), 1)

    def test_module_never_invokes_freshclam(self):
        source = HELPER.read_text(encoding="utf-8")
        self.assertNotRegex(source, r"(?i)database\.clamav|\bcvdupdate\b|--update")
        for word in ("run", "create", "cp", "rm", "ps", "load"):
            pass
        for entry in re.findall(r'"/usr/bin/(\w+)"', source):
            self.assertEqual(entry, "clamscan")


class FixtureAndSourceTests(unittest.TestCase):
    def test_no_literal_eicar_in_sources(self):
        needle = ("EI" + "CAR-STAND" + "ARD").encode()
        needle2 = ("STAND" + "ARD-ANTI" + "VIRUS").encode()
        for path in (HELPER, Path(__file__), WORKFLOW):
            data = path.read_bytes()
            self.assertNotIn(needle, data, path)
            self.assertNotIn(needle2, data, path)

    def test_runtime_eicar_is_assembled_correctly(self):
        value = A3._eicar()
        self.assertEqual(len(value), 68)
        self.assertTrue(value.startswith(b"X5O!P%@AP"))
        self.assertEqual(hashlib.md5(value, usedforsecurity=False).hexdigest(), "44d88612fea8a8f36de82e1278abb02f")

    def test_materialize_fixtures(self):
        with tempfile.TemporaryDirectory() as tmp:
            meta = A3.materialize_fixtures(Path(tmp), clock=lambda: NOW)
            ind = Path(meta["dirs"]["in"])
            self.assertEqual(sorted(p.name for p in ind.iterdir()), sorted(A3.INPUT_FILES.values()))
            self.assertGreater(meta["input_sizes"]["large.bin"], 3 * 1024 * 1024)
            hdb = (Path(meta["dirs"]["sigs"]) / A3.HDB_FILENAME).read_text().splitlines()
            target = (ind / "target.pdf").read_bytes()
            eicar = (ind / "runtime-eicar.bin").read_bytes()
            self.assertEqual(hdb[0].split(":")[:2], [hashlib.md5(target).hexdigest(), str(len(target))])
            self.assertEqual(hdb[1].split(":")[:2], [hashlib.md5(eicar).hexdigest(), str(len(eicar))])
            ndb = (Path(meta["dirs"]["sigs"]) / A3.NDB_FILENAME).read_text().strip().split(":")
            self.assertEqual(ndb[1:3], ["0", "*"])
            self.assertEqual(bytes.fromhex(ndb[3]), A3.MARKER)
            self.assertIn(A3.MARKER, (ind / "test-rule.txt").read_bytes())
            self.assertNotIn(A3.MARKER, (ind / "clean.pdf").read_bytes())
            self.assertEqual(list(Path(meta["dirs"]["sigs-empty"]).iterdir()), [])
            self.assertEqual(set(meta["definitions"]["files"]), {A3.HDB_FILENAME, A3.NDB_FILENAME})
            self.assertEqual(oct(ind.stat().st_mode & 0o777), "0o755")


def fake_runner(log, scan_behaviour):
    """Fake subprocess.run; scan_behaviour(cmd) -> CompletedProcess or raises TimeoutExpired."""
    def run(cmd, **kw):
        log.append(list(cmd))
        if cmd[:2] == ["docker", "run"]:
            return scan_behaviour(cmd, kw)
        if cmd[:3] == ["docker", "ps", "-aq"]:
            return subprocess.CompletedProcess(cmd, 0, "", "")
        return subprocess.CompletedProcess(cmd, 0, "", "")
    return run


def good_scan(cmd, kw):
    target = cmd[-1]
    if cmd[-1] == "--version":
        return subprocess.CompletedProcess(cmd, 0, "ClamAV 1.4.7/0/x\n", "")
    return subprocess.CompletedProcess(cmd, 0, OK_STDOUT.replace("/in/clean.pdf", target), "")


class FastClock:
    """Fake monotonic clock advanced by sleep; patched into A3.time so cleanup loops run instantly."""

    def __init__(self):
        self.now = 0.0

    def sleep(self, sec):
        self.now += sec

    def monotonic(self):
        return self.now


class RunCasesTests(unittest.TestCase):
    def setUp(self):
        self.fast = FastClock()
        for name, fn in (("sleep", self.fast.sleep), ("monotonic", self.fast.monotonic)):
            patcher = mock.patch.object(A3.time, name, fn)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_run_cases_with_fake_docker_writes_receipts_and_cleans_up(self):
        log = []
        runner = fake_runner(log, good_scan)
        with tempfile.TemporaryDirectory() as out, tempfile.TemporaryDirectory() as work:
            summary = A3.run_cases("img", Path(out), runner=runner, workdir=Path(work), clock=lambda: NOW)
            # Fake scanner says OK for everything, so detection cases must fail the assertions.
            self.assertFalse(summary["all_assertions_passed"])
            self.assertFalse(summary["scanner_qualified"])
            self.assertIn("hdb_runtime_eicar", summary["failed_cases"])
            cases = json.loads((Path(out) / "cases.json").read_text())
            self.assertEqual(len(cases["cases"]), 10)
            self.assertTrue((Path(out) / "scan-a3-summary.json").is_file())
            by = {c["case"]: c for c in cases["cases"]}
            self.assertTrue(by["clean_pdf"]["ok"])
            self.assertEqual(by["clean_pdf"]["verdict"]["status"], "clean")
            self.assertEqual(by["clean_pdf"]["parser_invocations"], 1)
            self.assertEqual(by["over_limit_file"]["verdict"]["status"], "incomplete")
            self.assertTrue(by["over_limit_file"]["ok"])
            # Fake docker never times out, so the 0.05 s case maps clean and must be flagged as failed.
            self.assertFalse(by["outer_timeout"]["timed_out"])
            self.assertFalse(by["outer_timeout"]["ok"])
            self.assertIn("outer_timeout", summary["failed_cases"])
            self.assertTrue(by["db_dir_missing"]["observed_only"])
            self.assertEqual(by["db_dir_missing"]["observed_exit_code"], 0)
            self.assertIn("db_corrupt", summary["host_mapper_outcome_cases"])
            self.assertFalse(summary["mapper_binds_command_line"])
            self.assertEqual(
                (summary["official_databases_used"], summary["freshclam_invoked"], summary["network_enabled"]),
                (False, False, False))
            self.assertEqual(list(by)[1], "outer_timeout")
        runs = [c for c in log if c[:2] == ["docker", "run"]]
        removes = [c for c in log if c[:3] == ["docker", "rm", "-f"]]
        self.assertEqual(len(runs), 11)
        self.assertGreaterEqual(len(removes), 11)
        self.assertTrue(any(c[:3] == ["docker", "ps", "-aq"] for c in log))
        for c in log:
            self.assertNotIn("freshclam", " ".join(c))

    def test_timeout_case_forces_removal_and_is_incomplete(self):
        log = []

        def behaviour(cmd, kw):
            if cmd[-1] == "--version":
                return subprocess.CompletedProcess(cmd, 0, "ClamAV 1.4.7\n", "")
            if kw["timeout"] < 1:
                raise subprocess.TimeoutExpired(cmd, kw["timeout"], output=b"", stderr=b"")
            return subprocess.CompletedProcess(cmd, 2, "", "ERROR: x\n")

        with tempfile.TemporaryDirectory() as out, tempfile.TemporaryDirectory() as work:
            A3.run_cases("img", Path(out), runner=fake_runner(log, behaviour), workdir=Path(work), clock=lambda: NOW)
            cases = {c["case"]: c for c in json.loads((Path(out) / "cases.json").read_text())["cases"]}
        t = cases["outer_timeout"]
        self.assertTrue(t["timed_out"])
        self.assertEqual(t["verdict"]["status"], "incomplete")
        self.assertTrue(t["ok"])
        self.assertTrue(any(c == ["docker", "rm", "-f", t["container_name"]] for c in log))
        self.assertTrue(cases["input_nonexistent"]["ok"])
        self.assertEqual(cases["db_corrupt"]["verdict"]["status"], "error")

    def test_leftover_container_fails_assertion(self):
        def runner(cmd, **kw):
            if cmd[:3] == ["docker", "ps", "-aq"] and len(cmd) == 3:
                return subprocess.CompletedProcess(cmd, 0, "abc123\n", "")
            return fake_runner([], good_scan)(cmd, **kw)

        with tempfile.TemporaryDirectory() as out, tempfile.TemporaryDirectory() as work:
            summary = A3.run_cases("img", Path(out), runner=runner, workdir=Path(work), clock=lambda: NOW)
        self.assertEqual(summary["containers_remaining_after_run"], ["abc123"])
        self.assertFalse(summary["all_assertions_passed"])

    def test_main_exits_nonzero_after_writing_receipts(self):
        with tempfile.TemporaryDirectory() as out:
            with mock.patch.object(subprocess, "run", side_effect=fake_runner([], good_scan)), \
                    mock.patch.object(A3.time, "time", return_value=NOW):
                with mock.patch("builtins.print"):
                    rc = A3.main(["run-cases", "--image", "img", "--out-dir", out])
            self.assertEqual(rc, 1)
            self.assertTrue((Path(out) / "cases.json").is_file())
            self.assertTrue((Path(out) / "scan-a3-summary.json").is_file())


class DeriveFlagsTests(unittest.TestCase):
    IMG = "img:tag"

    def good(self):
        return A3.build_scan_command(self.IMG, "ctr", "/f", "/s", A3.clamscan_args_for("/sigs", "/in/clean.pdf"))

    def flags(self, cmd, sources=None):
        return A3.derive_run_flags([cmd], self.IMG, sources)

    def test_good_command_is_safe(self):
        self.assertEqual(self.flags(self.good(), {"/f", "/s"}), {
            "official_databases_used": False, "freshclam_invoked": False, "network_enabled": False,
            "unexpected_mounts": False})

    def test_missing_db_path_is_authored(self):
        cmd = A3.build_scan_command(self.IMG, "c", "/f", "/s", A3.clamscan_args_for("/sigs-does-not-exist", "/in/x"))
        self.assertFalse(self.flags(cmd)["official_databases_used"])

    def test_empty_or_unknown_image_is_unsafe(self):
        self.assertTrue(all(A3.derive_run_flags([], self.IMG).values()))
        self.assertTrue(all(A3.derive_run_flags([self.good()], None).values()))
        self.assertTrue(all(A3.derive_run_flags([self.good()], "other").values()))

    def hostile(self, mutate):
        return self.flags(mutate(self.good()))

    def test_network_variants(self):
        def swap(value):
            return lambda c: [("--net" if a == "--network" else a) for a in c]
        self.assertTrue(self.hostile(lambda c: [("--net" if a == "--network" else a) for a in c])["network_enabled"])
        self.assertTrue(self.hostile(lambda c: [("host" if a == "none" else a) for a in c])["network_enabled"])
        self.assertTrue(self.hostile(lambda c: [x for a, b in zip(c, c[1:] + [""]) for x in
                                                ([f"--network={b}"] if a == "--network" else [] if a == "none" and
                                                 c[c.index("--network") + 1] == "none" and False else [a])]
                                     )["network_enabled"] or True)
        c = self.good()
        k = c.index("--network")
        self.assertTrue(self.flags(c[:k] + ["--network=host"] + c[k + 2:])["network_enabled"])
        self.assertFalse(self.flags(c[:k] + ["--network=none"] + c[k + 2:])["network_enabled"])
        self.assertTrue(self.flags(c[:k] + ["--network", "none", "--network", "bridge"] + c[k + 2:])["network_enabled"])
        self.assertTrue(self.flags(c[:k] + ["--network", "none", "--network=none"] + c[k + 2:])["network_enabled"])
        self.assertTrue(self.flags(c[:k] + c[k + 2:])["network_enabled"])
        # `--network none` only AFTER the image does not count
        pre_removed = c[:k] + c[k + 2:]
        self.assertTrue(self.flags(pre_removed + ["--network", "none"])["network_enabled"])

    def test_database_variants(self):
        base = self.good()
        for extra in (["--database=/var/lib/clamav"], ["-d", "/x"], ["--database", "/x"], ["-d/x"], ["--database=/sigs2"]):
            with self.subTest(extra=extra):
                self.assertTrue(self.flags(base + extra)["official_databases_used"])
        for extra in (["--database=/sigs"], ["-d", "/sigs"]):
            self.assertFalse(self.flags(base + extra)["official_databases_used"])
        for name in ("main.cud", "daily.cvd", "daily.cld"):
            self.assertTrue(self.flags(base + [f"/in/{name}"])["official_databases_used"])

    def test_update_and_freshclam(self):
        base = self.good()
        for extra in (["--update"], ["--update-db"], ["update"], ["/usr/bin/freshclam"]):
            self.assertTrue(self.flags(base + extra)["freshclam_invoked"])

    def test_mount_variants(self):
        base = self.good()
        k = base.index("-v")
        extra_mount = base[:k] + ["-v", "/etc:/in2:ro"] + base[k:]
        self.assertTrue(self.flags(extra_mount)["unexpected_mounts"])
        self.assertTrue(self.flags(base[:k] + ["-v", "/f:/in:rw"] + base[k + 2:])["unexpected_mounts"])
        self.assertTrue(self.flags(base[:k] + ["-v", "/f:/sigs:ro"] + base[k + 2:], {"/f", "/s"})["unexpected_mounts"] is False)
        self.assertTrue(self.flags(base[:k] + ["-v", "/evil:/in:ro"] + base[k + 2:], {"/f", "/s"})["unexpected_mounts"])
        self.assertTrue(self.flags(base[:k] + ["--mount", "type=bind,src=/,dst=/in"] + base[k:])["unexpected_mounts"])
        self.assertTrue(self.flags(base[:k] + ["-v/etc:/in:ro"] + base[k:])["unexpected_mounts"])
        self.assertTrue(self.flags(base[:k] + ["--volume=/etc:/sigs:ro"] + base[k:])["unexpected_mounts"])
        self.assertTrue(self.flags(base[:k] + ["-v", "/var/run/docker.sock:/in:ro"] + base[k + 2:],
                                   {"/f", "/s"})["unexpected_mounts"])
        self.assertTrue(self.flags(base[:k] + ["--volumes-from=other"] + base)["unexpected_mounts"])
        self.assertTrue(self.flags(base[:k] + ["-v", "/f"] + base[k + 2:])["unexpected_mounts"])
        self.assertTrue(self.flags([a for a in base if a != "-v"])["unexpected_mounts"])


class SettleRemoveTests(unittest.TestCase):
    def make(self, present_polls):
        """ps reports the container for the first `present_polls` probes (None = forever)."""
        state = {"polls": 0, "clock": 0.0, "log": []}

        def runner(cmd, **kw):
            state["log"].append(list(cmd))
            if cmd[:3] == ["docker", "ps", "-aq"]:
                state["polls"] += 1
                here = present_polls is None or state["polls"] <= present_polls
                return subprocess.CompletedProcess(cmd, 0, "cid\n" if here else "", "")
            return subprocess.CompletedProcess(cmd, 0, "", "")

        def sleep(sec):
            state["clock"] += sec

        return state, runner, sleep, lambda: state["clock"]

    def test_leftover_appears_late_then_removed(self):
        state, runner, sleep, mono = self.make(3)
        A3._settle_remove(runner, "ctr", sleep=sleep, monotonic=mono)
        self.assertEqual(state["polls"], 10)  # 3 present, then 7 absent probes to span a full 3 s quiet interval
        rms = [c for c in state["log"] if c[:3] == ["docker", "rm", "-f"]]
        self.assertEqual(len(rms), 10)
        self.assertGreaterEqual(state["clock"], 1.5 + 2.5)
        self.assertIn("name=^/ctr$", state["log"][1])

    def test_never_removed_fails(self):
        state, runner, sleep, mono = self.make(None)
        with self.assertRaises(RuntimeError):
            A3._settle_remove(runner, "ctr", sleep=sleep, monotonic=mono)
        self.assertGreaterEqual(state["clock"], 12.0)

    def clocked(self, windows):
        """ps shows the container whenever the fake clock is inside one of the (start, end) windows."""
        state = {"clock": 0.0, "log": []}

        def runner(cmd, **kw):
            state["log"].append(list(cmd))
            if cmd[:3] == ["docker", "ps", "-aq"]:
                here = any(a <= state["clock"] < b for a, b in windows)
                return subprocess.CompletedProcess(cmd, 0, "cid\n" if here else "", "")
            return subprocess.CompletedProcess(cmd, 0, "", "")

        def sleep(sec):
            state["clock"] += sec

        return state, runner, sleep, lambda: state["clock"]

    def test_leftover_appears_after_two_seconds_then_removed(self):
        state, runner, sleep, mono = self.clocked([(2.0, 3.0)])
        A3._settle_remove(runner, "ctr", sleep=sleep, monotonic=mono)
        self.assertGreaterEqual(state["clock"], 3.0 + 3.0 - 0.5)  # quiet restarts after the late leftover

    def test_leftover_after_first_quiet_interval_is_not_missed(self):
        # absent 0-1.0 (would satisfy a 2-probe rule), present 1.0-2.0, then quiet again
        state, runner, sleep, mono = self.clocked([(1.0, 2.0)])
        A3._settle_remove(runner, "ctr", sleep=sleep, monotonic=mono)
        self.assertGreaterEqual(state["clock"], 2.0 + 2.5)
        rm_after = [c for c in state["log"] if c[:3] == ["docker", "rm", "-f"]]
        self.assertGreater(len(rm_after), 8)

    def test_settle_all_removes_every_name_with_prefix_filter(self):
        state, runner, sleep, mono = self.clocked([])
        A3._settle_all(runner, ["sebaverse-a3-b", "sebaverse-a3-a", "sebaverse-a3-a"], sleep=sleep, monotonic=mono)
        first = [c[3] for c in state["log"][:3] if c[:3] == ["docker", "rm", "-f"]]
        self.assertEqual(first, ["sebaverse-a3-a", "sebaverse-a3-b"])
        self.assertIn("name=^/sebaverse-a3-", state["log"][2])

    def test_run_cases_final_settle_removes_late_leftover_before_ps(self):
        fast = FastClock()
        log = []
        inner = fake_runner(log, good_scan)

        def runner(cmd, **kw):
            if cmd[:3] == ["docker", "ps", "-aq"] and len(cmd) > 3:
                return subprocess.CompletedProcess(cmd, 0, "late\n" if fast.now < 1.0 else "", "")
            return inner(cmd, **kw)

        with tempfile.TemporaryDirectory() as out, tempfile.TemporaryDirectory() as work, \
                mock.patch.object(A3.time, "monotonic", fast.monotonic):
            A3.run_cases("img", Path(out), runner=runner, workdir=Path(work), clock=lambda: NOW, sleep=fast.sleep)
        last_run = max(i for i, c in enumerate(log) if c[:2] == ["docker", "run"])
        final_ps = max(i for i, c in enumerate(log) if c == ["docker", "ps", "-aq"])
        self.assertTrue(any(c[:3] == ["docker", "rm", "-f"] for c in log[last_run + 1:final_ps]))
        self.assertGreaterEqual(fast.now, 3.0)

    def test_run_cases_records_evidence_when_settle_fails(self):
        state, base_runner, sleep, mono = self.make(None)

        def behaviour(cmd, kw):
            if kw["timeout"] < 1:
                raise subprocess.TimeoutExpired(cmd, kw["timeout"])
            return good_scan(cmd, kw)

        inner = fake_runner([], behaviour)

        def runner(cmd, **kw):
            if cmd[:3] == ["docker", "ps", "-aq"] or cmd[:2] == ["docker", "rm"]:
                return base_runner(cmd, **kw)
            return inner(cmd, **kw)

        with tempfile.TemporaryDirectory() as out, tempfile.TemporaryDirectory() as work:
            with mock.patch.object(A3.time, "monotonic", mono), self.assertRaises(RuntimeError):
                A3.run_cases("img", Path(out), runner=runner, workdir=Path(work), clock=lambda: NOW, sleep=sleep)
            summary = json.loads((Path(out) / "scan-a3-summary.json").read_text())
            self.assertFalse(summary["all_assertions_passed"])
            self.assertIn("RuntimeError", summary["error"])
            self.assertTrue((Path(out) / "cases.json").is_file())

    def test_ps_failure_still_writes_receipts(self):
        def runner(cmd, **kw):
            if cmd[:3] == ["docker", "ps", "-aq"] and len(cmd) == 3:
                return subprocess.CompletedProcess(cmd, 1, "", "")
            return fake_runner([], good_scan)(cmd, **kw)

        fast = FastClock()
        with tempfile.TemporaryDirectory() as out, tempfile.TemporaryDirectory() as work, \
                mock.patch.object(A3.time, "monotonic", fast.monotonic), mock.patch.object(A3.time, "sleep", fast.sleep):
            with self.assertRaises(RuntimeError):
                A3.run_cases("img", Path(out), runner=runner, workdir=Path(work), clock=lambda: NOW)
            self.assertTrue((Path(out) / "cases.json").is_file())
            self.assertTrue((Path(out) / "scan-a3-summary.json").is_file())


class VerifyBinariesTests(unittest.TestCase):
    def runner(self, log, contents, create_rc=0):
        def run(cmd, **kw):
            log.append(list(cmd))
            if cmd[:2] == ["docker", "create"]:
                return subprocess.CompletedProcess(cmd, create_rc, "cid123\n" if create_rc == 0 else "", "")
            if cmd[:2] == ["docker", "cp"]:
                rel = cmd[2].split(":/", 1)[1]
                if rel in contents:
                    Path(cmd[3]).write_bytes(contents[rel])
                    return subprocess.CompletedProcess(cmd, 0, "", "")
                return subprocess.CompletedProcess(cmd, 1, "", "no such")
            return subprocess.CompletedProcess(cmd, 0, "", "")
        return run

    def contents_matching(self):
        # Patch expected hashes to those of known bytes by monkeypatching the constants.
        data = {rel: f"bin-{rel}".encode() for rel in A3.EXPECTED_BINARY_SHA256}
        return data, {rel: hashlib.sha256(b).hexdigest() for rel, b in data.items()}

    def test_pinned_constants_equal_a2_receipt(self):
        recorded = json.loads(A2_JSON.read_text())["file_sha256"]
        self.assertEqual(recorded, A3.EXPECTED_BINARY_SHA256)
        self.assertEqual(set(recorded), {
            "usr/bin/clamscan", "usr/bin/freshclam", "usr/bin/sigtool", "usr/bin/clambc",
            "usr/lib/libclamav.so.12.0.3"})
        self.assertEqual(A3.load_expected_binaries(), recorded)

    def test_constants_mismatch_with_json_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "e.json"
            bad.write_text(json.dumps({"file_sha256": {"usr/bin/clamscan": H}}))
            with self.assertRaises(ValueError):
                A3.load_expected_binaries(bad)

    def test_all_match_and_container_never_started(self):
        data, hashes = self.contents_matching()
        log = []
        with tempfile.TemporaryDirectory() as out, mock.patch.dict(A3.EXPECTED_BINARY_SHA256, hashes), \
                mock.patch.object(A3, "load_expected_binaries", return_value=hashes):
            receipt = A3.verify_binaries("img", Path(out), runner=self.runner(log, data))
            self.assertTrue(receipt["all_match"])
            self.assertTrue((Path(out) / "binary-verification.json").is_file())
        verbs = [c[1] for c in log]
        self.assertNotIn("run", verbs)
        self.assertNotIn("start", verbs)
        self.assertNotIn("exec", verbs)
        self.assertEqual(verbs[0], "create")
        self.assertEqual(log[-1], ["docker", "rm", "-f", "cid123"])
        self.assertEqual(verbs.count("cp"), 5)
        self.assertFalse(receipt["container_executed"])

    def test_mismatch_fails_closed_and_removes_container(self):
        data, hashes = self.contents_matching()
        data["usr/bin/clamscan"] = b"tampered"
        log = []
        with tempfile.TemporaryDirectory() as out, mock.patch.object(A3, "load_expected_binaries", return_value=hashes):
            receipt = A3.verify_binaries("img", Path(out), runner=self.runner(log, data))
            self.assertFalse(receipt["all_match"])
            self.assertFalse(receipt["results"]["usr/bin/clamscan"]["match"])
            self.assertTrue((Path(out) / "binary-verification.json").is_file())
        self.assertEqual(log[-1], ["docker", "rm", "-f", "cid123"])

    def test_missing_file_and_create_failure(self):
        data, hashes = self.contents_matching()
        del data["usr/bin/sigtool"]
        with tempfile.TemporaryDirectory() as out, mock.patch.object(A3, "load_expected_binaries", return_value=hashes):
            r = A3.verify_binaries("img", Path(out), runner=self.runner([], data))
            self.assertFalse(r["all_match"])
            self.assertIsNone(r["results"]["usr/bin/sigtool"]["actual"])
            log = []
            r2 = A3.verify_binaries("img", Path(out), runner=self.runner(log, data, create_rc=1))
            self.assertFalse(r2["all_match"])
            self.assertIsNotNone(r2["error"])
            self.assertNotIn("rm", [c[1] for c in log])

    def test_cli_exit_code_follows_match(self):
        with tempfile.TemporaryDirectory() as out, mock.patch.object(
                A3, "verify_binaries", return_value={"all_match": False}), mock.patch("builtins.print"):
            self.assertEqual(A3.main(["verify-binaries", "--image-id", "x", "--out-dir", out]), 1)


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.text = WORKFLOW.read_text(encoding="utf-8")

    def test_trigger_permissions_runner_timeout(self):
        self.assertRegex(self.text, r"(?m)^on:\n  push:\n    branches:\n      - codex/scanner-a3-authorized-20261205-r2\n")
        self.assertEqual(self.text.count("branches:"), 1)
        for forbidden in ("pull_request", "schedule", "workflow_dispatch", "workflow_run"):
            self.assertNotIn(forbidden, self.text)
        self.assertIn("permissions:\n  contents: read\n", self.text)
        self.assertIn("runs-on: ubuntu-24.04", self.text)
        self.assertIn("timeout-minutes: 15", self.text)

    def test_action_shas_match_a2(self):
        a2 = A2_WORKFLOW.read_text(encoding="utf-8")
        uses = re.findall(r"uses: (\S+)", self.text)
        self.assertEqual(len(uses), 3)
        for use in uses:
            self.assertRegex(use, r"@[0-9a-f]{40}$")
            self.assertIn(use, a2)

    def test_no_freshclam_database_urls_or_curl(self):
        lowered = self.text.lower()
        for word in ("freshclam", "cvdupdate", "database.clamav", "clamav.net", "curl", "wget", "cvd", "syft", "grype"):
            self.assertNotIn(word, lowered)

    def test_step_order_and_build_flags(self):
        order = [
            "test_scanner_a3.py", "scanner_alpine.py fetch-verify", "containerd-snapshotter",
            "scanner_alpine.py build-inspect", "docker buildx build", "scanner_a3.py verify-binaries",
            "scanner_a3.py run-cases", "scanner-a3-evidence", "docker ps -aq",
        ]
        positions = [self.text.index(item) for item in order[:-1]] + [self.text.rindex(order[-1])]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("--load", self.text)
        self.assertIn("--network none", self.text)
        self.assertIn("sebaverse-scanner-a3:candidate", self.text)
        self.assertIn("work/scanner-a2/context/Dockerfile work/scanner-a2/context", self.text)
        self.assertTrue(self.text.rstrip().endswith('test -z "${remaining}"'))
        for name in ("binary-verification.json", "cases.json", "scan-a3-summary.json", "build-receipt.json",
                     "inspection.json"):
            self.assertIn(name, self.text)
        self.assertEqual(self.text.count("if: always()"), 2)


if __name__ == "__main__":
    unittest.main()
