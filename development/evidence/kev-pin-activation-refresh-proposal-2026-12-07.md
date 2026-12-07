# Proposal: KEV pin activation and refresh (for founder decision, 7 December 2026)

Status: **proposal only. Nothing here is authorized or implemented.**
- No schedule was created.
- No fetch was made for this proposal.
- No workflow was changed or run.

Inputs:
- the first pin, `infra/security/kev-pin.json` (PR 41);
- its evidence, `development/evidence/kev-pin-initial-2026-12-07/README.md`;
- the code as of PR 41.

Thresholds (critical/high/unknown/kev/ignored = 0) and all holds stay unchanged under every option below.

## 1. Facts that shape the proposal (observed in code)

| # | Fact | Locator |
|---|---|---|
| F1 | The proof tools' `summarize-scan` CLI takes only `--kev-pin`. With no KEV bytes supplied, it **downloads the catalog at run time** from the GitHub URL, then checks the download against the pin. | `tools/proofs/postgres_option_c.py:886-904` (`resolve_kev`); `scanner_alpine.py:926`; `parser_debian.py:1789,1797` |
| F2 | Consequence of F1: adding `--kev-pin` to a workflow unchanged would (a) add one CI download per run, which is a download this pin authorization does not cover, and (b) fail with `kev_digest_mismatch` as soon as CISA publishes a catalog newer than the pinned one. CISA often publishes more than once a week. | as above |
| F3 | The gates apply three limits. Effective acceptance ends at the earliest of: `pin_expires_at`; `dateReleased` + 7 days (`KEV_MAX_AGE_DAYS = 7`); and record `fetched_at` + 7 days. **For this pin the gates refuse from 2026-12-11T18:49:17Z** (dateReleased + 7 days), although the pin itself expires 2026-12-14T11:21:00Z. | `kev_provenance.py:318-322`; `postgres_option_c.py:878` |
| F4 | F2's `check_reports.py` checks a supplied pin with `verify_against_pin`, so expiry applies. It has no 7-day `dateReleased` check; a separate 30-day KEV release freshness check applies (`check_reports.py:507`). A supplied pin that is expired or fails verification is **rejected**; it never falls back to "unpinned". The only unpinned path is the existing synthetic-ci exception on GitHub Actions. | `tools/security/check_reports.py:405-427` |
| F5 | Proof workflows that use KEV (`scanner-a2-scan`, `postgres-option-c-scan`, `parser-p2-2-run`) run only on pushes to reserved refs. Those refs are consumed and never reused, so editing one of them runs nothing until a new reserved ref is separately authorized. `scanner-a3-run` has no KEV step. | `.github/workflows/*.yml` lines 3-5 |
| F6 | **Existing per-push KEV download.** `skeleton.yml` runs on every push and pull request. It downloads the KEV catalog live from the GitHub URL (no pin) and then runs `check_reports.py --scope synthetic-ci` on the unpinned path. This predates AUTH-043 and is not a new permission, but it is an existing CI fetch, and it ran for the pushes of PR 41. If `SEBAVERSE_KEV_PIN` were set there, every push would fail `kev_digest_mismatch` once CISA publishes a newer catalog. | `.github/workflows/skeleton.yml:2-4,83-91` |

## 2. Activation proposal (A)

**A1 — software change. Recommended first; no fetch, no workflow run.**
- Add `--kev-json PATH` and `--kev-fetched-at TS` to each `summarize-scan` (and to the gate that re-reads the saved bytes), so a workflow passes the committed, pinned bytes instead of fetching.
- Make a supplied pin imply **no-fetch**: if `--kev-pin` is given without `--kev-json`, refuse (`kev_bytes_required`) rather than download.
- After this change, activation adds no network access. KEV data comes only from bytes already reviewed in Git.
- Tests: no fetcher is called when a pin is given; committed bytes verify; one altered byte fails; an expired pin fails; a stale dateReleased fails.

**A2 — workflow edit (separate approval, edit only):**
- Pass `--kev-pin infra/security/kev-pin.json --kev-json development/evidence/<pin evidence>/raw/source-1.bytes --kev-fetched-at <that source's fetched_at>`.
- Do **not** set `SEBAVERSE_KEV_PIN` in `skeleton.yml` while it fetches live (F6). No workflow runs `check_reports.py` in standard scope today.
- Optional A2b, recommended with A2: change `skeleton.yml` to copy the committed pinned bytes into `work/f2-security/kev.json` instead of downloading, and set `SEBAVERSE_KEV_PIN`. This removes the existing per-push download.
  - Trade-off: skeleton CI fails closed whenever the pin expires (every 7 days at most) or its `dateReleased` passes 30 days. This ties ordinary CI to the refresh cadence. Founder choice.
- No run follows from edits to reserved-ref workflows (F5). Edits to `skeleton.yml` run on the next push.

