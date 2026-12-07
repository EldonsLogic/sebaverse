"""AUTH-043: build infra/security/kev-pin.json from the evidence records. Usage: build_pin.py REPO REVIEWER REVIEWED_AT"""
import json, sys
repo, reviewer, reviewed_at = sys.argv[1:4]
sys.path.insert(0, repo)
from tools.proofs import kev_provenance as kp
E = f"{repo}/development/evidence/kev-pin-initial-2026-12-07"
rec = json.load(open(f"{E}/raw/fetch-record.json", encoding="utf-8"))
sources = []
for r in rec["records"]:
    raw = open(f"{E}/raw/{r['saved_as']}", "rb").read()
    p = kp.parse_kev_bytes(raw, source_url=r["final_url"], fetched_at=r["finished_at"])
    sources.append({"final_url": r["final_url"], "http_status": r["http_status"], "fetched_at": r["finished_at"],
                    "sha256": p.sha256, "catalogVersion": p.catalogVersion, "count": p.count,
                    "cve_set_sha256": kp.cve_set_sha256(p.cve_ids)})
pin = {"schema": kp.PIN_SCHEMA, "catalogVersion": p.catalogVersion, "dateReleased": p.dateReleased,
       "count": p.count, "sha256": p.sha256, "sources": sources, "reviewer": reviewer,
       "reviewed_at": reviewed_at, "pin_expires_at": "2026-12-14T11:21:00Z"}
with open(f"{repo}/infra/security/kev-pin.json", "w", encoding="utf-8") as fh:
    json.dump(pin, fh, indent=2); fh.write("\n")
loaded = kp.load_kev_pin(f"{repo}/infra/security/kev-pin.json")
from datetime import datetime, timezone
ids = kp.verify_against_pin(f"{E}/raw/source-0.bytes", loaded, now=datetime.now(timezone.utc))
kp.verify_against_pin(f"{E}/raw/source-1.bytes", loaded, now=datetime.now(timezone.utc))
print("pin_sha256", loaded.pin_sha256, "verified_ids", len(ids))
