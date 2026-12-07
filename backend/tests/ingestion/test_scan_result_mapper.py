"""Adversarial tests for the production scan-result mapper (synthetic only; no scanner, no network).

tools.proofs.scanner_a3 is imported only as a parity oracle for the A3 outcomes.
"""
import atexit
import copy
import dataclasses
from datetime import datetime
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import pickle
import shutil
import sys
import tempfile
import unittest
from unittest import mock

from workers.parser.scan_result_mapper import (
    DefinitionsMeasurementError, DefinitionsSnapshot, ScanRunResult, map_scan_run, measure_definitions)
from workers.parser.scan_verdict import ScanVerdict

ROOT = Path(__file__).resolve().parents[3]
H = "a" * 64
CREATED = "2027-01-15T08:00:00+00:00"
NOW = datetime.fromisoformat(CREATED).timestamp() + 60
_TMP = Path(tempfile.mkdtemp(prefix="mapper-defs-"))
atexit.register(shutil.rmtree, _TMP, ignore_errors=True)
SIGS_BYTES = {"a.hdb": b"hdb-content\n", "a.ndb": b"ndb-content\n"}


def mkdir(name, files=SIGS_BYTES):
    d = _TMP / name
    d.mkdir()
    for fname, data in files.items():
        (d / fname).write_bytes(data)
    return d


SIGS = mkdir("sigs")
DEFS = {"files": {n: hashlib.sha256(b).hexdigest() for n, b in SIGS_BYTES.items()}}


def snap(created=CREATED, scan_path="/sigs", host=SIGS):
    return measure_definitions(host, scan_path=scan_path, created_at=created)
ARGV = ["--database=/sigs", "--max-filesize=1M", "--max-scansize=1M", "--max-scantime=5000",
        "--alert-exceeds-max=yes", "--stdout", "/in/clean.pdf"]
OK = ("/in/clean.pdf: OK\n\n----------- SCAN SUMMARY -----------\nKnown viruses: 3\nEngine version: 1.4.7\n"
      "Scanned directories: 0\nScanned files: 1\nInfected files: 0\nData scanned: 0.00 MB\n"
      "Time: 0.010 sec (0 m 0 s)\n")
FOUND = OK.replace("clean.pdf: OK", "clean.pdf: Sebaverse.Test FOUND").replace("Infected files: 0", "Infected files: 1")


