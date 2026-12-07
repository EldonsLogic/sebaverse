# S1 result-key custody implementation (AUTH-048, 7 December 2026)

Software only:
- keys exist only in tests, created inside them;
- no real key, crypto dependency, scanner run, registry admission, real upload, KEV refresh or qualification;
- PR 40 is unmerged.

The design is `../scan-result-key-custody-proposal-2026-12-07.md`.

## Units, ownership and reviews (all reviews are AI reviews, Claude Opus 5.5, read-only; no human review)
| Unit | Owner | Files | Commit | Review |
|---|---|---|---|---|
| Contract | root | `backend/modules/ingestion/keyring.py` (top: `KeyEntry`, `key_fingerprint`) | `d200fda` | Covered by the unit A review |
| A loader | worker A | `keyring.py` loader, `backend/tests/ingestion/test_keyring.py` | `bf6af416` | ACCEPT WITH CORRECTIONS (1 blocking: `forbidden_roots` optional at the startup entry point). Corrections VERIFIED WITH NOTES |
| B envelope v3, controller, broker keyring | worker B | `workers/parser/scan_result_envelope.py`, `scanner_controller.py`, `service.verified_scan_result`, `scan_result_fixture.py` and related tests | `f64ca81` | ACCEPT WITH CORRECTIONS (0 blocking; fixture strictness, MAC-mismatch case on a known key, docstring). Corrections applied |
| R replay design | reviewer R | `replay-design.md` | `25ae357` | Done before persistence (founder condition) |
| C durable spend | worker C | `models.py`, migration `0010`, `authority_bridge.py`, `service.py` wiring, `test_authority_bridge.py`, `test_scan_invocation_spend.py`, `postgres_probe.py`, `test_postgres_integration.py` | `abe96870` | ACCEPT WITH CORRECTIONS (0 blocking; two probe checks could pass trivially). Corrections VERIFIED WITH NOTES |
| CI fixes | root | `test_scan_invocation_spend.py`, `postgres_probe.py`, `test_postgres_integration.py` | `fcb05d18`, `28f36650`, `f4115e0`, `8957d4a2` | Same unit C reviewer, read-only re-check of `abe96870..8957d4a2`: VERIFIED WITH NOTES. Only test files changed and nothing was weakened. The class-level patch is scoped to the last probe section. Two harmless notes: `stop()` is not in a `finally`; a theoretical reuse of an id-keyed list is reset by `counting()` |

## What S1 does
- **Keyring:** `(scanner_id, key_id) → KeyEntry`. The algorithm comes from the entry, never the envelope; `ed25519` is refused until R1.
- **Loader:** strict and default-disabled. With `SEBAVERSE_SCAN_RESULT_KEYRING` unset, nothing is read. It refuses:
  - symlinks, FIFOs, hard links, wrong owner, any group/other permission bits;
  - unsafe parent directories, and the repository or backend roots (checked by inode as well as path);
  - oversize files, non-strict JSON, bad base64, wrong fingerprints, duplicates;
  - environment mismatch, and production entries outside `SEBAVERSE_ENV=production`.

  Only a fixed reason code is logged.
- **Envelope v3:** `key_id` and `environment` are signed. The verifier looks keys up by the broker's scanner ID and refuses `unknown_key`, `key_revoked`, `key_expired` (at `not_after`) and `environment_mismatch`. The broker and bridge collapse every refusal to one code.
- **Controller:** signs only with an `active` entry for the registry scanner. Its material must differ from `scan_key`, and expiry is capped at `not_after`.
- **Replay protection:** `ScanResultInvocation` holds a unique `invocation_id` and a unique `dispatch_id`. It is spent in its own durable transaction, confirmed by `on_commit`, before the gate is called.
  - A duplicate is refused with `invalid_argument`. An ambiguous or unconfirmed commit is refused with `authority_denied`. In both cases the gate is never called.
  - Gate refusals after a spend propagate unchanged, and the row stays.
  - The in-memory memo is only a fast pre-check.

## Migration 0010 rollback limits (honest)
- **Reversible schema; history is lost.** Reverse drops the table, and with it all consumption history.
- **Guard:** reverse refuses while any row has `expires_at` later than now minus 60 s skew. The guard was proved on PostgreSQL (probe case `scan-invocation-spend-migration-reverse-guard`).
- **When rollback is safe:** only once 120 s (`MAX_TTL_SECONDS`) plus 60 s skew have passed since the last spend, with code and schema rolled back together. A supervisor epoch change alone is not enough: the envelope does not carry the epoch, and a new bridge can re-register the same dispatch.
- **After a rollback:** the previous code's replay control is the in-memory set only.

