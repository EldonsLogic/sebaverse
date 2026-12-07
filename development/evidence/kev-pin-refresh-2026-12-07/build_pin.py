"""AUTH-049: build the refreshed infra/security/kev-pin.json from this directory's fetch record.

Usage: python3 -I build_pin.py REPO REVIEWER REVIEWED_AT. Chains to previous-pin.json (previous_pin_sha256) and sets
pin_expires_at to the earliest source retrieval time + 7 days, rounded down to the minute (never later).
"""
import json, sys
from datetime import datetime, timedelta, timezone
repo, reviewer, reviewed_at = sys.argv[1:4]
sys.path.insert(0, repo)
from tools.proofs import kev_provenance as kp
E = f"{repo}/development/evidence/kev-pin-refresh-2026-12-07"
previous = kp.load_kev_pin(f"{E}/previous-pin.json")
rec = json.load(open(f"{E}/raw/fetch-record.json", encoding="utf-8"))
sources, parsed = [], []
for r in sorted(rec["records"], key=lambda r: r["final_url"] != "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"):
    raw = open(f"{E}/raw/{r['saved_as']}", "rb").read()
    p = kp.parse_kev_bytes(raw, source_url=r["final_url"], fetched_at=r["finished_at"])
    parsed.append(p)
    sources.append({"final_url": r["final_url"], "http_status": r["http_status"], "fetched_at": r["finished_at"],
                    "sha256": p.sha256, "catalogVersion": p.catalogVersion, "count": p.count,
                    "cve_set_sha256": kp.cve_set_sha256(p.cve_ids)})
assert len({(p.sha256, p.catalogVersion, p.dateReleased, p.count) for p in parsed}) == 1, "sources disagree"
p = parsed[0]
earliest = min(datetime.fromisoformat(s["fetched_at"].replace("Z", "+00:00")) for s in sources)
expires = (earliest + timedelta(days=kp.MAX_PIN_AGE_DAYS)).replace(second=0, microsecond=0)
pin = {"schema": kp.PIN_SCHEMA, "catalogVersion": p.catalogVersion, "dateReleased": p.dateReleased,
       "count": p.count, "sha256": p.sha256, "sources": sources, "reviewer": reviewer,
       "reviewed_at": reviewed_at, "pin_expires_at": expires.strftime("%Y-%m-%dT%H:%M:%SZ"),
       "previous_pin_sha256": previous.pin_sha256}
with open(f"{repo}/infra/security/kev-pin.json", "w", encoding="utf-8") as fh:
    json.dump(pin, fh, indent=2); fh.write("\n")
loaded = kp.load_kev_pin(f"{repo}/infra/security/kev-pin.json")
now = datetime.now(timezone.utc)
for name in ("source-0.bytes", "source-1.bytes"):
    kp.verify_against_pin(f"{E}/raw/{name}", loaded, now=now)
comparison = kp.review_pin_change(f"{E}/previous-pin.json", f"{repo}/infra/security/kev-pin.json",
                                  f"{repo}/development/evidence/kev-pin-initial-2026-12-07/raw/source-1.bytes",
                                  f"{E}/raw/source-0.bytes")
with open(f"{E}/comparison.json", "w", encoding="utf-8") as fh:
    json.dump(comparison, fh, indent=2); fh.write("\n")
print("pin_sha256", loaded.pin_sha256, "previous", previous.pin_sha256, "expires", pin["pin_expires_at"],
      "added", len(comparison["added"]), "removed", len(comparison["removed"]))
