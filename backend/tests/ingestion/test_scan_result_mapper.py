"""Adversarial tests for the production scan-result mapper (synthetic only; no scanner, no network).

tools.proofs.scanner_a3 is imported only as a parity oracle for the A3 outcomes.
"""
import dataclasses
from datetime import datetime
import importlib.util
from pathlib import Path
import sys
import unittest

from workers.parser.scan_result_mapper import ScanRunResult, map_scan_run
from workers.parser.scan_verdict import ScanVerdict

ROOT = Path(__file__).resolve().parents[3]
H = "a" * 64
CREATED = "2027-01-15T08:00:00+00:00"
NOW = datetime.fromisoformat(CREATED).timestamp() + 60
DEFS = {"files": {"a.hdb": H, "a.ndb": "b" * 64}}
ARGV = ["--database=/sigs", "--max-filesize=1M", "--max-scansize=1M", "--max-scantime=5000",
        "--alert-exceeds-max=yes", "--stdout", "/in/clean.pdf"]
OK = ("/in/clean.pdf: OK\n\n----------- SCAN SUMMARY -----------\nKnown viruses: 3\nEngine version: 1.4.7\n"
      "Scanned directories: 0\nScanned files: 1\nInfected files: 0\nData scanned: 0.00 MB\n"
      "Time: 0.010 sec (0 m 0 s)\n")
FOUND = OK.replace("clean.pdf: OK", "clean.pdf: Sebaverse.Test FOUND").replace("Infected files: 0", "Infected files: 1")


def kw(**over):
    base = dict(scanner_id="clamscan-test", exit_code=0, stdout=OK, stderr="", timed_out=False, argv=ARGV,
                expected_path="/in/clean.pdf", input_size=700, claimed_sha256=H, sha256_before=H, sha256_after=H,
                definitions_observed={**DEFS, "created_at": CREATED}, definitions_expected=DEFS,
                max_definitions_age_seconds=3600, clock=lambda: NOW)
    base.update(over)
    return base


def run(**over):
    return map_scan_run(**kw(**over))


