"""SYNTHETIC KEV pin builder for tests only. Not a real pin, not a reviewed catalog, no network.

The expiry used here is a test-fixture value, not a validity policy; real pins carry their own
`pin_expires_at` chosen by whoever authorizes them.
"""
import hashlib
import json
from datetime import datetime, timedelta, timezone

URLS = (
    "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json",
    "https://raw.githubusercontent.com/cisagov/kev-data/main/known_exploited_vulnerabilities.json",
)


def stamp(dt):
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def cve_set_digest(ids):
    return hashlib.sha256("\n".join(sorted(set(ids))).encode("utf-8")).hexdigest()


def synthetic_pin(raw, *, now=None, expires_after=timedelta(days=1), with_cve_set=False, **over):
    """A pin dict whose two sources both served exactly `raw`. `over` replaces top-level fields."""
    now = now or datetime.now(timezone.utc)
    doc = json.loads(raw)
    sha = hashlib.sha256(raw).hexdigest()
    reviewed = now - timedelta(minutes=30)
    sources = []
    for url in URLS:
        src = {"final_url": url, "http_status": 200, "fetched_at": stamp(reviewed - timedelta(minutes=5)),
               "sha256": sha, "catalogVersion": doc["catalogVersion"], "count": doc["count"]}
        if with_cve_set:
            src["cve_set_sha256"] = cve_set_digest(v["cveID"] for v in doc["vulnerabilities"])
        sources.append(src)
    pin = {"schema": "sebaverse.kev-pin.v1", "catalogVersion": doc["catalogVersion"],
           "dateReleased": doc["dateReleased"], "count": doc["count"], "sha256": sha, "sources": sources,
           "reviewer": "SYNTHETIC reviewer (test fixture)", "reviewed_at": stamp(reviewed),
           "pin_expires_at": stamp(now + expires_after)}
    pin.update(over)
    return pin


def write_pin(path, pin):
    path.write_text(json.dumps(pin, indent=2) + "\n")
    return path
