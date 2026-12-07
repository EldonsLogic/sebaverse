"""KEV pin consumers after A1 + A2/A2b (AUTH-045). Offline: sockets and urlopen are blocked in every test.

- Workflows supply only the committed pin and the committed catalog bytes that hash to it; skeleton has no live KEV
  download; reserved-ref triggers are unchanged.
- Effective acceptance end per consumer, derived from the committed pin (no test-only clock in production code).
- Catalog bytes that hash to a pin but are malformed are refused by every consumer, without writing output.
"""
import contextlib
import hashlib
import importlib.util
import json
import re
import socket
import sys
import tempfile
import unittest
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
WF = ROOT / ".github" / "workflows"
PIN_REL = "infra/security/kev-pin.json"
PIN = ROOT / PIN_REL
sys.path.insert(0, str(ROOT / "tools" / "proofs"))
sys.path.insert(0, str(ROOT / "tools" / "tests"))


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


kp = _load("kev_provenance", ROOT / "tools/proofs/kev_provenance.py")
poc = _load("kev_consumers_poc", ROOT / "tools/proofs/postgres_option_c.py")
cr = _load("kev_consumers_check_reports", ROOT / "tools/security/check_reports.py")
sa = _load("kev_consumers_scanner_alpine", ROOT / "tools/proofs/scanner_alpine.py")
fx = _load("kev_pin_fixture", ROOT / "tools/tests/kev_pin_fixture.py")

F2_RELEASE_MAX = timedelta(days=30)  # check_reports.evaluate: fresh(kev dateReleased, ..., timedelta(days=30))
# Reserved-ref triggers as of AUTH-045; any change here is an activation decision, never a side effect.
RESERVED_TRIGGERS = {
    "scanner-a2-scan.yml": "codex/scanner-a2-authorized-20261205",
    "postgres-option-c-scan.yml": "codex/postgres-option-c-authorized-20261203-r4",
    "parser-p2-2-run.yml": "codex/parser-p2-2-authorized-20261206",
    "scanner-a3-run.yml": "codex/scanner-a3-authorized-20261205-r2",
    "restricted-worker-proof.yml": "codex/worker-proof-authorized-20261203-r2",
    "cgroup-teardown-proof.yml": "codex/cgroup-proof-authorized-20261202",
    "scanner-s2-run.yml": "codex/scanner-s2-authorized-20261207",  # AUTH-051 prepared; not yet pushed
}


@contextlib.contextmanager
def no_network():
    def boom(*_a, **_k):
        raise AssertionError("KEV consumer attempted network access")
    with mock.patch.object(socket, "create_connection", boom), mock.patch.object(socket.socket, "connect", boom), \
         mock.patch.object(urllib.request, "urlopen", boom):
        yield