def kw(**over):
    base = dict(scanner_id="clamscan-test", exit_code=0, stdout=OK, stderr="", timed_out=False, argv=ARGV,
                expected_path="/in/clean.pdf", input_size=700, claimed_sha256=H, sha256_before=H, sha256_after=H,
                definitions_before=snap(), definitions_after=snap(), definitions_expected=DEFS,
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
        old = snap("2027-01-14T00:00:00+00:00")
        self.assertNotClean(run(definitions_before=old, definitions_after=old), "stale", "definitions_stale")
        fut = snap("2027-01-15T09:00:00+00:00")
        self.assertNotClean(run(definitions_before=fut, definitions_after=fut), "error",
                            "definitions_created_in_future")
        other = mkdir("other-hash", {"a.hdb": b"x", "a.ndb": b"y"})
        o = snap(host=other)
        self.assertNotClean(run(definitions_before=o, definitions_after=o), "error", "definitions_hash_mismatch")
        for exp in ({"files": {}}, {"files": {"a": "zz"}}, {}, None):
            self.assertNotClean(run(definitions_expected=exp), "error", "definitions_identity_unknown")

    def test_snapshot_dict_or_none_is_not_measured(self):
        fake = {**DEFS, "created_at": CREATED}
        for b, a in ((fake, fake), (None, None), (snap(), None), (fake, snap()), (snap(), fake), ("x", "x")):
            r = run(definitions_before=b, definitions_after=a)
            self.assertNotClean(r, "error", "definitions_not_measured")
            self.assertIsNone(r.verdict)

    def test_database_path_must_match_snapshot(self):
        evil = ["--database=/evil" if a.startswith("--database") else a for a in ARGV]
        self.assertNotClean(run(argv=evil), "error", "definitions_path_mismatch")
        self.assertNotClean(run(argv=evil, definitions_before=snap(), definitions_after=snap()),
                            "error", "definitions_path_mismatch")
        # snapshot taken for /evil and argv /evil is internally consistent, but files are the pinned ones
        # (only a launcher that really mounts that dir there can claim this); the other direction must fail:
        self.assertNotClean(run(definitions_before=snap(scan_path="/evil"), definitions_after=snap(scan_path="/evil")),
                            "error", "definitions_path_mismatch")
        self.assertNotClean(run(definitions_after=snap(scan_path="/other")), "error", "definitions_path_mismatch")
        for argv in ([*ARGV, "--database=/sigs"], [a for a in ARGV if not a.startswith("--database")]):
            self.assertNotClean(run(argv=argv), "error")

    def test_drift_between_before_and_after(self):
        before = snap()
        drift = mkdir("drift", {"a.hdb": SIGS_BYTES["a.hdb"], "a.ndb": b"changed"})
        r = run(definitions_before=before, definitions_after=snap(host=drift))
        self.assertNotClean(r, "error", "definitions_drift")
        extra = mkdir("extra", {**SIGS_BYTES, "c.hdb": b"c"})
        self.assertNotClean(run(definitions_before=before, definitions_after=snap(host=extra)), "error",
                            "definitions_drift")

    def test_digest_derived_from_snapshot(self):
        r = run()
        self.assertEqual(r.verdict.definitions_sha256, snap().files_sha256)

    def test_snapshot_cannot_be_forged(self):
        s0 = snap()
        with self.assertRaises(TypeError):
            DefinitionsSnapshot((("a.hdb", H),), CREATED, "/sigs")
        with self.assertRaises(TypeError):
            DefinitionsSnapshot((("a.hdb", H),), CREATED, "/sigs", _mint=object())
        with self.assertRaises(TypeError):
            copy.copy(s0)
        with self.assertRaises(TypeError):
            pickle.dumps(s0)
        with self.assertRaises(AttributeError):
            s0.scan_path = "/evil"
        with self.assertRaises(TypeError):
            type("Sub", (DefinitionsSnapshot,), {})
        # raw object.__new__ bypass leaves unset slots: not measured
        raw = object.__new__(DefinitionsSnapshot)
        self.assertNotClean(run(definitions_before=raw, definitions_after=raw), "error", "definitions_not_measured")
        # in-place tampering via object.__setattr__ breaks the seal
        t = snap()
        object.__setattr__(t, "scan_path", "/evil")
        evil = ["--database=/evil" if a.startswith("--database") else a for a in ARGV]
        self.assertNotClean(run(argv=evil, definitions_before=t, definitions_after=t), "error",
                            "definitions_not_measured")

    def test_measure_rejections(self):
        def bad(**kwargs):
            args = dict(host_dir=SIGS, scan_path="/sigs", created_at=CREATED)
            args.update(kwargs)
            with self.assertRaises(DefinitionsMeasurementError):
                measure_definitions(args.pop("host_dir"), **args)
        for sp in ("sigs", "", None, "/a/../b", "/", "/sigs/", "/si\x00gs"):
            bad(scan_path=sp)
        for ca in ("nope", "2027-01-15T08:00:00", None, 5):
            bad(created_at=ca)
        empty = _TMP / "empty"
        empty.mkdir()
        bad(host_dir=empty)
        bad(host_dir=_TMP / "missing")
        bad(host_dir="relative/dir")
        bad(host_dir=SIGS / "a.hdb")
        sub = mkdir("withsub")
        (sub / "nested").mkdir()
        bad(host_dir=sub)
        link = mkdir("withlink")
        os.symlink(str(SIGS / "a.hdb"), str(link / "l.hdb"))
        bad(host_dir=link)
        dirlink = _TMP / "dirlink"
        os.symlink(str(SIGS), str(dirlink))
        bad(host_dir=dirlink)
        fifo = mkdir("withfifo")
        os.mkfifo(str(fifo / "p"))
        bad(host_dir=fifo)
        huge = mkdir("huge", {"big.cvd": b"x" * 100})
        with self.assertRaises(DefinitionsMeasurementError):
            measure_definitions(huge, scan_path="/sigs", created_at=CREATED, max_file_bytes=50)
        many = mkdir("many")
        with self.assertRaises(DefinitionsMeasurementError):
            measure_definitions(many, scan_path="/sigs", created_at=CREATED, max_files=1)
        if os.geteuid() != 0:
            unread = mkdir("unreadable")
            (unread / "a.hdb").chmod(0)
            bad(host_dir=unread)
            (unread / "a.hdb").chmod(0o644)

    def test_huge_or_overflowing_limits(self):
        for lim in (10**400, 1e308, 31 * 24 * 3600, float("inf")):
            self.assertNotClean(run(max_definitions_age_seconds=lim), "error", "malformed_input")
        self.assertTrue(run(max_definitions_age_seconds=30 * 24 * 3600).is_clean)
        for clk in (10**400, -(10**400)):
            self.assertNotClean(run(clock=lambda c=clk: c), "error", "clock_failure")

    def test_argv_snapshot_against_mutation(self):
        argv = list(ARGV)

        def clock():
            argv.append("--allmatch")
            argv[0] = "--database=/evil"
            return NOW
        r = run(argv=argv, clock=clock)
        self.assertTrue(r.is_clean)
        self.assertEqual(r.verdict.scan_args_sha256, run().verdict.scan_args_sha256)

    def test_infected_with_invalid_scanner_id_stays_infected(self):
        r = run(scanner_id="bad id!", exit_code=1, stdout=FOUND)
        self.assertNotClean(r, "infected", "signature_found")
        self.assertIn("invalid_verdict_fields", r.reasons)
        self.assertIsNone(r.verdict)

    def test_double_slash_scan_path_rejected(self):
        with self.assertRaises(DefinitionsMeasurementError):
            measure_definitions(SIGS, scan_path="//sigs", created_at=CREATED)

    def test_total_byte_cap(self):
        d = mkdir("total", {"a": b"x" * 10, "b": b"y" * 10})
        with self.assertRaises(DefinitionsMeasurementError):
            measure_definitions(d, scan_path="/sigs", created_at=CREATED, max_total_bytes=15)
        measure_definitions(d, scan_path="/sigs", created_at=CREATED, max_total_bytes=20)

    def test_file_changing_while_measured_is_rejected(self):
        d = mkdir("changing", {"a": b"x" * 10})
        real_read = os.read
        state = {"n": 0}

        def read(fd, n):
            data = real_read(fd, n)
            if state["n"] == 0:
                state["n"] = 1
                with open(d / "a", "ab") as fh:
                    fh.write(b"more")
            return data
        with mock.patch.object(os, "read", read), self.assertRaises(DefinitionsMeasurementError):
            measure_definitions(d, scan_path="/sigs", created_at=CREATED)

    def test_measure_is_deterministic_and_content_bound(self):
        a, b = snap(), snap()
        self.assertEqual((a.files, a.files_sha256), (b.files, b.files_sha256))
        self.assertEqual(list(a.files), sorted(a.files))
        self.assertEqual((a.scan_path, a.created_at), ("/sigs", CREATED))
        other = mkdir("other-content", {"a.hdb": b"zz", "a.ndb": SIGS_BYTES["a.ndb"]})
        self.assertNotEqual(snap(host=other).files_sha256, a.files_sha256)

    def test_clock_failure_and_types(self):
        def boom():
            raise RuntimeError
        self.assertNotClean(run(clock=boom), "error", "clock_failure")
        self.assertNotClean(run(clock=lambda: "x"), "error", "clock_failure")
        self.assertNotClean(run(clock=None), "error", "malformed_input")

    def test_nonfinite_limit_and_clock(self):
        nan, inf = float("nan"), float("inf")
        stale = snap("2027-01-14T00:00:00+00:00")
        for lim in (nan, inf, -inf, 0):
            self.assertNotClean(run(max_definitions_age_seconds=lim, definitions_before=stale,
                                    definitions_after=stale), "error", "malformed_input")
        for clk in (nan, inf, -inf):
            self.assertNotClean(run(clock=lambda c=clk: c, definitions_before=stale, definitions_after=stale),
                                "error", "clock_failure")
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
        stale = snap("2027-01-14T00:00:00+00:00")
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
            kw(input_size=2 * 1024 * 1024), kw(definitions_before=stale, definitions_after=stale),
            kw(clock=lambda: 1 / 0),
            kw(sha256_after="b" * 64), kw(sha256_before=None), kw(definitions_expected={"files": {}}),
            kw(exit_code=True), kw(timed_out=1),
        ]
        for c in cases:
            oracle_kw = {k: v for k, v in c.items()
                         if k not in ("scanner_id", "argv", "definitions_before", "definitions_after")}
            oracle_kw["definitions_observed"] = {"files": c["definitions_before"].files,
                                                 "created_at": c["definitions_before"].created_at}
            theirs = A3.map_scan_result(**oracle_kw, max_filesize=1024 * 1024)
            ours = map_scan_run(**c)
            self.assertEqual(ours.status, theirs["status"], c)
            self.assertEqual(ours.is_clean, theirs["clean"], c)
            self.assertEqual(list(ours.reasons), theirs["reasons"], c)


