"""Reviewed one-shot KEV catalog fetch for a separately authorized pin refresh (DEV-010 KEV pin).

Not run by CI, by any workflow or by any other tool: a person runs it once per founder-authorized refresh, with
`python3 -I tools/proofs/kev_fetch_once.py OUT_DIR`. One HTTPS GET per URL in
kev_provenance.DEFAULT_ALLOWED_URLS; no retries; no redirects followed; 16 MiB cap; default TLS verification.

Privacy: only response headers on RECORDED_HEADERS are written (an allowlist), so CDN location headers
(x-github-edge-region, X-Served-By, ...) and CDN request IDs (X-GitHub-Request-Id, X-Fastly-Request-ID, ...)
are never recorded, including ones a CDN adds later. The peer certificate is reduced to subject, issuer,
validity and whether its SAN list covers the requested host. The User-Agent names the tool only.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import os
import ssl
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kev_provenance as kp  # noqa: E402

SCHEMA = "sebaverse.kev-fetch-record.v2"
USER_AGENT = "sebaverse-kev-pin-fetch/2 (data-only, one request per URL)"
URLS = tuple(sorted(kp.DEFAULT_ALLOWED_URLS))
# Provenance-relevant, non-identifying headers. X-Cache is excluded: some CDNs (e.g. Akamai) put an edge hostname
# in it. Everything else is dropped before it is written anywhere.
RECORDED_HEADERS = frozenset({
    "content-type", "content-length", "content-encoding", "last-modified", "etag", "date", "cache-control",
    "expires", "age", "source-age", "strict-transport-security",
    "x-content-type-options",
})


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def filter_headers(headers) -> list:
    """Keep only allowlisted headers, in order, as [name, value] pairs."""
    return [[k, v] for k, v in headers if isinstance(k, str) and k.lower() in RECORDED_HEADERS]


def _san_covers(host: str, cert: dict) -> bool:
    names = [v.lower() for k, v in cert.get("subjectAltName", ()) if k == "DNS"]
    host = host.lower()
    for n in names:
        if n == host or (n.startswith("*.") and host.count(".") == n.count(".") and host.endswith(n[1:])):
            return True
    return False


def fetch_one(index: int, url: str, out_dir: Path, connect=None) -> dict:
    """One GET; never retried. `connect(host)` returns an http.client-style connection (tests inject a fake)."""
    if url not in kp.DEFAULT_ALLOWED_URLS:
        raise ValueError(f"refusing non-allowlisted URL: {url}")
    parts = urlsplit(url)
    rec = {"index": index, "requested_url": url, "method": "GET", "user_agent": USER_AGENT,
           "redirects_followed": 0, "tls_verification": "ssl.create_default_context() (system trust store)"}
    if connect is None:
        ctx = ssl.create_default_context()
        connect = lambda host: http.client.HTTPSConnection(host, 443, timeout=60, context=ctx)  # noqa: E731
    conn = connect(parts.hostname)
    rec["started_at"] = _now()
    try:
        conn.request("GET", parts.path, headers={"User-Agent": USER_AGENT, "Accept": "application/json",
                                                  "Accept-Encoding": "identity"})
        sock = getattr(conn, "sock", None)
        if sock is not None and hasattr(sock, "getpeercert"):
            cert = sock.getpeercert() or {}
            rec["tls"] = {"version": sock.version(), "peer_subject": cert.get("subject"),
                          "peer_issuer": cert.get("issuer"), "peer_not_before": cert.get("notBefore"),
                          "peer_not_after": cert.get("notAfter"),
                          "san_covers_host": _san_covers(parts.hostname, cert)}
        resp = conn.getresponse()
        rec["http_status"] = resp.status
        rec["response_headers"] = filter_headers(resp.getheaders())
        if resp.status != 200:
            rec["error"] = f"non-200 status {resp.status}; not followed, no retry"
            rec["finished_at"] = _now()
            return rec
        body = resp.read(kp.MAX_KEV_BYTES + 1)
        rec["finished_at"] = _now()
    except Exception as exc:  # recorded, never retried
        rec["finished_at"] = _now()
        rec["error"] = f"{type(exc).__name__}: {str(exc)[:200]}"  # capped: may echo server-supplied text
        return rec
    finally:
        conn.close()
    if len(body) > kp.MAX_KEV_BYTES:
        rec["error"] = f"body exceeds {kp.MAX_KEV_BYTES} bytes; discarded"
        return rec
    name = f"source-{index}.bytes"
    fd = os.open(out_dir / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o444)
    with os.fdopen(fd, "wb") as fh:
        fh.write(body)
    rec.update({"final_url": url, "saved_as": name, "byte_length": len(body),
                "sha256": hashlib.sha256(body).hexdigest()})
    return rec


def run(out_dir: Path, connect=None) -> dict:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if any(out_dir.iterdir()):
        raise SystemExit("refusing: output directory is not empty")
    doc = {"schema": SCHEMA, "script": "tools/proofs/kev_fetch_once.py", "python": sys.version.split()[0],
           "openssl": ssl.OPENSSL_VERSION, "records": [fetch_one(i, u, out_dir, connect) for i, u in enumerate(URLS)]}
    with open(out_dir / "fetch-record.json", "x", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)
        fh.write("\n")
    return doc


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python3 -I tools/proofs/kev_fetch_once.py OUT_DIR")
    result = run(Path(sys.argv[1]))
    print(json.dumps([{k: r.get(k) for k in ("requested_url", "http_status", "byte_length", "sha256", "error")}
                      for r in result["records"]], indent=2))
