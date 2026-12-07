"""DEV-010 P2: offline tests for the KEV pin controls in tools/proofs/kev_provenance.py.

Synthetic catalogs (600+ CVE-2026-xxxx ids) and synthetic pins only; no network, no real pin.
"""
import copy
import hashlib
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("kev_provenance", ROOT / "tools" / "proofs" / "kev_provenance.py")
kp = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = kp
_spec.loader.exec_module(kp)
_fx_spec = importlib.util.spec_from_file_location("kev_pin_fixture", ROOT / "tools" / "tests" / "kev_pin_fixture.py")
fx = importlib.util.module_from_spec(_fx_spec)
_fx_spec.loader.exec_module(fx)

NOW = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)
IDS = tuple(f"CVE-2026-{n:04d}" for n in range(1000, 1620))
FETCHED = "2026-12-07T10:00:00Z"


def catalog(ids=IDS, version="2026.12.06", released="2026-12-06T15:00:00Z"):
    return json.dumps({"title": "SYNTHETIC KEV fixture", "catalogVersion": version, "dateReleased": released,
                       "count": len(ids), "vulnerabilities": [{"cveID": i} for i in ids]}).encode()


RAW = catalog()


def pin(raw=RAW, **over):
    return fx.synthetic_pin(raw, now=NOW, **over)


class PinTestCase(unittest.TestCase):
    def assertReason(self, reason, fn, *a, **kw):
        with self.assertRaises(kp.KevPinError) as cm:
            fn(*a, **kw)
        self.assertEqual(cm.exception.reason, reason, str(cm.exception))
        self.assertTrue(str(cm.exception).startswith(reason + ":"))
        self.assertIsInstance(cm.exception, ValueError)
        return cm.exception