def _ts(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class WorkflowGuards(unittest.TestCase):
    def setUp(self):
        self.pin = kp.load_kev_pin(PIN)
        self.texts = {p.name: p.read_text() for p in WF.glob("*.y*ml")}

    def test_skeleton_has_no_live_kev_download_and_copies_pinned_bytes(self):
        sk = self.texts["skeleton.yml"]
        for needle in ("urlopen", "known_exploited_vulnerabilities", "cisagov", "curl ", "wget "):
            self.assertNotIn(needle, sk)
        m = re.search(r"^\s*cp (\S+) work/f2-security/kev\.json$", sk, re.M)
        self.assertIsNotNone(m)
        self.assertEqual(hashlib.sha256((ROOT / m.group(1)).read_bytes()).hexdigest(), self.pin.sha256)
        # The same pin must reach both evaluate() calls: the policy step writes preuse-result.json (binding the pin
        # file into input_hashes) and the smoke step's verify_preuse re-runs evaluate() and requires identical
        # input_hashes. Step-level env on exactly those two steps; never job-wide.
        for name in ("Enforce native/image pre-use policy", "Real PostgreSQL migration, readiness and teardown smoke"):
            step = re.search(re.escape(f"- name: {name}") + r"\n((?:\s{8,}.*\n)+)", sk)
            self.assertIsNotNone(step, name)
            self.assertIn(f"SEBAVERSE_KEV_PIN: {PIN_REL}", step.group(1), name)
        self.assertEqual(sk.count("SEBAVERSE_KEV_PIN"), 2)
        job_env = re.search(r"^    env:\n((?:\s{6}\S.*\n)+)", sk, re.M)
        self.assertNotIn("SEBAVERSE_KEV_PIN", job_env.group(1) if job_env else "")

    def test_no_workflow_names_a_kev_url(self):
        for name, text in self.texts.items():
            for url in kp.DEFAULT_ALLOWED_URLS:
                self.assertNotIn(url, text, name)

    def test_every_kev_consumer_step_supplies_committed_pin_and_bytes(self):
        seen = 0
        for name, text in self.texts.items():
            for line in text.splitlines():
                if "summarize-scan" in line or " scan-gate " in line:
                    seen += 1
                    self.assertIn(f"--kev-pin {PIN_REL}", line, name)
                    if "summarize-scan" in line:
                        m = re.search(r"--kev-json (\S+)", line)
                        self.assertIsNotNone(m, name)
                        data = (ROOT / m.group(1)).read_bytes()
                        self.assertEqual(hashlib.sha256(data).hexdigest(), self.pin.sha256, name)
            for ref in re.findall(r"(?:--kev-pin|SEBAVERSE_KEV_PIN:)\s+(\S+)", text):
                self.assertEqual(ref, PIN_REL, name)
        self.assertEqual(seen, 5)  # 4 summarize-scan (incl. AUTH-051 S2) + parser scan-gate

    def test_reserved_trigger_refs_unchanged(self):
        for name, ref in RESERVED_TRIGGERS.items():
            on = re.search(r"^on:\n((?:\s+.*\n)+?)(?=^\S)", self.texts[name], re.M).group(1)
            self.assertEqual(re.findall(r"^\s+- (\S+)$", on, re.M), [ref], name)
            self.assertNotIn("pull_request", on, name)
            self.assertNotIn("workflow_dispatch", on, name)


class EffectiveExpiry(unittest.TestCase):
    """Effective acceptance end per consumer, for the committed pin (boundaries derived from the pin itself)."""

    def setUp(self):
        self.pin = kp.load_kev_pin(PIN)
        src = next(s for s in self.pin.sources if s["final_url"] == poc.KEV_URL)
        self.kev = ROOT / "development/evidence/kev-pin-refresh-2026-12-07/raw/source-1.bytes"
        self.assertEqual(src["sha256"], self.pin.sha256)
        released = _ts(self.pin.dateReleased)
        self.proof_end = min(released, _ts(src["fetched_at"])) + timedelta(days=poc.KEV_MAX_AGE_DAYS)
        self.proof_end = min(self.proof_end, _ts(self.pin.pin_expires_at))
        self.f2_end = min(_ts(self.pin.pin_expires_at), released + F2_RELEASE_MAX)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        (Path(self.tmp.name) / "kev.json").write_bytes(self.kev.read_bytes())

    def proof_ok(self, now):
        try:
            _raw, prov, _ids, _pin = poc.resolve_kev(self.kev, None, now, kev_pin=PIN)
            kp.verify_kev_provenance(prov.to_record(), self.kev, max_age_days=poc.KEV_MAX_AGE_DAYS, pin=PIN, now=now)
            return True
        except ValueError:
            return False

    def f2_ok(self, now):
        _status, _sha, err = cr.check_kev_pin(Path(self.tmp.name), ROOT, now, "synthetic-ci", PIN_REL, lambda p: None)
        if err:
            return False
        try:
            cr.fresh(self.pin.dateReleased, "KEV release", now, F2_RELEASE_MAX)
            return True
        except Exception:
            return False

    def test_proof_consumers_end_at_release_plus_seven_days(self):
        eps = timedelta(microseconds=1)
        with no_network():
            self.assertTrue(self.proof_ok(self.proof_end - eps))
            self.assertFalse(self.proof_ok(self.proof_end + eps))
        # for this pin the release-date limit is earlier than the pin's own expiry
        self.assertEqual(self.proof_end, _ts(self.pin.dateReleased) + timedelta(days=7))
        self.assertLess(self.proof_end, _ts(self.pin.pin_expires_at))

    def test_f2_skeleton_consumer_ends_at_pin_expiry(self):
        eps = timedelta(microseconds=1)
        with no_network():
            self.assertTrue(self.f2_ok(self.f2_end - eps))
            self.assertFalse(self.f2_ok(self.f2_end))
        self.assertEqual(self.f2_end, _ts(self.pin.pin_expires_at))


class MalformedPinnedBytes(unittest.TestCase):
    """Bytes that hash to the pin but are not a valid catalog are refused; nothing downloads, nothing is written."""

    EXPECTED = {"not json": "not valid UTF-8 JSON", "duplicate keys": "(?i)duplicate",
                "bad cveID": "invalid cveID", "count mismatch": "count missing or not equal"}

    def _pin_for(self, raw):
        good = fx.synthetic_pin(json.dumps({
            "catalogVersion": "2026.12.05", "dateReleased": fx.stamp(datetime.now(timezone.utc) - timedelta(hours=2)),
            "count": 600, "vulnerabilities": [{"cveID": f"CVE-2025-{1000 + i}"} for i in range(600)]}).encode())
        sha = hashlib.sha256(raw).hexdigest()
        good["sha256"] = sha
        for s in good["sources"]:
            s["sha256"] = sha
        return good

    def cases(self):
        valid_shape = {"catalogVersion": "2026.12.05", "dateReleased": fx.stamp(datetime.now(timezone.utc)),
                       "count": 600, "vulnerabilities": [{"cveID": "NOT-A-CVE"}] * 600}
        return {  # label -> bytes; EXPECTED holds the refusal text each case must produce
            "not json": b"\x00not json",
            # a complete, otherwise valid catalog whose only defect is a duplicated key
            "duplicate keys": json.dumps({**valid_shape, "vulnerabilities": [{"cveID": "CVE-2025-1000"}] * 1}
                                         ).encode().replace(b'"count": 600', b'"count": 1, "count": 1'),
            "bad cveID": json.dumps(valid_shape).encode(),
            "count mismatch": json.dumps({**valid_shape, "count": 5}).encode(),
        }

    def test_proof_summarize_refuses_without_writing(self):
        for label, raw in self.cases().items():
            with self.subTest(label=label), tempfile.TemporaryDirectory() as tmp, no_network():
                pin = self._pin_for(raw)
                self.assertEqual(kp.load_kev_pin(pin).sha256, hashlib.sha256(raw).hexdigest())
                sbom, cves, out = Path(tmp) / "sbom.json", Path(tmp) / "cves.json", Path(tmp) / "out" / "summary.json"
                sbom.write_text(json.dumps({"artifacts": [{"name": "x", "version": "1", "type": "apk"}]}))
                cves.write_text(json.dumps({"matches": [], "descriptor": {"name": "grype"}}))
                out.parent.mkdir()
                # postgres_option_c and scanner_alpine (parser_debian delegates to scanner_alpine.summarize_scan)
                for summarize in (poc.summarize_scan, sa.summarize_scan):
                    with self.assertRaises(ValueError) as ctx:
                        summarize(sbom, cves, out, kev_bytes=raw, kev_pin=pin)
                    self.assertNotIn("kev_digest_mismatch", str(ctx.exception))  # digest matched; content refused
                    self.assertRegex(str(ctx.exception), self.EXPECTED[label])  # refused for the KEV defect itself
                    self.assertEqual(list(out.parent.iterdir()), [])  # no summary, no kev.json

    def test_duplicate_key_case_fails_only_on_the_duplicate(self):
        with self.assertRaisesRegex(ValueError, "(?i)duplicate"):
            kp.parse_kev_bytes(self.cases()["duplicate keys"], source_url=poc.KEV_URL,
                               fetched_at=fx.stamp(datetime.now(timezone.utc)), min_count=1)

    def test_f2_refuses(self):
        now = datetime.now(timezone.utc)
        for label, raw in self.cases().items():
            with self.subTest(label=label), tempfile.TemporaryDirectory() as tmp, no_network():
                (Path(tmp) / "kev.json").write_bytes(raw)
                status, _sha, err = cr.check_kev_pin(Path(tmp), ROOT, now, "synthetic-ci", self._pin_for(raw),
                                                    lambda p: None)
                self.assertEqual(status, "rejected")
                self.assertIn("kev_pin_malformed", err)


if __name__ == "__main__":
    unittest.main()