**A3 — age limits:** keep both limits, and record the effective window (F3) on each pin's evidence page.
- Recommended: keep `KEV_MAX_AGE_DAYS = 7` on `dateReleased` as an extra guard.
- The alternative, measuring only from retrieval time, would allow a catalog up to 14 days old. It is not recommended.

## 3. Refresh proposal (R)

**How refresh stays bounded (no silent widening of download permission):**
- **Per-refresh authorization (recommended):**
  - Each refresh is one founder-approved unit recorded in `APPROVALS.md`.
  - It allows exactly one GET per URL in `DEFAULT_ALLOWED_URLS`. Those URLs are a code constant, and changing them is a reviewed code change.
- **No cron or scheduled job, and no new CI fetch.** The existing skeleton per-push download (F6) stays as it is unless A2b replaces it. The fetch script has no retry and follows no redirects. The pin loader never fetches. After A1, the proof tools never fetch when a pin is in use.
- **Alternative (not recommended yet):** a standing authorization naming a maximum number of refreshes and an end date, with each use still recorded. Revisit after two or three clean manual refreshes.

**Procedure for one authorized refresh:**
1. Fetch into a new empty directory with the reviewed fetch script. Amend the script, in a reviewed change before the refresh, so it **never writes** `x-github-edge-region`, `X-Served-By`, `X-GitHub-Request-Id` or `X-Fastly-Request-ID`. Then no location data reaches Git, and no post-hoc redaction is needed.
2. Inspect with `python3 -I`, then build the new pin with `previous_pin_sha256` = the current pin's `pin_sha256` (proposed: a test that requires it on every pin after the first, so the chain is enforced, not only procedural), and `pin_expires_at` ≤ earliest retrieval + 7 days.
3. Run `review_pin_change(old_pin, new_pin, old_bytes, new_bytes)`. It works even when the old pin has expired, and:
   - refuses version or `dateReleased` regressions and a chain mismatch;
   - lists added and removed CVEs.

   Every removed CVE must be explained against a CISA change note; none is accepted automatically.
4. Get a named reviewer: human, or AI recorded as AI. Open a new evidence directory, open a PR, and leave merge to the founder.
5. Generalize `InitialRealPinTests` so it finds the evidence for the current pin (by matching `sha256`) instead of hard-coding the 2026-12-07 directory. Add the check that each pin source `fetched_at` equals the evidence record's `finished_at`. That narrows the self-declared-timestamp gap the AI review noted.

**How expiry keeps blocking acceptance:**
- At or after `pin_expires_at`:
  - `verify_against_pin` raises `kev_pin_expired`;
  - the proof gates refuse;
  - F2 rejects in standard scope.
- There is no grace period, and an expired supplied pin is never downgraded to "unpinned" (F4).
- The gates' `dateReleased` and `fetched_at` 7-day limits can end acceptance earlier (F3).
- An expired pin cannot be extended by editing `pin_expires_at`:
  - the loader refuses more than 7 days after the earliest `fetched_at`;
  - any edit changes the pin's sha and needs review in a PR.
- Refresh review (`load_kev_pin`, `review_pin_change`) ignores expiry, so a lapsed pin never blocks its own replacement.
- If no refresh is authorized in time, KEV-dependent acceptance simply fails closed. This is the intended state, not an error to work around.

## 4. Decisions requested

1. Approve **A1** (software only, reviewed, no fetch or run)?
2. After A1, approve the **A2** workflow edits (edit only, no run)? Also decide **A2b**: replace skeleton's per-push live KEV download with the pinned bytes (F6), which ties CI to the refresh cadence.
3. Refresh authorization model: **per-refresh** (recommended) or a bounded standing authorization?
4. Approve the fetch-script change that drops the location headers at source, before any refresh?
5. Should the first refresh happen before 2026-12-11T18:49Z (the gate staleness date for this pin)? It is only needed if a KEV-dependent proof run is planned.
6. Unredacted history: the unredacted fetch record remains in PR 41's commits `738c401a` and `6ca49127` on this
   public repository. A squash merge would not remove it, because GitHub keeps PR commits reachable. Removal would
   need a force-push, which is forbidden, plus a GitHub support purge. Accept it as it stands, or ask GitHub
   support?

## Correction note (7 December 2026, later)

The phrase "edit only, no run" in A2 and in decision 2 is **not valid for A2b**. `skeleton.yml` runs on every push
and pull_request using the pushed workflow file, so the commit that adds A2b runs it immediately. For A2, the edited
proof workflows do not run (reserved-ref triggers only), but the push still runs the standard CI, including the
existing live KEV download. See `kev-pin-a2-workflow-proposal-2026-12-07/README.md` for the exact patches and the
trigger analysis. A1 is implemented on branch `codex/kev-pin-a1-no-fetch-2026-12-07`. The text above is kept as
written.