## After a spend, when acceptance fails (founder condition)
- The envelope can never be used again, and that dispatch can never record a clean scan.
- The upload stays `processing`. This is the existing abort semantics of `ReleaseGateError` and is unchanged.
- The documented recovery is `withdraw_upload` followed by a re-upload. It is proved on PostgreSQL (`scan-invocation-spend-then-gate-refusal-row-persists-withdraw-recovers`).
- A non-gate scanner failure re-dispatches automatically, and only the new dispatch spends.
- An ambiguous commit leaves the row present or absent. Either way the gate was never called, and at most one later presentation can succeed. This is proved for both outcomes.
- **Concurrency:** under a race exactly one submission reaches the gate. While a transaction holds the unique entry, the spend waits, then is refused if that transaction commits and admitted if it rolls back. This is proved on PostgreSQL.
- **Founder decision (follow-up):** `epoch_mismatch` and `reconciliation_required` are supervisor conditions that look transient, yet they also burn the dispatch's only spend. Whether a refusal after a spend should become a scan failure that re-dispatches automatically is the founder's call.

## Test evidence (actual)
**Local, final tree:**
- `make test-ingestion`: 1549 passed, 56 skipped (Linux-only), 68 subtests.
- DB-free backend: 2016 passed, 56 skipped, 1 deselected.
- tools: 675 OK. `makemigrations --check`: no changes. `validate_project`, `check_foundation`, `model_economics` and `foundation-check`: exit 0.

**Mutation checks** (each caught):
- *Loader:* permission bits; duplicate JSON keys; parent writability; duplicate `key_id`; empty `forbidden_roots`; `nlink`; ancestor inode check.
- *Envelope:* revoked; `not_after`; entry and payload environment; exact keyring type; signer `key_id` and `not_after`; lookup by the envelope's scanner ID; controller signing check before the dispatch burn.
- *Replay:* spend-before-gate order; `IntegrityError` refusal; commit confirmation; unique `dispatch_id`; reverse guard and its skew; memo pruning.

**CI:**
- `abe96870`: skeleton failed in its DB-free step. A wiring test depended on the host (the runner's world-writable `/tmp` ancestor gives `keyring_parent`). Reproduced locally both ways and fixed in `fcb05d18`.
- `fcb05d18`: skeleton failed in the new PostgreSQL stage. Located with per-subcase and then per-step markers (`28f36650`, `f4115e0`). The cause was a test-harness defect: `ReleaseGate` uses `__slots__`, so the probe could not replace `record_clean_scan` on an instance. Fixed with a scoped class-level wrapper in `8957d4a2`. No product code changed.
- **`8957d4a2`: 6/6 success.**
  - push: foundation 47833686141, dependencies 47833686241, skeleton 47833686331;
  - pull_request (PR 40): foundation 47833694679, dependencies 47833694624, skeleton 47833694494.
  - Skeleton: DB-free tests 2071 passed; KEV `kev_pin_status: "verified"`; the real PostgreSQL wrapper passed with **98** required probe cases, including all 8 `scan-invocation-spend-*` cases.

**Not claimed:**
- the probe's own per-case timings;
- runtime qualification, real keys, production custody, or any F3 gate pass.

The loader's FIFO and root-owned-parent cases ran only on macOS locally; on Linux they ran only as part of the CI DB-free suite.

## Root decisions on the replay design (founder condition: review before persistence)
1. **`dispatch_id` unique:** adopted. It makes ADR-014's "one clean scan per dispatch" durable. That closes the restart re-open path for a fresh invocation on the same dispatch, which the design review found is otherwise enforced only in memory. A legitimate retry is a new dispatch, so this matches the existing in-memory gate rule (`clean_scan` set once).
2. **No `outcome` column:** a row is the spend. A refusal after the spend never re-enables use.
3. **Skew:** `RESULT_CLOCK_SKEW_SECONDS = 60`. It is used only for the migration-reverse guard and any future pruning. A larger value only delays rollback. It is not a security threshold under the existing gates.
4. **Spend after acceptance fails** (gate refusal after the spend):
   - the envelope is permanently dead;
   - the dispatch's clean scan is never recorded;
   - the upload stays `processing`, by the existing `ReleaseGateError` abort semantics (`service.py:337`, asserted by `postgres_probe.py:1136-1145`).
   
   Documented recovery is the uploader's `withdraw_upload` and a re-upload. S1 leaves this pre-existing broker behaviour unchanged. Whether a refusal after the spend should become a scan failure that re-dispatches automatically is a **separate founder decision** (follow-up).
5. **Broker `_process` does not spend:** the bridge flow returns the already-spent envelope to it. It stays bound to its dispatch and to the unique durable stage claims.
