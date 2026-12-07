"""Offline tests for tools/proofs/kev_fetch_once.py (no network: fake connections, sockets blocked)."""
import hashlib
import importlib.util
import json
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("kev_fetch_once", ROOT / "tools" / "proofs" / "kev_fetch_once.py")
kf = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = kf
_spec.loader.exec_module(kf)

BODY = b'{"catalogVersion": "1", "vulnerabilities": []}'
CDN_HEADERS = [
    ("Content-Type", "application/json"), ("ETag", '"abc"'), ("Last-Modified", "Fri, 04 Dec 2026 18:49:17 GMT"),
    ("Date", "Mon, 07 Dec 2026 11:21:44 GMT"), ("X-Cache", "HIT"), ("Source-Age", "128"),
    ("X-GitHub-Request-Id", "81B2:SECRET-ID"), ("x-github-edge-region", "someregion"),
    ("X-Served-By", "cache-xyz1234-XYZ"), ("X-Fastly-Request-ID", "deadbeef"), ("Via", "1.1 varnish"),
    ("X-Timer", "S1,VS0,VE3"), ("CF-Ray", "8abc-LHR"), ("X-Amz-Cf-Pop", "FRA56-P1"), ("Set-Cookie", "a=b"),
    ("X-Request-Id", "req-1"), ("Server", "edge-host-7"),
]
FORBIDDEN_VALUES = ("SECRET-ID", "someregion", "cache-xyz", "deadbeef", "varnish", "S1,VS0", "8abc-LHR",
                    "FRA56", "a=b", "req-1", "edge-host-7")


class _Resp:
    def __init__(self, status=200, body=BODY, headers=CDN_HEADERS):
        self.status, self._body, self._headers = status, body, headers

    def getheaders(self):
        return list(self._headers)

    def read(self, n):
        return self._body[:n]


class _Sock:
    def __init__(self, sans):
        self._sans = sans

    def version(self):
        return "TLSv1.3"

    def getpeercert(self):
        return {"subject": ((("commonName", "x"),),), "issuer": ((("commonName", "ca"),),),
                "notBefore": "a", "notAfter": "b", "subjectAltName": tuple(("DNS", s) for s in self._sans)}


class _Conn:
    calls = []

    def __init__(self, host, resp=None, sans=None):
        self.host, self.resp = host, resp or _Resp()
        self.sock = _Sock(sans if sans is not None else [host])

    def request(self, method, path, headers):
        _Conn.calls.append((self.host, method, path, dict(headers)))

    def getresponse(self):
        return self.resp

    def close(self):
        pass


def _blocked(*_a, **_k):
    raise AssertionError("network access attempted in an offline test")


class FetchOnceTests(unittest.TestCase):
    def setUp(self):
        _Conn.calls = []
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "fetch"
        patches = [mock.patch.object(socket, "create_connection", _blocked),
                   mock.patch.object(socket.socket, "connect", _blocked)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def test_location_and_request_id_headers_are_never_recorded(self):
        doc = kf.run(self.out, connect=lambda host: _Conn(host))
        text = (self.out / "fetch-record.json").read_text()
        for value in FORBIDDEN_VALUES:
            self.assertNotIn(value, text)
        for rec in doc["records"]:
            names = {k.lower() for k, _ in rec["response_headers"]}
            self.assertLessEqual(names, kf.RECORDED_HEADERS)
            self.assertEqual(names, {"content-type", "etag", "last-modified", "date", "source-age"})
            self.assertNotIn("peer_san_dns", rec["tls"])
            self.assertTrue(rec["tls"]["san_covers_host"])

    def test_allowlist_has_no_identifying_header(self):
        for name in ("x-cache", "x-cache-hits", "x-github-request-id", "x-github-edge-region", "x-served-by", "x-fastly-request-id", "via",
                     "x-timer", "cf-ray", "x-amz-cf-pop", "x-amz-cf-id", "set-cookie", "server", "x-request-id"):
            self.assertNotIn(name, kf.RECORDED_HEADERS)

    def test_one_get_per_allowlisted_url_and_exact_bytes(self):
        doc = kf.run(self.out, connect=lambda host: _Conn(host))
        self.assertEqual([c[1] for c in _Conn.calls], ["GET", "GET"])
        self.assertEqual({r["requested_url"] for r in doc["records"]}, set(kf.kp.DEFAULT_ALLOWED_URLS))
        for rec in doc["records"]:
            self.assertEqual((self.out / rec["saved_as"]).read_bytes(), BODY)
            self.assertEqual(rec["sha256"], hashlib.sha256(BODY).hexdigest())
            self.assertEqual(rec["redirects_followed"], 0)
        self.assertEqual({c[3]["User-Agent"] for c in _Conn.calls}, {kf.USER_AGENT})

    def test_redirect_or_error_is_recorded_not_followed_or_retried(self):
        doc = kf.run(self.out, connect=lambda host: _Conn(host, resp=_Resp(status=302, body=b"")))
        self.assertEqual(len(_Conn.calls), 2)
        for rec in doc["records"]:
            self.assertIn("not followed, no retry", rec["error"])
            self.assertNotIn("saved_as", rec)

    def test_san_mismatch_is_recorded(self):
        doc = kf.run(self.out, connect=lambda host: _Conn(host, sans=["other.example"]))
        self.assertFalse(any(r["tls"]["san_covers_host"] for r in doc["records"]))

    def test_san_wildcard_matching(self):
        cert = lambda *sans: {"subjectAltName": tuple(("DNS", s) for s in sans)}
        self.assertTrue(kf._san_covers("www.cisa.gov", cert("*.cisa.gov")))
        self.assertTrue(kf._san_covers("raw.githubusercontent.com", cert("*.github.io", "*.githubusercontent.com")))
        self.assertTrue(kf._san_covers("WWW.CISA.GOV", cert("www.cisa.gov")))
        for host, san in (("a.www.cisa.gov", "*.cisa.gov"), ("cisa.gov", "*.cisa.gov"), ("xcisa.gov", "*.cisa.gov"),
                          ("raw.githubusercontent.com", "*.com"), ("www.cisa.gov", "*")):
            with self.subTest(host=host, san=san):
                self.assertFalse(kf._san_covers(host, cert(san)))

    def test_refuses_non_empty_dir_and_non_allowlisted_url(self):
        self.out.mkdir()
        (self.out / "x").write_text("x")
        with self.assertRaises(SystemExit):
            kf.run(self.out, connect=lambda host: _Conn(host))
        with self.assertRaises(ValueError):
            kf.fetch_one(0, "https://example.com/kev.json", self.out, connect=lambda host: _Conn(host))
        self.assertEqual(_Conn.calls, [])

    def test_not_referenced_by_any_workflow_or_tool(self):
        for wf in (ROOT / ".github" / "workflows").glob("*.y*ml"):
            self.assertNotIn("kev_fetch_once", wf.read_text(), wf.name)
        for py in (ROOT / "tools").rglob("*.py"):
            if py.name in ("kev_fetch_once.py", "test_kev_fetch_once.py"):
                continue
            self.assertNotIn("kev_fetch_once", py.read_text(errors="replace"), str(py))


if __name__ == "__main__":
    unittest.main()
