# KEV pin refresh — evidence (AUTH-049, 2026-12-07)

Authority: founder authorization AUTH-049 (`development/APPROVALS.md`): one KEV refresh before the proof-consumer
cutoff 2026-12-11T18:49:17.5459Z, using the reviewed fetch script, one request to each of the two approved addresses,
no retries. The refresh PR targets the PR 40 branch and is **not merged**. No reserved proof run, scanner execution,
candidate experiment, real key, registry admission, approved-assets change, recurring schedule, threshold change or
qualification change was made. The proof workflows remain dormant (their triggers are consumed refs and were not touched).

## 1. Result in one line

CISA has not published a newer catalog since the initial pin. Both addresses returned catalog **2026.12.04**
(`dateReleased` 2026-12-04T18:49:17.5459Z), byte-identical to the previous pin (sha256
`ae395f250f83324e35fc64c4622d654a16646d6e0de9db652c7c74efc796d7e6`, 1,814 CVEs; 0 added, 0 removed).
The refresh therefore **cannot extend the proof-consumer deadline**; it only re-dates the pin's own expiry (§4).

## 2. Files

| File | What it is |
|---|---|
| `raw/source-0.bytes` | Exact response body from `https://raw.githubusercontent.com/cisagov/kev-data/main/known_exploited_vulnerabilities.json` |
| `raw/source-1.bytes` | Exact response body from `https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json` (the copy the consumers read) |
| `raw/fetch-record.json` | Written by `tools/proofs/kev_fetch_once.py` (schema `sebaverse.kev-fetch-record.v2`): URL, status, allowlisted response headers only, TLS version and reduced peer certificate, start/finish times, length, sha256 |
| `inspect_kev.py`, `inspection.json` | Read-only inspection of both bodies with the project parser, run with `python3 -I` |
| `previous-pin.json` | Exact copy of the previous committed pin (AUTH-043), so the chain can be verified offline |
| `build_pin.py` | Builds the new pin from `raw/`, chains it to `previous-pin.json`, validates it with `load_kev_pin` and `verify_against_pin`, and writes `comparison.json` |
| `comparison.json` | Output of `kev_provenance.review_pin_change(previous, new, old bytes, new bytes)` |
| `../../../infra/security/kev-pin.json` | The refreshed pin (`sebaverse.kev-pin.v1`) |

`raw/*` is marked `-text -diff binary` in `.gitattributes` here. The bytes are untrusted data: written by the fetch
script into a new empty directory and only read with `python3 -I`.

## 3. Retrieval (one GET per address, no retries, no redirects followed)

| | raw.githubusercontent.com (cisagov/kev-data) | www.cisa.gov |
|---|---|---|
| HTTP status | 200 | 200 |
| Started / finished (UTC) | 2026-12-07T13:56:37.954239Z / 13:56:38.971476Z | 2026-12-07T13:56:38.979152Z / 13:56:40.324215Z |
| Bytes / sha256 | 1,915,270 / `ae395f25…96d7e6` | identical |
| ETag | `"d3a40707…dd5adb9"` (same as initial) | `"1d3986-661d3554f6fd8"` (same as initial) |
| Last-Modified | (not sent) | Fri, 04 Dec 2026 18:49:17 GMT |
| TLS | TLSv1.3; leaf CN `*.github.io`, issuer Let's Encrypt YR1, not after 2026-12-29; SAN covers host | TLSv1.3; leaf CN `www.homelandsecurity.gov`, issuer DigiCert Global G3 TLS ECC SHA384 2020 CA1, not after 2027-03-03; SAN covers host |

Python 3.15.2, OpenSSL 4.1.0. Only headers on the script's allowlist were written (Content-Length, Content-Type,
Cache-Control, ETag, Expires, Date, Last-Modified, Source-Age, Strict-Transport-Security, X-Content-Type-Options).
No location headers and no request IDs were recorded. Pin `fetched_at` is each request's finish time.

Inspection (both copies): catalogVersion 2026.12.04, count 1,814, 1,814 unique CVE ids, 0 duplicates, every id matches
the CVE pattern, `dateAdded` max 2026-12-04, `cve_set_sha256` `71bca85a…c024a3`.

## 4. Comparison with the previous pin and effective deadlines

`comparison.json`: old pin `60ddaf6a…91bf6c` → new pin (sha in `comparison.json`), catalogVersion 2026.12.04 →
2026.12.04, **added [] / removed []**, `accepted: false`, `requires_human_review: true`. Nothing to explain against a CISA
change note. The new pin's `previous_pin_sha256` names the previous pin; `review_pin_change` checks that chain and
refuses version or `dateReleased` regression.

The existing seven-day limits are applied unchanged (`MAX_PIN_AGE_DAYS = 7`; proof `KEV_MAX_AGE_DAYS = 7`):

| Consumer | Rule (unchanged) | Previous end | Effective end with this pin |
|---|---|---|---|
| Proof summarize-scan (scanner A2, Option C) and parser P2.2 scan-gate | min(`dateReleased`, source `fetched_at`) + 7 d, also ≤ pin expiry (here `dateReleased` is earlier) | 2026-12-11T18:49:17.5459Z | **2026-12-11T18:49:17.5459Z (unchanged)** |
| Skeleton / F2 `check_reports` | pin `pin_expires_at`, also `dateReleased` + 30 d (2027-01-03T18:49:17.5459Z) | 2026-12-14T11:21:00Z | **2026-12-14T13:56:00Z** |

`pin_expires_at` = earliest retrieval (2026-12-07T13:56:38.971476Z) + 7 days, rounded **down** to the minute. These ends
are asserted by `tools/tests/test_kev_consumers.py::EffectiveExpiry`. Only a refresh after CISA publishes a newer
catalog can move the proof-consumer end; that needs a new founder authorization.

## 5. Consumer and test changes

The skeleton workflow's `cp` and the three dormant proof workflows' `--kev-json` now read `raw/source-1.bytes` from this
directory (same bytes as before). Workflow triggers are unchanged. `tools/tests/test_kev_pin.py::CommittedRealPinTests`
now locates the evidence for the committed pin by matching every source's URL, sha256 and `fetched_at` to a preserved
fetch record (`fetched_at` must equal the record's `finished_at`), follows `previous_pin_sha256` back to the initial
pin, and checks `comparison.json` names both pins.

## 6. Review

AI review only: Claude Opus 5.5 (independent read-only agent) reviewed the comparison and the new pin; the reviewer field
in the pin says so. This is not a human or founder review and does not authenticate CISA's catalog. Verdict ACCEPT
WITH CHANGES, 0 blocking; findings and how each was handled are in `review.md`.
