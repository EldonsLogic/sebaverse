"""Offline tests for tools/proofs/kev_provenance.py. Synthetic KEV documents only; no network."""
import copy
import hashlib
import importlib.util
import json
import os
import signal
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("kev_provenance", ROOT / "tools" / "proofs" / "kev_provenance.py")
kp = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = kp
_spec.loader.exec_module(kp)
_fx_spec = importlib.util.spec_from_file_location("kev_pin_fixture", ROOT / "tools" / "tests" / "kev_pin_fixture.py")
fx = importlib.util.module_from_spec(_fx_spec)
_fx_spec.loader.exec_module(fx)

NOW = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
URL = sorted(kp.DEFAULT_ALLOWED_URLS)[0]
IDS = tuple(f"CVE-2024-{n:04d}" for n in range(1, 601))
FETCHED = "2026-12-06T10:00:00Z"


def doc(ids=IDS, **over):
    d = {"title": "synthetic", "catalogVersion": "2026.12.05", "dateReleased": "2026-12-05T15:00:00.123Z",
         "count": len(ids), "vulnerabilities": [{"cveID": i} for i in ids]}
    d.update(over)
    return {k: v for k, v in d.items() if v is not None}


def enc(d):
    return json.dumps(d).encode()


PIN = fx.synthetic_pin(enc(doc()), now=NOW, expires_after=timedelta(days=6))  # within the AUTH-043 7-day maximum