class MapScanRunTests(unittest.TestCase):
    def assertNotClean(self, r, status=None, reason=None):
        self.assertIsInstance(r, ScanRunResult)
        self.assertFalse(r.is_clean)
        self.assertNotEqual(r.status, "clean")
        if r.verdict is not None:
            self.assertFalse(r.verdict.is_clean)
        if status:
            self.assertEqual(r.status, status)
        if reason:
            self.assertIn(reason, r.reasons)

    def test_clean_path_returns_typed_verdict(self):
        r = run()
        self.assertTrue(r.is_clean)
        self.assertEqual(r.reasons, ())
        self.assertIs(type(r.verdict), ScanVerdict)
        self.assertEqual((r.verdict.status, r.verdict.source_sha256), ("clean", H))
        with self.assertRaises(dataclasses.FrozenInstanceError):
            r.status = "infected"

    def test_total_errors_zero_line_accepted(self):
        self.assertTrue(run(stdout=OK.replace("Time:", "Total errors: 0\nTime:")).is_clean)

    def test_infected(self):
        r = run(exit_code=1, stdout=FOUND)
        self.assertNotClean(r, "infected", "signature_found")
        self.assertEqual(r.verdict.status, "infected")

    def test_found_with_exit_zero(self):
        self.assertNotClean(run(stdout=FOUND), "infected", "found_line_with_exit_zero")

    def test_limit_alert_is_incomplete(self):
        out = FOUND.replace("Sebaverse.Test", "Heuristics.Limits.Exceeded")
        self.assertNotClean(run(exit_code=1, stdout=out), "incomplete", "limit_exceeded_alert")

    def test_mixed_limit_and_signature_stay_infected(self):
        out = "/in/clean.pdf: Heuristics.Limits.Exceeded FOUND\n/in/clean.pdf: X.Y FOUND\n" + OK.split("\n\n", 1)[1]
        self.assertNotClean(run(exit_code=1, stdout=out.replace("Infected files: 0", "Infected files: 2")),
                            "infected")

    def test_exit_codes(self):
        for code in (2, 137, -9):
            self.assertNotClean(run(exit_code=code), "error", f"exit_code_{code}")
        self.assertNotClean(run(exit_code=1), "error", "exit_one_without_found_line")
        self.assertNotClean(run(exit_code=None), "error", "no_exit_code")

    def test_timeout(self):
        self.assertNotClean(run(exit_code=None, timed_out=True, stdout=""), reason="timeout")

    def test_stderr_and_suspect_text(self):
        self.assertNotClean(run(stderr="x"), "incomplete", "stderr_not_empty")
        self.assertNotClean(run(stdout="LibClamAV Warning: foo\n" + OK), "incomplete", "warning_or_limit_text")

    def test_summary_shapes(self):
        self.assertNotClean(run(stdout="/in/clean.pdf: OK\n"), "incomplete", "summary_missing")
        self.assertNotClean(run(stdout=OK.replace("Infected files: 0", "Infected files: 0\nInfected files: 0")),
                            "error", "summary_duplicate_field")
        self.assertNotClean(run(stdout=OK.replace("Scanned files: 1", "Scanned files: 2")), "incomplete")
        self.assertNotClean(run(stdout=OK.replace("Scanned files: 1\n", "")), "incomplete")
        self.assertNotClean(run(stdout=OK.replace("Infected files: 0", "Infected files: x")), "error")
        self.assertNotClean(run(stdout=OK.replace("Infected files: 0", "Infected files: 3")), "infected")
        self.assertNotClean(run(stdout=OK.replace("Time:", "Total errors: 1\nTime:")), "error",
                            "total_errors_nonzero")

    def test_file_line_shapes(self):
        self.assertNotClean(run(stdout=OK.replace("/in/clean.pdf: OK", "/in/other.pdf: OK")), "error",
                            "file_line_path_mismatch")
        two = "/in/clean.pdf: OK\n" + OK
        self.assertNotClean(run(stdout=two), "incomplete", "file_line_count_or_shape")
        self.assertNotClean(run(stdout=OK.replace("/in/clean.pdf: OK\n", "")), "incomplete")

    def test_over_max_filesize_from_argv(self):
        self.assertNotClean(run(input_size=1024 * 1024 + 1), "incomplete", "input_over_max_filesize")
        self.assertTrue(run(input_size=1024 * 1024).is_clean)

    def test_definitions(self):
        old = {**DEFS, "created_at": "2027-01-14T00:00:00+00:00"}
        self.assertNotClean(run(definitions_observed=old), "stale", "definitions_stale")
        self.assertNotClean(run(definitions_observed={**DEFS, "created_at": "2027-01-15T09:00:00+00:00"}),
                            "error", "definitions_created_in_future")
        for bad in ("nope", "2027-01-15T08:00:00", None, 5):
            self.assertNotClean(run(definitions_observed={**DEFS, "created_at": bad}), "error")
        drift = {"files": {"a.hdb": "c" * 64, "a.ndb": "b" * 64}, "created_at": CREATED}
        self.assertNotClean(run(definitions_observed=drift), "error", "definitions_hash_mismatch")
        for obs, exp in ((None, DEFS), ({"created_at": CREATED}, DEFS),
                         ({**DEFS, "created_at": CREATED}, {"files": {}}),
                         ({**DEFS, "created_at": CREATED}, {"files": {"a": "zz"}})):
            r = run(definitions_observed=obs, definitions_expected=exp)
            self.assertNotClean(r, "error", "definitions_identity_unknown")
            if obs is None or "files" not in obs:
                self.assertIsNone(r.verdict)

    def test_clock_failure_and_types(self):
        def boom():
            raise RuntimeError
        self.assertNotClean(run(clock=boom), "error", "clock_failure")
        self.assertNotClean(run(clock=lambda: "x"), "error", "clock_failure")
        self.assertNotClean(run(clock=None), "error", "malformed_input")

    def test_nonfinite_limit_and_clock(self):
        nan, inf = float("nan"), float("inf")
        stale = {**DEFS, "created_at": "2027-01-14T00:00:00+00:00"}
        for lim in (nan, inf, -inf, 0):
            self.assertNotClean(run(max_definitions_age_seconds=lim, definitions_observed=stale), "error",
                                "malformed_input")
        for clk in (nan, inf, -inf):
            self.assertNotClean(run(clock=lambda c=clk: c, definitions_observed=stale), "error", "clock_failure")
        self.assertNotClean(run(clock=lambda: nan), "error", "clock_failure")

    def test_invalid_argv_has_no_size_reason(self):
        self.assertNotIn("input_over_max_filesize", run(argv=[], input_size=10**12).reasons)

    def test_hash_drift_and_malformed(self):
        self.assertNotClean(run(sha256_after="b" * 64), "error", "input_hash_mismatch")
        self.assertNotClean(run(claimed_sha256="b" * 64), "error", "input_hash_mismatch")
        for bad in (None, "A" * 64, "a" * 63, 5):
            r = run(sha256_before=bad)
            self.assertNotClean(r, "error", "input_hash_missing_or_malformed")
            self.assertIsNone(r.verdict)
        self.assertNotClean(run(claimed_sha256=None), "error")

    def test_bad_argv_never_clean(self):
        no_alert = [a for a in ARGV if a != "--alert-exceeds-max=yes"]
        for argv in (no_alert, ARGV + ["--allmatch"], ARGV + ["/in/x"], ARGV[:-1], [], None, "string",
                     ARGV + ["--max-filesize=2M"], [*ARGV[:-1], "-r", ARGV[-1]],
                     [a.replace("1M", "0") if "filesize" in a else a for a in ARGV]):
            r = run(argv=argv)
            self.assertNotClean(r, "error", "invalid_command")
            self.assertIsNone(r.verdict)

    def test_argv_target_and_limit_bound(self):
        r = run(expected_path="/in/other.pdf", stdout=OK.replace("/in/clean.pdf", "/in/other.pdf"))
        self.assertNotClean(r, "error", "argv_target_mismatch")
        big = [a.replace("1M", "4M") if "max-filesize" in a else a for a in ARGV]
        self.assertTrue(run(argv=big, input_size=3 * 1024 * 1024).is_clean)
        self.assertNotClean(run(argv=big, input_size=5 * 1024 * 1024), "incomplete")

    def test_verdict_binds_argv_digest(self):
        a = run().verdict
        b = run(argv=[x.replace("5000", "6000") for x in ARGV]).verdict
        self.assertNotEqual(a.scan_args_sha256, b.scan_args_sha256)

    def test_type_traps(self):
        for over in ({"exit_code": True}, {"exit_code": False}, {"exit_code": "0"}, {"exit_code": 0.0},
                     {"timed_out": 1}, {"timed_out": None}, {"timed_out": "False"},
                     {"stdout": b"x"}, {"stdout": None}, {"stderr": None}, {"stderr": b""},
                     {"input_size": True}, {"input_size": "700"}, {"input_size": -1},
                     {"expected_path": ""}, {"expected_path": None},
                     {"max_definitions_age_seconds": True}, {"max_definitions_age_seconds": -1}):
            r = run(**over)
            self.assertNotClean(r, "error", "malformed_input")
        with self.assertRaises(Exception):
            ScanRunResult("clean", (), None).__setattr__("status", "x")
        self.assertFalse(ScanRunResult("clean", (), None).is_clean)

    def test_result_is_never_a_dict_and_clean_needs_verdict(self):
        self.assertNotIsInstance(run(), dict)
        self.assertFalse(ScanRunResult("clean", ("x",), run().verdict).is_clean)

    def test_bad_scanner_id_not_clean(self):
        r = run(scanner_id="bad id!")
        self.assertNotClean(r, "error", "invalid_verdict_fields")
        self.assertIsNone(r.verdict)