CANARY_PATH = "/in/canary.bin"
CANARY_SIG = "Sebaverse.Canary.P1"
C_ARGV = ARGV + [CANARY_PATH]


def c_out(target="OK", canary=f"{CANARY_SIG}.UNOFFICIAL FOUND", known=3, scanned=2, infected=1, canary_path=CANARY_PATH,
          target_path="/in/clean.pdf", order=("t", "c")):
    lines = {"t": f"{target_path}: {target}", "c": f"{canary_path}: {canary}"}
    body = "\n".join(lines[k] for k in order)
    return (f"{body}\n\n----------- SCAN SUMMARY -----------\nKnown viruses: {known}\nEngine version: 1.4.7\n"
            f"Scanned directories: 0\nScanned files: {scanned}\nInfected files: {infected}\nData scanned: 0.00 MB\n"
            "Time: 0.010 sec (0 m 0 s)\n")


def ckw(**over):
    base = kw(exit_code=1, stdout=c_out(), argv=list(C_ARGV), canary_path=CANARY_PATH, canary_signature=CANARY_SIG,
              expected_known_signatures=3)
    base.update(over)
    return base


class CanaryPositiveControlTests(unittest.TestCase):
    """AUTH-042 P1: canary and Known-viruses count are supporting evidence; any failure is never clean."""

    def assertCanaryFail(self, r, reason, status=None):
        # Status is the highest-priority outcome; a stray FOUND line can make it 'infected', never 'clean'.
        self.assertFalse(r.is_clean)
        self.assertNotEqual(r.status, "clean")
        if status:
            self.assertEqual(r.status, status)
        self.assertIn("definitions_identity_unknown", r.reasons)
        self.assertIn(reason, r.reasons)

    def test_clean_with_canary(self):
        r = map_scan_run(**ckw())
        self.assertTrue(r.is_clean, r.reasons)
        self.assertEqual(r.reasons, ())
        # The digest is over the single-target argv shape and equals the no-canary digest.
        self.assertEqual(r.verdict.scan_args_sha256, run().verdict.scan_args_sha256)
        self.assertTrue(map_scan_run(**ckw(stdout=c_out(order=("c", "t")))).is_clean)

    def test_omitted_inputs_keep_old_behaviour(self):
        self.assertTrue(run().is_clean)
        # A two-target run without the positive-control config is still refused, as before.
        self.assertEqual(run(argv=list(C_ARGV), stdout=c_out(), exit_code=1).reasons[0], "invalid_command")

    def test_canary_missing(self):
        out = c_out().replace(f"{CANARY_PATH}: {CANARY_SIG}.UNOFFICIAL FOUND\n", "").replace("Scanned files: 2", "Scanned files: 1")
        self.assertCanaryFail(map_scan_run(**ckw(stdout=out.replace("Infected files: 1", "Infected files: 0"),
                                                 exit_code=0)), "canary_not_reported")
        self.assertCanaryFail(map_scan_run(**ckw(stdout=out)), "canary_not_reported")

    def test_bare_and_unofficial_suffix_accepted(self):
        for sig in (f"{CANARY_SIG} FOUND", f"{CANARY_SIG}.UNOFFICIAL FOUND"):
            with self.subTest(sig=sig):
                self.assertTrue(map_scan_run(**ckw(stdout=c_out(canary=sig))).is_clean)

    def test_real_a3_recorded_output_format(self):
        """Stdout assembled from clamscan 1.4.7 lines recorded in A3 run 47572788335 (authored .hdb signature)."""
        cases = {c["case"]: c for c in json.loads(
            (ROOT / "development/evidence/scanner-a3-run-47572788335/cases.json").read_text())["cases"]}
        found = cases["hdb_runtime_eicar"]["stdout"]
        clean = cases["clean_pdf"]["stdout"]
        found_line = found.splitlines()[0]
        self.assertTrue(found_line.endswith(".UNOFFICIAL FOUND"))
        signature = found_line.split(": ", 1)[1][: -len(".UNOFFICIAL FOUND")]
        canary_line = "/in/canary.bin: " + found_line.split(": ", 1)[1]
        summary = clean[clean.index("\n\n"):].replace("Scanned files: 1", "Scanned files: 2").replace(
            "Infected files: 0", "Infected files: 1")
        stdout = clean.splitlines()[0] + "\n" + canary_line + summary
        r = map_scan_run(**ckw(stdout=stdout, canary_signature=signature))
        self.assertTrue(r.is_clean, r.reasons)
        bad = map_scan_run(**ckw(stdout=stdout, canary_signature=signature + "X"))
        self.assertIn("canary_signature_mismatch", bad.reasons)

    def test_other_suffixes_refused(self):
        for sig in (f"{CANARY_SIG}.UNOFFICIAL2 FOUND", f"{CANARY_SIG}.unofficial FOUND",
                    f"{CANARY_SIG}.OFFICIAL FOUND", f"{CANARY_SIG}.UNOFFICIAL.UNOFFICIAL FOUND",
                    f"{CANARY_SIG} .UNOFFICIAL FOUND", f"{CANARY_SIG}.UNOFFICIAL  FOUND", f"{CANARY_SIG}.X FOUND",
                    f"{CANARY_SIG}UNOFFICIAL FOUND"):
            with self.subTest(sig=sig):
                self.assertCanaryFail(map_scan_run(**ckw(stdout=c_out(canary=sig))), "canary_signature_mismatch",
                                      "error")

    def test_canary_wrong_signature(self):
        for sig in ("Sebaverse.Canary.P2 FOUND", "Sebaverse.Canary.P1X FOUND", "OK", "Eicar.Test FOUND",
                    "sebaverse.canary.p1 FOUND", f"{CANARY_SIG}  FOUND", "Sebaverse.Canary.P2.UNOFFICIAL FOUND"):
            with self.subTest(sig=sig):
                self.assertCanaryFail(map_scan_run(**ckw(stdout=c_out(canary=sig))), "canary_signature_mismatch",
                                      "error")

    def test_canary_reported_twice(self):
        line = f"{CANARY_PATH}: {CANARY_SIG}.UNOFFICIAL FOUND"
        out = c_out().replace(line, f"{line}\n{line}")
        self.assertCanaryFail(map_scan_run(**ckw(stdout=out)), "canary_not_reported")

    def test_known_viruses_mismatch(self):
        for known in ("4", "2", "0", "x", "03x", "3.0"):
            with self.subTest(known=known):
                out = c_out().replace("Known viruses: 3", f"Known viruses: {known}")
                self.assertCanaryFail(map_scan_run(**ckw(stdout=out)), "known_signatures_mismatch", "error")
        self.assertCanaryFail(map_scan_run(**ckw(stdout=c_out().replace("Known viruses: 3\n", ""))),
                              "known_signatures_mismatch")
        self.assertCanaryFail(map_scan_run(**ckw(expected_known_signatures=4)), "known_signatures_mismatch")

    def test_canary_path_equal_to_target(self):
        argv = ARGV + ["/in/clean.pdf"]
        r = map_scan_run(**ckw(canary_path="/in/clean.pdf", argv=argv,
                               stdout=c_out(canary_path="/in/clean.pdf")))
        self.assertCanaryFail(r, "canary_path_conflict")

    def test_canary_not_in_argv(self):
        self.assertCanaryFail(map_scan_run(**ckw(argv=list(ARGV))), "canary_not_in_argv")
        self.assertCanaryFail(map_scan_run(**ckw(argv=list(C_ARGV) + [CANARY_PATH])), "canary_not_in_argv")

    def test_partial_or_invalid_config(self):
        for over in ({"canary_signature": None}, {"expected_known_signatures": None}, {"canary_path": None},
                     {"expected_known_signatures": 0}, {"expected_known_signatures": True},
                     {"expected_known_signatures": 3.0}, {"canary_path": "in/canary.bin"},
                     {"canary_signature": "Heuristics.Limits.Exceeded"}, {"canary_signature": "a b"},
                     {"canary_signature": ""}):
            with self.subTest(over=over):
                self.assertCanaryFail(map_scan_run(**ckw(**over)), "canary_config_invalid")

    def test_target_infected_stays_infected(self):
        r = map_scan_run(**ckw(stdout=c_out(target="Eicar.Test FOUND", infected=2)))
        self.assertFalse(r.is_clean)
        self.assertEqual(r.status, "infected")

    def test_target_limit_alert_is_incomplete(self):
        r = map_scan_run(**ckw(stdout=c_out(target="Heuristics.Limits.Exceeded.MaxFileSize FOUND", infected=2)))
        self.assertEqual(r.status, "incomplete")
        self.assertIn("limit_exceeded_alert", r.reasons)

    def test_summary_counts(self):
        r = map_scan_run(**ckw(stdout=c_out(scanned=1)))
        self.assertFalse(r.is_clean)
        self.assertIn("scanned_files_mismatch", r.reasons)
        self.assertIn("scanned_files_mismatch", map_scan_run(**ckw(stdout=c_out(scanned=3))).reasons)
        self.assertCanaryFail(map_scan_run(**ckw(stdout=c_out(infected=0))), "infected_files_below_canary")
        self.assertEqual(map_scan_run(**ckw(stdout=c_out(infected=2))).status, "infected")

    def test_exit_code_must_be_one(self):
        r = map_scan_run(**ckw(exit_code=0))
        self.assertFalse(r.is_clean)
        self.assertIn("found_line_with_exit_zero", r.reasons)
        for code in (2, 125, None):
            self.assertFalse(map_scan_run(**ckw(exit_code=code)).is_clean)

    def test_wrong_target_path(self):
        r = map_scan_run(**ckw(stdout=c_out(target_path="/in/other.pdf")))
        self.assertFalse(r.is_clean)
        self.assertIn("file_line_path_mismatch", r.reasons)

    def test_summary_missing(self):
        r = map_scan_run(**ckw(stdout=f"/in/clean.pdf: OK\n{CANARY_PATH}: {CANARY_SIG} FOUND\n"))
        self.assertCanaryFail(r, "known_signatures_mismatch")
        self.assertIn("summary_missing", r.reasons)

    def test_reasons_are_not_duplicated(self):
        r = map_scan_run(**ckw(stdout=c_out(canary="OK", known=9)))
        self.assertEqual(len(r.reasons), len(set(r.reasons)))


if __name__ == "__main__":
    unittest.main()
