# Initial KEV pin — evidence (AUTH-043, 2026-12-07)

Authority: founder authorization AUTH-043 (`development/APPROVALS.md`). Scope is one data-only fetch from each of the
two documented allowlisted KEV addresses, one pin, and a reviewed PR. The PR is **not merged**, the pin is **not
activated** in any proof workflow (no workflow file references it), and no workflow was run under this authorization.
GitHub's ordinary push CI runs automatically on push; it does not consume this pin. No scanner, candidate, image build
or upload was executed. Scanner pins, registry admission, key provisioning, approved-assets, E1b and every qualification
hold are unchanged.

## 1. Files

| File | What it is |
|---|---|
| `raw/source-0.bytes` | Exact response body from `https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json` |
| `raw/source-1.bytes` | Exact response body from `https://raw.githubusercontent.com/cisagov/kev-data/main/known_exploited_vulnerabilities.json` |
| `raw/fetch-record.json` | Per-request record written by the fetch script: URL, status, response headers (four CDN values redacted, section 8), TLS version/cipher, peer certificate subject/issuer/validity, start/finish timestamps, length, sha256 |
| `fetch_kev_once.py` | The script that made the two requests (stdlib only; one GET per URL; no retry; no redirect following; 16 MiB cap; User-Agent `sebaverse-kev-pin-fetch/1 (data-only, one request per URL)`, which names the project and carries no personal data) |
| `inspect_kev.py`, `inspection.json` | Read-only inspection of both bodies with the project parser (`tools/proofs/kev_provenance.parse_kev_bytes`); re-run offline after review to record the cveID pattern check |
| `build_pin.py` | Builds the pin from `raw/` and validates it with `load_kev_pin` and `verify_against_pin` |
| `../../../infra/security/kev-pin.json` | The pin (`sebaverse.kev-pin.v1`) |

`raw/*` is marked `-text -diff binary` in `.gitattributes` here so Git never rewrites the bytes. Both files remain
untrusted data; they were saved by the fetch script into a new empty directory and only read with `python3 -I`.

## 2. Retrieval

| | cisa.gov | raw.githubusercontent.com (cisagov/kev-data) |
|---|---|---|
| HTTP status | 200 (no redirect) | 200 (no redirect) |
| Started / finished (UTC) | 2026-12-07T11:21:43.451755Z / 11:21:45.675942Z | 2026-12-07T11:21:45.713301Z / 11:21:46.964378Z |
| Bytes | 1,915,270 | 1,915,270 |
| sha256 | `ae395f250f83324e35fc64c4622d654a16646d6e0de9db652c7c74efc796d7e6` | identical |
| ETag | `"1d3986-661d3554f6fd8"` | `"d3a407077237374571b76156382ed43c887deb57f9751a2570b9f07f8dd5adb9"` |
| Last-Modified | Fri, 04 Dec 2026 18:49:17 GMT | (not sent) |
| Cache | — | `X-Cache: HIT` (Fastly) |
| TLS | TLSv1.3; leaf CN `www.homelandsecurity.gov`, issuer DigiCert Global G3 TLS ECC SHA384 2020 CA1, not after 2027-03-03 | TLSv1.3; leaf CN `*.github.io`, SAN includes `*.githubusercontent.com`, issuer Let's Encrypt YR1, not after 2026-12-29 |

Pin `fetched_at` is each request's finish time. TLS used `ssl.create_default_context()` (system trust store, hostname
checking on); the handshake would have failed had the certificate not covered `www.cisa.gov`. The script saved only the
first 20 SAN entries of the cisa.gov certificate and that list does not show `www.cisa.gov`; this is a recording
limitation, not a verification result, and no second fetch was made to fill it in.

## 3. Catalog metadata (both copies identical)

- `title` "CISA Catalog of Known Exploited Vulnerabilities"; `catalogVersion` **2026.12.04**; `dateReleased`
  **2026-12-04T18:49:17.5459Z** (matches cisa.gov Last-Modified to the second).
- `count` **1814** = `len(vulnerabilities)`; 1814 unique `cveID`s, 0 duplicates; every id matches `CVE-YYYY-NNNN+`.
- cveID-set digest (`cve_set_sha256`, sorted unique ids joined by `\n`): `71bca85a1fc03bdcedf039c81d6d7a17aec9ad48eecd4f2255ad2ade43c024a3`.
- Every entry has the same 12 keys; `dateAdded` spans 2021-11-03 … 2026-12-04; no entry has `dueDate` before
  `dateAdded`; `knownRansomwareCampaignUse` Known 362 / Unknown 1452; body is pure ASCII.

## 4. Independence of the two sources

**They are not independently maintained.** Our understanding (attributed, not verified by this fetch) is that both
are published by CISA and that `cisagov/kev-data` is the CISA-operated GitHub organization's mirror of the same feed.
The GitHub copy is read from the mutable `main` branch and was served from Fastly cache (`X-Cache: HIT`,
`Source-Age: 128`). Different ETags and caching show two delivery paths (CISA's web host and
GitHub/Fastly), not two maintainers. Byte-identical agreement therefore shows the two delivery paths served the same
content at retrieval time. It is **corroboration, not authentication**: it would not detect a bad catalog published at
the origin, or a compromise of CISA's publishing process that feeds both.