def _oracle():
    path = ROOT / "tools" / "proofs" / "scanner_a3.py"
    if not path.is_file():
        return None
    try:
        sys.path.insert(0, str(ROOT))
        spec = importlib.util.spec_from_file_location("scanner_a3_parity_oracle", path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        return mod
    except Exception:  # noqa: BLE001
        return None


A3 = _oracle()


@unittest.skipIf(A3 is None, "A3 oracle not importable")
class A3ParityTests(unittest.TestCase):
    def test_status_and_reason_parity(self):
        stale = {**DEFS, "created_at": "2027-01-14T00:00:00+00:00"}
        cases = [
            kw(), kw(exit_code=1, stdout=FOUND), kw(stdout=FOUND), kw(exit_code=2), kw(exit_code=1),
            kw(exit_code=None), kw(exit_code=None, timed_out=True, stdout=""), kw(stderr="boom"),
            kw(stdout="/in/clean.pdf: OK\n"),
            kw(stdout=OK.replace("Infected files: 0", "Infected files: 0\nInfected files: 0")),
            kw(stdout=OK.replace("Scanned files: 1", "Scanned files: 2")),
            kw(stdout=OK.replace("Infected files: 0", "Infected files: x")),
            kw(stdout=OK.replace("Time:", "Total errors: 1\nTime:")),
            kw(stdout=OK.replace("/in/clean.pdf: OK", "/in/z.pdf: OK")),
            kw(exit_code=1, stdout=FOUND.replace("Sebaverse.Test", "Heuristics.Limits.Exceeded")),
            kw(input_size=2 * 1024 * 1024), kw(definitions_observed=stale),
            kw(definitions_observed={**DEFS, "created_at": "bad"}), kw(clock=lambda: 1 / 0),
            kw(sha256_after="b" * 64), kw(sha256_before=None), kw(definitions_expected={"files": {}}),
            kw(exit_code=True), kw(timed_out=1),
        ]
        for c in cases:
            theirs = A3.map_scan_result(
                **{k: v for k, v in c.items() if k not in ("scanner_id", "argv")}, max_filesize=1024 * 1024)
            ours = map_scan_run(**c)
            self.assertEqual(ours.status, theirs["status"], c)
            self.assertEqual(ours.is_clean, theirs["clean"], c)
            self.assertEqual(list(ours.reasons), theirs["reasons"], c)


if __name__ == "__main__":
    unittest.main()
