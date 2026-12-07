"""AUTH-049 (copied from AUTH-043 unchanged otherwise): read-only inspection of the fetched KEV bytes with the project's own parser."""
import collections, json, sys
sys.path.insert(0, sys.argv[1])  # repo root (explicit; run with -I)
from tools.proofs import kev_provenance as kp

data_dir, = sys.argv[2:3]
rec = json.load(open(f"{data_dir}/fetch-record.json", encoding="utf-8"))
out = []
for r in rec["records"]:
    raw = open(f"{data_dir}/{r['saved_as']}", "rb").read()
    p = kp.parse_kev_bytes(raw, source_url=r["final_url"], fetched_at=r["finished_at"])
    doc = json.loads(raw)
    v = doc["vulnerabilities"]
    added = sorted(x.get("dateAdded", "") for x in v)
    keys = collections.Counter(frozenset(x) for x in v)
    rw = collections.Counter(x.get("knownRansomwareCampaignUse") for x in v)
    bad_due = [x["cveID"] for x in v if x.get("dueDate", "") < x.get("dateAdded", "")]
    newest = sorted(v, key=lambda x: (x.get("dateAdded", ""), x["cveID"]))[-8:]
    out.append({
        "source": r["final_url"], "sha256": p.sha256, "bytes": len(raw),
        "top_level_keys": sorted(doc), "title": doc.get("title"),
        "catalogVersion": p.catalogVersion, "dateReleased": p.dateReleased, "count": p.count,
        "all_ids_match_cve_re": all(kp.CVE_RE.fullmatch(x["cveID"]) for x in v),
        "unique_cves": len(p.cve_ids), "duplicate_cve_count": p.duplicate_cve_count,
        "cve_set_sha256": kp.cve_set_sha256(p.cve_ids),
        "dateAdded_min": added[0], "dateAdded_max": added[-1],
        "entry_key_shapes": [[sorted(k), n] for k, n in keys.items()],
        "ransomware_use": dict(rw), "due_before_added": bad_due[:10], "due_before_added_count": len(bad_due),
        "non_ascii_bytes": sum(b > 127 for b in raw),
        "newest_entries": [[x["cveID"], x.get("dateAdded"), x.get("vendorProject"), x.get("product")] for x in newest],
    })
print(json.dumps(out, indent=1))