class KevProvenanceTests(unittest.TestCase):
    def parse(self, raw=None, **kw):
        return kp.parse_kev_bytes(raw if raw is not None else enc(doc()),
                                  source_url=kw.get("url", URL), fetched_at=kw.get("fetched", FETCHED),
                                  min_count=kw.get("min_count", kp.DEFAULT_MIN_COUNT))

    def verify(self, rec, raw, days=7, pin=PIN):
        return kp.verify_kev_provenance(rec, raw, max_age_days=days, pin=pin, now=NOW)

    def test_happy_path(self):
        raw = enc(doc(IDS + ("CVE-2024-0001",)))
        p = self.parse(raw)
        self.assertEqual((p.count, len(p.cve_ids), p.duplicate_cve_count), (601, 600, 1))
        self.assertEqual(p.sha256, hashlib.sha256(raw).hexdigest())
        self.assertEqual(self.verify(p.to_record(), raw, pin=fx.synthetic_pin(raw, now=NOW)), p.cve_ids)

    def test_parse_rejections(self):
        bad = {
            "truncated": enc(doc())[:-10],
            "not_object": b"[]",
            "empty": b"",
            "bad_utf8": b"\xff\xfe{}",
            "empty_list": enc(doc(ids=())),
            "count_mismatch": enc(doc(count=5)),
            "count_missing": enc(doc(count=None)),
            "tiny_catalog": enc(doc(ids=IDS[:3])),
            "dup_keys": enc(doc()).replace(b'"title"', b'"count": 600, "title"', 1),
            "fullwidth_digits": enc(doc(ids=IDS[:-1] + ("CVE-２０２４-0001",))),
            "count_bool": enc(doc(count=True)),
            "count_str": enc(doc(count="2")),
            "no_version": enc(doc(catalogVersion=None)),
            "version_int": enc(doc(catalogVersion=5)),
            "no_date": enc(doc(dateReleased=None)),
            "date_garbage": enc(doc(dateReleased="yesterday")),
            "date_naive": enc(doc(dateReleased="2026-12-05T10:00:00")),
            "vulns_dict": enc(doc(vulnerabilities={})),
            "bad_cve": enc(doc(ids=("cve-2024-1", "CVE-2024-1"))),
            "cve_not_str": enc(doc(vulnerabilities=[{"cveID": 7}], count=1)),
            "item_not_dict": enc(doc(vulnerabilities=["CVE-2024-0001"], count=1)),
            "huge": b" " * (kp.MAX_KEV_BYTES + 1),
        }
        for name, raw in bad.items():
            low = {"bad_cve", "cve_not_str", "item_not_dict"}
            with self.subTest(name), self.assertRaises(kp.KevProvenanceError) as cm:
                self.parse(raw, min_count=1 if name in low else kp.DEFAULT_MIN_COUNT)
            if name in low:
                self.assertNotIn("min_count", str(cm.exception))

    def test_bad_url_and_fetched_at(self):
        for url in ("http://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json", "ftp://x/k", "https://user:pw@example.invalid/k", "https:///k", 5, "https://example.invalid/kev.json", URL + "?x=1"):
            with self.subTest(url), self.assertRaises(kp.KevProvenanceError):
                self.parse(url=url)
        for fetched in ("", "nope", "2026-12-06T10:00:00", None):
            with self.subTest(fetched), self.assertRaises(kp.KevProvenanceError):
                self.parse(fetched=fetched)
        with self.assertRaises(kp.KevProvenanceError):
            kp.parse_kev_bytes("text", source_url=URL, fetched_at=FETCHED)

    def test_capture_requires_fetcher_and_https(self):
        with self.assertRaises(kp.KevProvenanceError):
            kp.capture_kev(None, source_url=URL, fetched_at=FETCHED)
        with self.assertRaises(kp.KevProvenanceError):
            kp.capture_kev(lambda u: enc(doc()), source_url="http://x/k", fetched_at=FETCHED)
        raw, p = kp.capture_kev(lambda u: enc(doc()), source_url=URL, fetched_at=FETCHED)
        self.assertEqual(p.count, 600)

    def test_allowlist_override_and_min_count(self):
        other = "https://example.invalid/kev.json"
        p = kp.parse_kev_bytes(enc(doc(ids=IDS[:3])), source_url=other, fetched_at=FETCHED,
                               allowed_urls={other}, min_count=3)
        self.assertEqual(p.count, 3)
        for mc in (0, -1, True, "5", 2.5):
            with self.subTest(mc), self.assertRaises(kp.KevProvenanceError):
                self.parse(min_count=mc)
        rec = self.parse().to_record()
        with self.assertRaises(kp.KevProvenanceError):
            kp.verify_kev_provenance(rec, enc(doc()), max_age_days=7, pin=PIN, now=NOW, min_count=601)

    def test_save_roundtrip_and_overwrite_refusal(self):
        raw = enc(doc())
        p = self.parse(raw)
        with tempfile.TemporaryDirectory() as td:
            rp, recp = kp.save_kev_artifact(raw, p, td)
            self.assertEqual(rp.read_bytes(), raw)
            rec = json.loads(recp.read_text())
            self.assertEqual(self.verify(rec, rp), p.cve_ids)
            with self.assertRaises(kp.KevProvenanceError):
                kp.save_kev_artifact(raw, p, td)
            self.assertEqual(rp.read_bytes(), raw)
            with self.assertRaises(kp.KevProvenanceError):
                kp.save_kev_artifact(raw + b" ", p, td + "/other")

    def test_tampered_file_after_save(self):
        raw = enc(doc())
        p = self.parse(raw)
        with tempfile.TemporaryDirectory() as td:
            rp, _ = kp.save_kev_artifact(raw, p, td)
            rp.write_bytes(raw.replace(b"CVE-2024-0001", b"CVE-2024-0002"))
            with self.assertRaisesRegex(kp.KevProvenanceError, "sha256 mismatch"):
                self.verify(p.to_record(), rp)
            with self.assertRaises(kp.KevProvenanceError):
                self.verify(p.to_record(), Path(td) / "missing.json")

    def test_record_tampering(self):
        raw = enc(doc())
        rec = self.parse(raw).to_record()
        cases = {
            "wrong_sha": {"sha256": "0" * 64},
            "upper_sha": {"sha256": rec["sha256"].upper()},
            "count_zero": {"count": 0},
            "count_off": {"count": 601},
            "count_bool": {"count": True},
            "count_str": {"count": "2"},
            "count_float": {"count": 2.0},
            "unique_off": {"unique_cve_count": 1},
            "dup_bool": {"duplicate_cve_count": False},
            "http_url": {"source_url": "http://www.cisa.gov/x"},
            "off_allowlist_url": {"source_url": "https://example.invalid/kev.json"},
            "version": {"catalogVersion": "x"},
            "date": {"dateReleased": "2026-12-06T00:00:00Z"},
            "extra_key": {"note": "hi"},
        }
        for name, change in cases.items():
            r = {**rec, **change}
            with self.subTest(name), self.assertRaises(kp.KevProvenanceError):
                self.verify(r, raw)
        for key in rec:
            r = {k: v for k, v in rec.items() if k != key}
            with self.subTest("missing " + key), self.assertRaises(kp.KevProvenanceError):
                self.verify(r, raw)
        for junk in (None, [], "x", 5):
            with self.subTest(repr(junk)), self.assertRaises(kp.KevProvenanceError):
                self.verify(junk, raw)

    def test_staleness_and_future(self):
        raw = enc(doc())
        rec = self.parse(raw).to_record()
        with self.assertRaisesRegex(kp.KevProvenanceError, "stale"):
            kp.verify_kev_provenance(rec, raw, max_age_days=7, pin=PIN, now=NOW + timedelta(days=8))
        # dateReleased stale while fetched_at fresh (re-fetched an old catalog)
        old = enc(doc(dateReleased="2026-10-01T00:00:00Z"))
        rec2 = self.parse(old).to_record()
        with self.assertRaisesRegex(kp.KevProvenanceError, "dateReleased is stale"):
            self.verify(rec2, old)
        fut = self.parse(raw, fetched="2026-12-07T10:00:00Z").to_record()
        with self.assertRaises(kp.KevProvenanceError):
            self.verify(fut, raw)
        after = enc(doc(dateReleased="2026-12-06T11:00:00Z"))
        with self.assertRaises(kp.KevProvenanceError):
            self.verify(self.parse(after).to_record(), after)
        for bad in (0, -1, True, "7", None, 10**400, 1e308, float("inf"), float("nan"), 3651):
            with self.subTest(bad), self.assertRaises(kp.KevProvenanceError):
                kp.verify_kev_provenance(rec, raw, max_age_days=bad, pin=PIN, now=NOW)

    def test_oversized_saved_file_refused(self):
        rec = self.parse().to_record()
        with tempfile.TemporaryDirectory() as td:
            big = Path(td) / "big.json"
            big.write_bytes(b" " * (kp.MAX_KEV_BYTES + 1))
            with self.assertRaisesRegex(kp.KevProvenanceError, "size cap"):
                self.verify(rec, big)

    def test_require_kev_for_gate(self):
        raw = enc(doc())
        rec = self.parse(raw).to_record()
        groups = [["CVE-2024-0001"], ["CVE-2030-9999", "CVE-2024-0002"], "CVE-2030-1111"]

        def gate(summary, data=raw, g=groups):
            return kp.require_kev_for_gate(summary, data, scanned_id_groups=g, max_age_days=7, pin=PIN, now=NOW)

        self.assertEqual(len(gate({"kev_matches": 2, "kev_provenance": rec})), 600)
        ok = {"kev_matches": 2, "kev_provenance": rec}
        refused = [
            ({"kev_matches": 2}, raw, groups),
            ({"kev_matches": 2, "kev_provenance": None}, raw, groups),
            ({"kev_matches": 2, "kev_provenance": {}}, raw, groups),
            (ok, None, groups),
            (ok, raw + b" ", groups),
            ([], raw, groups),
            ({"kev_matches": 0, "kev_provenance": rec}, raw, groups),  # claims 0 but 2 hit
            ({"kev_matches": 3, "kev_provenance": rec}, raw, groups),
            ({"kev_matches": True, "kev_provenance": rec}, raw, [["CVE-2024-0001"]]),
            ({"kev_matches": "2", "kev_provenance": rec}, raw, groups),
            ({"kev_provenance": rec}, raw, groups),
            (ok, raw, None),
            (ok, raw, "CVE-2024-0001"),
            ({"kev_matches": 2, "kev_provenance": {**rec, "count": True}}, raw, groups),
        ]
        for i, (summary, data, g) in enumerate(refused):
            with self.subTest(i), self.assertRaises(kp.KevProvenanceError):
                gate(summary, data, g)
        self.assertEqual(len(gate({"kev_matches": 0, "kev_provenance": rec}, raw, [["CVE-2030-0001"]])), 600)


class HardeningTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.dir = Path(self.td.name)
        self.raw = enc(doc())
        self.prov = kp.parse_kev_bytes(self.raw, source_url=URL, fetched_at=FETCHED)
        self.rec = self.prov.to_record()

    def verify(self, src, **kw):
        return kp.verify_kev_provenance(self.rec, src, max_age_days=7, pin=PIN, now=NOW, **kw)

    def with_alarm(self, fn):
        signal.signal(signal.SIGALRM, lambda *a: (_ for _ in ()).throw(AssertionError("hung")))
        signal.alarm(5)
        try:
            return fn()
        finally:
            signal.alarm(0)

    def test_fifo_refused_without_hanging(self):
        fifo = self.dir / "fifo"
        os.mkfifo(fifo)
        with self.assertRaisesRegex(kp.KevProvenanceError, "not a regular file"):
            self.with_alarm(lambda: self.verify(fifo))

    def test_symlink_and_dir_and_nul_refused(self):
        real = self.dir / "real.json"
        real.write_bytes(self.raw)
        self.assertEqual(self.verify(real), self.prov.cve_ids)
        link = self.dir / "link.json"
        link.symlink_to(real)
        for bad in (link, self.dir, str(real) + "\0x", 12345.5):
            with self.subTest(repr(bad)), self.assertRaises(kp.KevProvenanceError):
                self.verify(bad)

    def test_gate_str_group_matches_and_malformed_groups(self):
        summary = {"kev_matches": 1, "kev_provenance": self.rec}

        def gate(groups, matches=1):
            return kp.require_kev_for_gate({**summary, "kev_matches": matches}, self.raw,
                                           scanned_id_groups=groups, max_age_days=7, pin=PIN, now=NOW)
        self.assertEqual(len(gate(["CVE-2024-0001", "CVE-2030-0001"])), 600)  # str group in KEV counted
        self.assertEqual(len(gate(["CVE-2024-0001", "CVE-2024-0001"], 2)), 600)
        # Non-CVE advisory ids (Grype primary ids such as GHSA) are ignored, not fatal; KEV lists only CVEs.
        self.assertEqual(len(gate([{"GHSA-xxxx-yyyy-zzzz", "CVE-2024-0001"}, {"GHSA-aaaa-bbbb-cccc"}])), 600)
        self.assertEqual(len(gate([{"GHSA-aaaa-bbbb-cccc"}], 0)), 600)
        for g in ([["GHSA bad"]], [[""]], [["cve_2024_1"]], [["CVE-24-1"]]):
            with self.subTest(repr(g)), self.assertRaises(kp.KevProvenanceError):
                gate(g)
        # Mangled or prefixed CVE-like ids must fail as malformed even when kev_matches=0 would otherwise agree.
        for cid in ("cve_2024_1", "CVE-24-1", "cve-2024-0001", "DEBIAN-CVE-2024-0001", "ALPINE-CVE-2024-0001",
                    "NVD-CVE-2024-0001", "xcvex"):
            with self.subTest(cid), self.assertRaisesRegex(kp.KevProvenanceError, "malformed"):
                gate([[cid]], 0)
        def boom():
            yield ["CVE-2024-0001"]
            raise RuntimeError("x")
        bad = [[[b"CVE-2024-0001"]], [["cve-2024-0001"]], [[" CVE-2024-0001"]], [[["CVE-2024-0001"]]],
               [5], [None], [[1]], 7, [{"CVE-2024-0001": 1}], [b"CVE-2024-0001"], ["CVE-2024-0001\n"]]
        for g in bad:
            with self.subTest(repr(g)), self.assertRaises(kp.KevProvenanceError):
                gate(g)
        with self.assertRaises(RuntimeError):  # generator's own error is not a provenance claim
            gate(boom())

    def test_typed_errors_for_odd_inputs(self):
        e = kp.KevProvenanceError
        with self.assertRaises(e):
            kp.verify_kev_provenance(self.rec, self.raw, max_age_days=7, pin=PIN, now=datetime(2026, 12, 6))
        for now in ("2026-12-06", 5):
            with self.subTest(repr(now)), self.assertRaises(e):
                kp.verify_kev_provenance(self.rec, self.raw, max_age_days=7, pin=PIN, now=now)
        with self.assertRaises(e):
            self.verify(self.raw, allowed_urls=5)
        with self.assertRaises(e):
            kp.parse_kev_bytes(self.raw, source_url=URL, fetched_at="9999-12-31T23:59:59-23:59")
        with self.assertRaises(e):
            kp.parse_kev_bytes(self.raw, source_url=URL, fetched_at="0001-01-01T00:00:00+23:59")
        with self.assertRaises(e):
            kp.parse_kev_bytes(b"[" * 100000, source_url=URL, fetched_at=FETCHED)
        with self.assertRaises(e):
            kp.capture_kev(lambda u: None, source_url=URL, fetched_at=FETCHED)
        with self.assertRaises(e):
            kp.capture_kev(lambda u: 12, source_url=URL, fetched_at=FETCHED)
        with self.assertRaises(e):
            kp.save_kev_artifact(self.raw, self.rec, self.dir)
        rec = dict(self.rec, fetched_at=None)
        with self.assertRaises(e):
            kp.verify_kev_provenance(rec, self.raw, max_age_days=7, pin=PIN, now=NOW)

    def test_save_rejects_mismatched_provenance_and_leaves_nothing(self):
        other = enc(doc(ids=IDS[:-1] + ("CVE-2031-0001",)))
        with self.assertRaises(kp.KevProvenanceError):
            kp.save_kev_artifact(other, self.prov, self.dir)
        self.assertEqual(os.listdir(self.dir), [])

    def test_save_no_partial_pair(self):
        (self.dir / kp.RECORD_NAME).write_text("pre-existing")
        with self.assertRaises(kp.KevProvenanceError):
            kp.save_kev_artifact(self.raw, self.prov, self.dir)
        self.assertEqual(os.listdir(self.dir), [kp.RECORD_NAME])
        d2 = self.dir / "race"
        d2.mkdir()
        real_link = os.link
        def flaky(src, dst, *a, **k):
            if str(dst).endswith(kp.RECORD_NAME):
                raise FileExistsError(dst)
            return real_link(src, dst, *a, **k)
        from unittest import mock
        with mock.patch.object(kp.os, "link", flaky), self.assertRaises(kp.KevProvenanceError):
            kp.save_kev_artifact(self.raw, self.prov, d2)
        self.assertEqual(os.listdir(d2), [])


if __name__ == "__main__":
    unittest.main()