class LoadKevPinTests(PinTestCase):
    def test_valid_pin_from_mapping_and_file(self):
        p = pin()
        loaded = kp.load_kev_pin(p)
        self.assertEqual((loaded.catalogVersion, loaded.count, loaded.sha256),
                         ("2026.12.06", 620, hashlib.sha256(RAW).hexdigest()))
        with tempfile.TemporaryDirectory() as td:
            path = fx.write_pin(Path(td) / "pin.json", p)
            from_file = kp.load_kev_pin(path)
            self.assertEqual(from_file.pin_sha256, hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertIs(kp.load_kev_pin(from_file), from_file)
        self.assertEqual(kp.load_kev_pin({**p, "previous_pin_sha256": "a" * 64}).previous_pin_sha256, "a" * 64)

    def test_missing_pin(self):
        self.assertReason("kev_pin_missing", kp.load_kev_pin, None)
        with tempfile.TemporaryDirectory() as td:
            self.assertReason("kev_pin_missing", kp.load_kev_pin, Path(td) / "absent.json")
            self.assertReason("kev_pin_missing", kp.load_kev_pin, str(Path(td) / "absent.json"))

    def test_unknown_or_missing_fields_and_bad_values_are_malformed(self):
        p = pin()
        cases = {"unknown field": {**p, "note": "x"}, "schema": {**p, "schema": "sebaverse.kev-pin.v2"},
                 "count bool": {**p, "count": True}, "count zero": {**p, "count": 0},
                 "sha upper": {**p, "sha256": p["sha256"].upper()}, "reviewer blank": {**p, "reviewer": " "},
                 "reviewed naive": {**p, "reviewed_at": "2026-12-07T11:00:00"},
                 "expires garbage": {**p, "pin_expires_at": "tomorrow"},
                 "dateReleased bad": {**p, "dateReleased": "yesterday"},
                 "previous bad": {**p, "previous_pin_sha256": "x"}, "sources not list": {**p, "sources": {}},
                 "not object": [p]}
        for key in p:
            cases["missing " + key] = {k: v for k, v in p.items() if k != key}
        for key in p["sources"][0]:
            q = copy.deepcopy(p)
            del q["sources"][0][key]
            cases["source missing " + key] = q
        for field, value in (("http_status", 301), ("http_status", True), ("http_status", "200"),
                             ("sha256", "z" * 64), ("count", -1), ("catalogVersion", ""),
                             ("fetched_at", "2026-12-07T13:00:00Z"),  # after reviewed_at
                             ("cve_set_sha256", "nope"), ("extra", 1)):
            q = copy.deepcopy(p)
            q["sources"][1][field] = value
            cases[f"source {field}={value!r}"] = q
        for name, bad in cases.items():
            with self.subTest(name):
                self.assertReason("kev_pin_malformed", kp.load_kev_pin, bad)

    def test_reviewed_at_must_precede_expiry(self):
        p = pin()
        self.assertReason("kev_pin_malformed", kp.load_kev_pin, {**p, "pin_expires_at": p["reviewed_at"]})
        earlier = fx.stamp(NOW - timedelta(days=1))
        self.assertReason("kev_pin_malformed", kp.load_kev_pin, {**p, "pin_expires_at": earlier})

    def test_source_shape_single_triple_duplicate_and_non_allowlisted(self):
        p = pin()
        single = {**p, "sources": p["sources"][:1]}
        triple = {**p, "sources": p["sources"] + p["sources"][:1]}
        same_url = copy.deepcopy(p)
        same_url["sources"][1]["final_url"] = same_url["sources"][0]["final_url"]
        off_list = copy.deepcopy(p)
        off_list["sources"][1]["final_url"] = "https://example.invalid/known_exploited_vulnerabilities.json"
        http = copy.deepcopy(p)
        http["sources"][0]["final_url"] = http["sources"][0]["final_url"].replace("https://", "http://")
        for name, bad in (("single", single), ("triple", triple), ("same url twice", same_url),
                          ("non-allowlisted", off_list), ("http", http)):
            with self.subTest(name):
                self.assertReason("kev_pin_malformed", kp.load_kev_pin, bad)

    def test_sources_disagree(self):
        p = pin()
        version = copy.deepcopy(p)
        version["sources"][1]["catalogVersion"] = "2026.12.05"
        count = copy.deepcopy(p)
        count["sources"][1]["count"] = 619
        bytes_differ = copy.deepcopy(p)
        bytes_differ["sources"][1]["sha256"] = "b" * 64
        set_differ = copy.deepcopy(pin(with_cve_set=True))
        set_differ["sources"][1].update(sha256="b" * 64, cve_set_sha256="c" * 64)
        pin_vs_sources = {**p, "sha256": "d" * 64}
        pin_version_vs_sources = {**p, "catalogVersion": "2026.12.04"}
        pin_count_vs_sources = {**p, "count": p["count"] + 1}
        for name, bad in (("version", version), ("count", count), ("bytes, no set digest", bytes_differ),
                          ("bytes and set digest", set_differ), ("pin vs sources", pin_vs_sources),
                          ("pin version vs sources", pin_version_vs_sources),
                          ("pin count vs sources", pin_count_vs_sources)):
            with self.subTest(name):
                self.assertReason("kev_sources_disagree", kp.load_kev_pin, bad)
        # Byte shas may differ when both sources carry the same cveID-set digest; the pin names one of them.
        ok = copy.deepcopy(pin(with_cve_set=True))
        ok["sources"][1]["sha256"] = "b" * 64
        self.assertEqual(kp.load_kev_pin(ok).sha256, hashlib.sha256(RAW).hexdigest())

    def test_pin_file_hardening(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            dup = d / "dup.json"
            dup.write_text(json.dumps(pin()).replace('"schema"', '"count": 1, "schema"', 1))
            link = d / "link.json"
            link.symlink_to(fx.write_pin(d / "real.json", pin()))
            big = d / "big.json"
            big.write_bytes(b" " * (kp.MAX_PIN_BYTES + 1))
            for bad in (dup, link, d, big, 5, "pin\0.json"):
                with self.subTest(repr(bad)):
                    self.assertReason("kev_pin_malformed", kp.load_kev_pin, bad)


class VerifyAgainstPinTests(PinTestCase):
    def test_verifies_bytes_and_path(self):
        self.assertEqual(len(kp.verify_against_pin(RAW, pin(), now=NOW)), 620)
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "kev.json"
            path.write_bytes(RAW)
            self.assertEqual(len(kp.verify_against_pin(path, pin(with_cve_set=True), now=NOW)), 620)

    def test_bytes_missing(self):
        for raw in (None, b""):
            with self.subTest(repr(raw)):
                self.assertReason("kev_bytes_missing", kp.verify_against_pin, raw, pin(), now=NOW)
        with tempfile.TemporaryDirectory() as td:
            self.assertReason("kev_bytes_missing", kp.verify_against_pin, Path(td) / "kev.json", pin(), now=NOW)

    def test_pin_missing(self):
        self.assertReason("kev_pin_missing", kp.verify_against_pin, RAW, None, now=NOW)

    def test_expiry_boundary(self):
        p = pin()
        expires = datetime.fromisoformat(p["pin_expires_at"].replace("Z", "+00:00"))
        self.assertEqual(len(kp.verify_against_pin(RAW, p, now=expires - timedelta(microseconds=1))), 620)
        self.assertReason("kev_pin_expired", kp.verify_against_pin, RAW, p, now=expires)
        self.assertReason("kev_pin_expired", kp.verify_against_pin, RAW, p, now=expires + timedelta(days=1))
        with self.assertRaises(kp.KevProvenanceError):
            kp.verify_against_pin(RAW, p, now=datetime(2026, 12, 7))  # naive clock refused

    def test_digest_mismatch(self):
        tampered = RAW.replace(b"CVE-2026-1000", b"CVE-2026-9999", 1)
        self.assertReason("kev_digest_mismatch", kp.verify_against_pin, tampered, pin(), now=NOW)
        self.assertReason("kev_digest_mismatch", kp.verify_against_pin, RAW + b" ", pin(), now=NOW)
        # Bytes hash to the pin, but the pinned sources' cveID-set digest names a different set.
        wrong_set = pin(with_cve_set=True)
        for s in wrong_set["sources"]:
            s["cve_set_sha256"] = "e" * 64
        self.assertReason("kev_digest_mismatch", kp.verify_against_pin, RAW, wrong_set, now=NOW)

    def test_version_mismatch(self):
        p = pin()
        for field, value in (("catalogVersion", "2026.12.07"), ("dateReleased", "2026-12-06T15:00:00+00:00"),
                             ("count", 621)):
            q = copy.deepcopy(p)
            q[field] = value
            if field in ("catalogVersion", "count"):
                for s in q["sources"]:
                    s[field] = value
            with self.subTest(field):
                self.assertReason("kev_version_mismatch", kp.verify_against_pin, RAW, q, now=NOW)

    def test_min_count_remains_a_secondary_sanity_check(self):
        small = catalog(IDS[:3])
        self.assertReason("kev_pin_malformed", kp.verify_against_pin, small, pin(small), now=NOW)
        self.assertEqual(len(kp.verify_against_pin(small, pin(small), now=NOW, min_count=3)), 3)
        self.assertReason("kev_pin_malformed", kp.verify_against_pin, RAW, pin(), now=NOW, min_count=621)


class ConsumerPinRequirementTests(PinTestCase):
    def setUp(self):
        self.prov = kp.parse_kev_bytes(RAW, source_url=fx.URLS[0], fetched_at=FETCHED)
        self.rec = self.prov.to_record()

    def test_verify_kev_provenance_requires_pin(self):
        self.assertReason("kev_pin_missing", kp.verify_kev_provenance, self.rec, RAW, max_age_days=7, now=NOW)
        self.assertEqual(kp.verify_kev_provenance(self.rec, RAW, max_age_days=7, pin=pin(), now=NOW), self.prov.cve_ids)
        other = catalog(IDS[:-1] + ("CVE-2026-9999",))
        self.assertReason("kev_digest_mismatch", kp.verify_kev_provenance, self.rec, RAW, max_age_days=7,
                          pin=pin(other), now=NOW)
        expired = pin(expires_after=timedelta(minutes=1))
        self.assertReason("kev_pin_expired", kp.verify_kev_provenance, self.rec, RAW, max_age_days=7,
                          pin=expired, now=NOW + timedelta(minutes=1))

    def test_require_kev_for_gate_requires_pin_first(self):
        summary = {"kev_matches": 0, "kev_provenance": self.rec}
        self.assertReason("kev_pin_missing", kp.require_kev_for_gate, summary, RAW,
                          scanned_id_groups=[], max_age_days=7, now=NOW)
        self.assertReason("kev_pin_missing", kp.require_kev_for_gate, {}, None,
                          scanned_id_groups=[], max_age_days=7, now=NOW)
        self.assertReason("kev_bytes_missing", kp.require_kev_for_gate, summary, None,
                          scanned_id_groups=[], max_age_days=7, pin=pin(), now=NOW)
        self.assertEqual(len(kp.require_kev_for_gate(summary, RAW, scanned_id_groups=[["CVE-2030-0001"]],
                                                     max_age_days=7, pin=pin(), now=NOW)), 620)


class ReviewPinChangeTests(PinTestCase):
    def test_reports_added_and_removed_without_accepting(self):
        new_ids = IDS[2:] + ("CVE-2026-7001", "CVE-2026-7002", "CVE-2026-7003")
        new_raw = catalog(new_ids, version="2026.12.07", released="2026-12-07T09:00:00Z")
        old = pin()
        new = pin(new_raw, previous_pin_sha256=kp.load_kev_pin(old).pin_sha256)
        out = kp.review_pin_change(old, new, RAW, new_raw)
        self.assertEqual(out["added"], ["CVE-2026-7001", "CVE-2026-7002", "CVE-2026-7003"])
        self.assertEqual(out["removed"], ["CVE-2026-1000", "CVE-2026-1001"])
        self.assertIs(out["accepted"], False)
        self.assertIs(out["requires_human_review"], True)

    def test_refuses_version_and_date_regression(self):
        older = catalog(version="2026.12.05", released="2026-12-05T15:00:00Z")
        self.assertReason("kev_version_regression", kp.review_pin_change, pin(), pin(older), RAW, older)
        same_version_older_date = catalog(released="2026-12-06T14:00:00Z")
        self.assertReason("kev_version_regression", kp.review_pin_change, pin(), pin(same_version_older_date),
                          RAW, same_version_older_date)
        non_numeric = catalog(version="v-next", released="2026-12-07T09:00:00Z")
        self.assertReason("kev_version_regression", kp.review_pin_change, pin(), pin(non_numeric), RAW, non_numeric)

    def test_numeric_not_lexicographic_version_order(self):
        old_raw = catalog(version="2026.9.30", released="2026-09-30T00:00:00Z")
        new_raw = catalog(version="2026.10.01", released="2026-10-01T00:00:00Z")
        self.assertEqual(kp.review_pin_change(pin(old_raw), pin(new_raw), old_raw, new_raw)["removed"], [])

    def test_refuses_mismatched_bytes_and_broken_chain(self):
        new_raw = catalog(version="2026.12.07", released="2026-12-07T09:00:00Z")
        self.assertReason("kev_digest_mismatch", kp.review_pin_change, pin(), pin(new_raw), RAW, RAW)
        self.assertReason("kev_digest_mismatch", kp.review_pin_change, pin(), pin(new_raw), new_raw, new_raw)
        self.assertReason("kev_pin_chain_mismatch", kp.review_pin_change, pin(),
                          pin(new_raw, previous_pin_sha256="f" * 64), RAW, new_raw)
        self.assertReason("kev_pin_missing", kp.review_pin_change, None, pin(new_raw), RAW, new_raw)


class PinAgePolicyTests(PinTestCase):
    """Founder AUTH-043: 7-day maximum pin age; expiry blocks acceptance, not refresh."""

    def test_max_age_is_seven_days_from_earliest_retrieval(self):
        self.assertEqual(kp.MAX_PIN_AGE_DAYS, 7)
        fetched = NOW - timedelta(minutes=35)  # fixture: reviewed = NOW-30m, fetched = reviewed-5m
        exact = fx.stamp(fetched + timedelta(days=7))
        self.assertEqual(kp.load_kev_pin(pin(pin_expires_at=exact)).pin_expires_at, exact)
        over = fx.stamp(fetched + timedelta(days=7, seconds=1))
        self.assertReason("kev_pin_malformed", kp.load_kev_pin, pin(pin_expires_at=over))
        long = pin(expires_after=timedelta(days=30))
        self.assertReason("kev_pin_malformed", kp.load_kev_pin, long)

    def test_age_measured_from_earliest_source(self):
        p = pin(pin_expires_at=fx.stamp(NOW + timedelta(days=6)))
        p["sources"][1]["fetched_at"] = fx.stamp(NOW - timedelta(days=1, minutes=1))
        p["reviewed_at"] = fx.stamp(NOW - timedelta(minutes=1))
        self.assertReason("kev_pin_malformed", kp.load_kev_pin, p)

    def test_expired_pin_blocks_acceptance_but_not_refresh(self):
        old = pin()
        later = NOW + timedelta(days=3)
        self.assertReason("kev_pin_expired", kp.verify_against_pin, RAW, old, now=later)
        # Refresh: the expired old pin still loads and is compared with its replacement.
        self.assertIsNotNone(kp.load_kev_pin(old))
        new_ids = IDS + ("CVE-2026-9999",)
        new_raw = catalog(new_ids, version="2026.12.09", released="2026-12-09T15:00:00Z")
        new = fx.synthetic_pin(new_raw, now=later)
        out = kp.review_pin_change(old, new, RAW, new_raw)
        self.assertEqual(out["added"], ["CVE-2026-9999"])
        self.assertFalse(out["accepted"])
        self.assertEqual(len(kp.verify_against_pin(new_raw, new, now=later)), len(new_ids))


class CommittedRealPinTests(unittest.TestCase):
    """AUTH-043/AUTH-049: the committed pin, its preserved evidence and its chain. Clock-free (fixed `now`), so it
    never time-bombs. Evidence is located by matching every source's sha256, URL and fetched_at against a preserved
    fetch record, so a refresh cannot point the pin at bytes or times that were not recorded."""

    PIN_PATH = ROOT / "infra" / "security" / "kev-pin.json"
    EVIDENCE_ROOT = ROOT / "development" / "evidence"
    INITIAL = EVIDENCE_ROOT / "kev-pin-initial-2026-12-07" / "raw"

    @classmethod
    def evidence_for(cls, p):
        """Return the raw/ directory whose fetch record matches every source of pin `p` exactly."""
        want = {(s["final_url"], s["sha256"], s["fetched_at"]) for s in p.sources}
        found = []
        for rec_path in sorted(cls.EVIDENCE_ROOT.glob("kev-pin-*/raw/fetch-record.json")):
            rec = json.loads(rec_path.read_text(encoding="utf-8"))
            got = {(r["final_url"], r["sha256"], r["finished_at"]) for r in rec["records"]}
            if got == want:
                found.append(rec_path.parent)
        assert len(found) == 1, f"expected exactly one matching fetch record, found {found}"
        return found[0]

    def verify_evidence(self, p, raw_dir):
        reviewed = datetime.fromisoformat(p.reviewed_at.replace("Z", "+00:00"))
        rec = json.loads((raw_dir / "fetch-record.json").read_text(encoding="utf-8"))
        by_url = {r["final_url"]: r for r in rec["records"]}
        for s in p.sources:
            r = by_url[s["final_url"]]
            self.assertEqual(s["fetched_at"], r["finished_at"])  # retrieval time is the recorded finish time
            self.assertEqual(s["http_status"], r["http_status"])
            ids = kp.verify_against_pin(raw_dir / r["saved_as"], p, now=reviewed)
            self.assertEqual(len(ids), p.count)

    def test_committed_pin_loads_and_matches_its_preserved_copies(self):
        p = kp.load_kev_pin(self.PIN_PATH)
        self.assertEqual({s["final_url"] for s in p.sources}, set(kp.DEFAULT_ALLOWED_URLS))
        self.verify_evidence(p, self.evidence_for(p))
        self.assertNotIn("PENDING", p.reviewer)

    def test_pin_chain_reaches_the_initial_pin(self):
        p = kp.load_kev_pin(self.PIN_PATH)
        seen = 0
        while p.previous_pin_sha256 is not None:
            prev_path = self.evidence_for(p).parent / "previous-pin.json"
            prev = kp.load_kev_pin(prev_path)
            self.assertEqual(prev.pin_sha256, p.previous_pin_sha256)
            self.verify_evidence(prev, self.evidence_for(prev))
            p, seen = prev, seen + 1
            self.assertLess(seen, 50)
        self.assertEqual(self.evidence_for(p), self.INITIAL)  # first pin: no historical comparison available

    def test_refresh_comparison_is_preserved(self):
        p = kp.load_kev_pin(self.PIN_PATH)
        if p.previous_pin_sha256 is None:
            self.skipTest("first pin has no comparison")
        cmp_path = self.evidence_for(p).parent / "comparison.json"
        cmp = json.loads(cmp_path.read_text(encoding="utf-8"))
        self.assertEqual(cmp["old_pin_sha256"], p.previous_pin_sha256)
        self.assertEqual(cmp["new_pin_sha256"], p.pin_sha256)
        self.assertFalse(cmp["accepted"])
        self.assertTrue(cmp["requires_human_review"])
        prev_path = self.evidence_for(p).parent / "previous-pin.json"
        prev = kp.load_kev_pin(prev_path)
        old_raw = next(self.evidence_for(prev).glob("source-*.bytes"))
        new_raw = next(self.evidence_for(p).glob("source-*.bytes"))
        self.assertEqual(kp.review_pin_change(prev_path, self.PIN_PATH, old_raw, new_raw), cmp)  # recomputed, not trusted

    def test_committed_pin_is_within_seven_days(self):
        p = kp.load_kev_pin(self.PIN_PATH)
        ts = lambda v: datetime.fromisoformat(v.replace("Z", "+00:00"))
        earliest = min(ts(s["fetched_at"]) for s in p.sources)
        self.assertLessEqual(ts(p.pin_expires_at) - earliest, timedelta(days=7))

    def test_code_has_no_default_pin_path_or_refresh_scheduler(self):
        src = (ROOT / "tools" / "proofs" / "kev_provenance.py").read_text()
        self.assertNotIn("kev-pin.json", src)
        for name in ("PIN_TTL", "DEFAULT_PIN", "PIN_MAX_AGE", "REFRESH"):
            self.assertNotIn(name, src)

    # AUTH-045 activated the pin in workflows (A2/A2b); the workflow guards moved to test_kev_consumers.py.



class HandBuiltPinTest(PinTestCase):
    def test_hand_built_or_replaced_pin_is_refused(self):
        import dataclasses
        good = kp.load_kev_pin(pin())
        self.assertIs(kp.load_kev_pin(good), good)
        forged = kp.KevPin(**{f.name: getattr(good, f.name) for f in dataclasses.fields(kp.KevPin) if f.init})
        replaced = dataclasses.replace(good, pin_expires_at="2099-01-01T00:00:00+00:00", sources=())
        for bad in (forged, replaced):
            self.assertReason("kev_pin_malformed", kp.load_kev_pin, bad)
            self.assertReason("kev_pin_malformed", kp.verify_against_pin, RAW, bad, now=NOW)

    def test_minted_pin_without_matching_source_fails_typed(self):
        import copy as _copy
        forged = _copy.copy(kp.load_kev_pin(pin()))
        object.__setattr__(forged, "sources", ())  # in-process tamper after minting
        self.assertReason("kev_pin_malformed", kp.verify_against_pin, RAW, forged, now=NOW)


if __name__ == "__main__":
    unittest.main()
