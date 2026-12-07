# AI review of the AUTH-049 KEV refresh

Reviewer: Claude Opus 5.5 (claude-opus-5-5), an independent **AI** review agent working read-only (no edits, no
state-changing git, no network; Python run as `python3 -I` with evidence passed as arguments). Not a human or founder
review; it does not authenticate CISA's catalog. Completed 2026-12-07; the pin's `reviewed_at` (2026-12-07T14:02:01Z) is the time
the pin was rebuilt after the review, which changed only `reviewed_at`, `pin_sha256` and `comparison.json`'s
`new_pin_sha256`.

**Verdict: ACCEPT WITH CHANGES, 0 blocking.**

## Checks the reviewer ran (independent script)
- `previous-pin.json` is byte-identical to the previously committed pin.
- Both `raw/source-*.bytes` hash to the pin `sha256` (`ae395f25…96d7e6`) and are byte-identical to the initial
  evidence bytes; CVE sets equal (1,814; 0 added, 0 removed). A fresh `review_pin_change` equals `comparison.json`.
- `previous_pin_sha256` equals `load_kev_pin(previous-pin.json).pin_sha256` (`60ddaf6a…91bf6c`).
- For both sources `fetched_at` equals the fetch record's `finished_at`; status 200; no redirects.
- `pin_expires_at` 2026-12-14T13:56:00Z ≤ earliest retrieval 2026-12-07T13:56:38.971476Z + 7 d. `MAX_PIN_AGE_DAYS` is 7.
- Recorded header names are a subset of the allowlist; no location headers or request IDs anywhere in the record.
- Workflow diff: 4 lines, evidence path only; `on:` triggers, `--kev-pin` and thresholds unchanged.
- Derived ends: proof consumers 2026-12-11T18:49:17.5459Z; skeleton/F2 2026-12-14T13:56:00Z; release + 30 d
  2027-01-03T18:49:17.5459Z; these match README §4.
- `CommittedRealPinTests` requires an exact (URL, sha256, finished_at) match with one preserved fetch record and walks
  the chain to the initial evidence. Limit (inherent to an offline test): a committed forged fetch record would match;
  review covers that.

## Findings and handling
1. should-fix: README §6 referenced a missing `review.md`. **Fixed:** this file.
2. nit: README §4 proof rule wording said `dateReleased` + 7 d; the code uses min(`dateReleased`, `fetched_at`) + 7 d
   capped at pin expiry. **Fixed** in README §4.
3. nit: `test_refresh_comparison_is_preserved` did not recompute added/removed. **Fixed:** it now recomputes
   `review_pin_change` from the preserved pins and bytes and requires equality with `comparison.json`.
4. nit, pre-existing: `EffectiveExpiry` passes a relative pin path, so it fails when run outside the repo root. CI runs
   from the root. **Not changed** in this refresh (out of scope); recorded as a follow-up.
