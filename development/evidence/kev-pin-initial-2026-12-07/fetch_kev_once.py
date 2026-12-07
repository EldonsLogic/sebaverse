"""AUTH-043: one data-only HTTPS GET per allowlisted KEV URL. No retries, no redirects, no parsing.

Usage: python3 -I fetch_kev_once.py OUT_DIR
Writes OUT_DIR/source-<n>.bytes and OUT_DIR/fetch-record.json. Refuses if OUT_DIR is not empty.
"""
import hashlib, http.client, json, os, ssl, sys
from datetime import datetime, timezone
from urllib.parse import urlsplit

URLS = (
    "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json",
    "https://raw.githubusercontent.com/cisagov/kev-data/main/known_exploited_vulnerabilities.json",
)
MAX_BYTES = 16 * 1024 * 1024
UA = "sebaverse-kev-pin-fetch/1 (data-only, one request per URL)"


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def fetch(index, url, out_dir):
    parts = urlsplit(url)
    rec = {"index": index, "requested_url": url, "method": "GET", "user_agent": UA,
           "redirects_followed": 0, "tls_verification": "ssl.create_default_context() (system trust store)"}
    ctx = ssl.create_default_context()
    conn = http.client.HTTPSConnection(parts.hostname, 443, timeout=60, context=ctx)
    rec["started_at"] = now()
    try:
        conn.request("GET", parts.path, headers={"User-Agent": UA, "Accept": "application/json",
                                                  "Accept-Encoding": "identity"})
        cert = conn.sock.getpeercert()
        rec["tls"] = {"version": conn.sock.version(), "cipher": conn.sock.cipher()[0],
                      "peer_subject": cert.get("subject"), "peer_issuer": cert.get("issuer"),
                      "peer_not_before": cert.get("notBefore"), "peer_not_after": cert.get("notAfter"),
                      "peer_san_dns": [v for k, v in cert.get("subjectAltName", ()) if k == "DNS"][:20]}
        resp = conn.getresponse()
        rec["http_status"] = resp.status
        rec["response_headers"] = [[k, v] for k, v in resp.getheaders()]
        if resp.status != 200:
            rec["error"] = f"non-200 status {resp.status}; not followed, no retry"
            rec["finished_at"] = now()
            return rec
        body = resp.read(MAX_BYTES + 1)
        rec["finished_at"] = now()
    except Exception as exc:  # recorded, never retried
        rec["finished_at"] = now()
        rec["error"] = f"{type(exc).__name__}: {exc}"
        return rec
    finally:
        conn.close()
    if len(body) > MAX_BYTES:
        rec["error"] = f"body exceeds {MAX_BYTES} bytes; discarded"
        return rec
    name = f"source-{index}.bytes"
    fd = os.open(os.path.join(out_dir, name), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o444)
    with os.fdopen(fd, "wb") as fh:
        fh.write(body)
    rec.update({"final_url": url, "saved_as": name, "byte_length": len(body),
                "sha256": hashlib.sha256(body).hexdigest()})
    return rec


def main():
    out_dir = sys.argv[1]
    os.makedirs(out_dir, exist_ok=True)
    if os.listdir(out_dir):
        sys.exit("refusing: output directory is not empty")
    records = [fetch(i, u, out_dir) for i, u in enumerate(URLS)]
    doc = {"authority": "AUTH-043", "script": "fetch_kev_once.py", "python": sys.version.split()[0],
           "openssl": ssl.OPENSSL_VERSION, "records": records}
    with open(os.path.join(out_dir, "fetch-record.json"), "x", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)
        fh.write("\n")
    print(json.dumps([{k: r.get(k) for k in ("requested_url", "http_status", "byte_length", "sha256", "error")}
                      for r in records], indent=2))


if __name__ == "__main__":
    main()
