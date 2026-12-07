# S1 result-key custody implementation (AUTH-048, 7 December 2026)

Software only:
- keys exist only in tests, created inside them;
- no real key, crypto dependency, scanner run, registry admission, real upload, KEV refresh or qualification;
- PR 40 is unmerged.

The design is `../scan-result-key-custody-proposal-2026-12-07.md`.

## Units and ownership
| Unit | Owner | Files | Status |
|---|---|---|---|
| Contract | root | `backend/modules/ingestion/keyring.py` (top section) | committed `d200fda` |
| A loader | worker A | `keyring.py` loader section, `backend/tests/ingestion/test_keyring.py` | implemented; review pending |
| B envelope v3 and controller | worker B | `scan_result_envelope.py`, `scanner_controller.py`, `service.verified_scan_result`, `scan_result_fixture.py`, related tests | in progress |
| R replay design | reviewer R (read-only) | `replay-design.md` (this folder) | done |
| C durable spend | worker C, after B | model, migration `0010`, `authority_bridge.py`, startup wiring, probe cases | pending |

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