Actual trust anchors: WebPKI/TLS to `www.cisa.gov` (DigiCert) and to `raw.githubusercontent.com` (Let's Encrypt);
GitHub's hosting and the `cisagov` organization's control of `kev-data`. The named reviewer (section 7) and Git review of
this PR are integrity checks on the recorded evidence, not trust anchors for the catalog's authenticity. CISA publishes no detached signature for the feed that this pin could verify.

## 5. Validity

`pin_expires_at` 2026-12-14T11:21:00Z: earliest retrieval (11:21:45.675942Z) + 7 days, rounded down to the minute,
inside the AUTH-043 maximum (`MAX_PIN_AGE_DAYS = 7`, enforced by `load_kev_pin`). After expiry,
`verify_against_pin`, the KEV gates and the F2 checker refuse with `kev_pin_expired`. The proof gates refuse earlier,
just after 2026-12-11T18:49:17.5459Z, because they also require `dateReleased` to be at most 7 days old
(`KEV_MAX_AGE_DAYS`). `load_kev_pin` and
`review_pin_change` keep working so a separately authorized refresh can still compare against this pin.

## 6. Historical comparison

**Unavailable.** This is the first pin: there is no previous pin, so `previous_pin_sha256` is absent and
`review_pin_change` cannot be run. No added/removed-CVE review or version-regression check against an earlier catalog
was possible. The first refresh will be the first comparison.

## 7. Review

- **Reviewer (recorded in the pin):** Claude Opus 5.5 (`claude-opus-5-5`), independent security reviewer — an AI
  review agent, not a human. It worked read-only from the files, with no network access. **No human or founder review
  of the catalog is recorded.** The founder later accepted this AI review as sufficient for this
  checkpoint (see below).
- **`reviewed_at`:** 2026-12-07T11:25:53Z, the time the review finished. The draft pin had a placeholder reviewer
  (`PENDING`) and a placeholder time; both were replaced, and the pin was rebuilt and re-validated with `build_pin.py`.
- **Verdict:** ACCEPT WITH CORRECTIONS. The single blocking finding was the reviewer placeholder (fixed). It verified:
  - both files hash to the pin and are identical;
  - the version, date and count match;
  - there are no duplicate keys or IDs, and every ID matches the CVE pattern;
  - every entry has the same keys, the dates are plausible and no dueDate is before its dateAdded;
  - there are no control characters, HTML or scripts;
  - the referenced hosts are vendor, CISA or NVD domains;
  - per-year additions are plausible and well-known entries are present;
  - the 7-day rule is correct, with no bypass: valid at 2026-12-14T11:20:59Z, `kev_pin_expired` at 11:21:00Z;
  - no workflow or threshold changed.

  Noted, not suspicious: 55 six-digit CVE-2026 IDs, and some 3-day due windows.
- **Non-blocking corrections applied:**
  - The independence statement is now attributed, and the mutable branch and cache are noted.
  - The User-Agent wording was corrected.
  - The `.gitattributes` wording was corrected.
  - The cveID pattern check is now recorded in `inspection.json`.
  - `PIN_MAX_AGE` was restored to the forbidden-name test.
- **Noted for the founder (not changed):**
  - The CDN request IDs and edge-location headers in `raw/fetch-record.json` were redacted afterwards on founder
    instruction (section 8).
  - Existing design, not changed here:
    - a pin's `fetched_at` is self-declared and is tied to the evidence only through review;
    - F2 `check_kev_pin` checks the pin's expiry but not how old `dateReleased` is, whereas the proof gates do.
  - `InitialRealPinTests` hard-codes this evidence directory, so the first refresh PR must update it deliberately.

- **Founder acceptance (7 Dec):** the founder accepted this recorded **AI review** as sufficient for the initial KEV
  evidence checkpoint. It remains an AI review only:
  - no human review of the catalog took place;
  - neither the review nor the founder's acceptance authenticates CISA's catalog;
  - authenticity rests only on the trust anchors in section 4.

## 8. Redaction of location-revealing headers (7 Dec, founder instruction)

- **Redacted:** in `raw/fetch-record.json`, the values (not the names) of four response headers from the
  raw.githubusercontent.com request were replaced with `[REDACTED 2026-12-07: <reason>]`:
  - `x-github-edge-region` (CDN edge region);
  - `X-Served-By` (CDN cache node; both of these reveal the approximate fetch location);
  - `X-GitHub-Request-Id` and `X-Fastly-Request-ID` (request lookup keys the CDN can correlate with its logs; no
    provenance value).

  A top-level `redaction_note` field was added. No other field changed; a structural comparison found exactly
  these four values different. The cisa.gov headers carry no location data and are unchanged.
- **Unchanged:** `raw/source-0.bytes`, `raw/source-1.bytes`, their sha256 `ae395f25…d7e6`, the catalog metadata,
  all timestamps, and `infra/security/kev-pin.json`. The pin does not reference the fetch record. `build_pin.py`
  reads only `saved_as`, `finished_at`, `final_url` and `http_status` from it (none redacted), so the pin is unaffected.
- **Record hash:** sha256 of the record before redaction was `a8b8eefe6403b532ee0c85595eab023a40ecea0f7652cd475d786b0518f5e178`; after
  redaction it is `540177ba78f7166a4b790ca223ffb3c349f20b5c76bd0020231ccb221dbb5882`.
- **Limitation:** the unredacted record remains in this public branch's Git history, in commits `738c401a` and
  `6ca49127`. Removing it would need a history rewrite and force-push, which project rules forbid. No unredacted
  copy was committed anywhere else, and the local scratch copy was deleted. A squash merge would not remove it,
  because GitHub keeps PR commits reachable. Whether to accept this or ask GitHub support is a founder decision.
