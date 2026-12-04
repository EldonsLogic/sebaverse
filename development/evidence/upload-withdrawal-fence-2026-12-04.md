# Bounded upload withdrawal authority fence — 4 December 2026

DEV-010 · R040/R046 · RISK-F3-004 · Branch `antigravity/upload-withdrawal-authority-fence-2026-12-04` stacked on `637877ce9c7d7da3abde640da9e23b31d214e1bc`.

## Risk, scope, and budget

- **Threat:** Unbridged `ingestion.service.withdraw` bumped `Upload.generation` and purged storage without invalidating `ReleaseGate`, leaving a TOCTOU window between `release_stage`'s `authority_check` DB unlock and `transfer`, and allowing `record_clean_scan` to succeed on a withdrawn upload.
- **Stage impact:** Synthetic, loopback-only, no real users or upload endpoints.
- **Budget:** One bounded integration pass with disjoint parallel implementation/testing and independent read-only review (1 review correction used on test synchronization).

## What changed

1. **Remaining revocation map:** Added [`workers/parser/authority-invalidation-map.md`](../../workers/parser/authority-invalidation-map.md) enumerating all bridged, unwrapped service-level, and ORM-only authority-invalidation paths plus bypass vectors and sequencing.
2. **Contract update:** Updated [`workers/parser/synthetic-authority-bridge-contract.md`](../../workers/parser/synthetic-authority-bridge-contract.md) for `withdraw_upload`.
3. **Implementation (disjoint owner):**
   - `backend/modules/ingestion/service.py`: factored `withdraw` into `WithdrawalFence`, `fence_withdrawal_in_tx` (`UploadQuota -> Upload -> Learner` lock order), and `complete_withdrawal`, keeping `withdraw` backwards-compatible.
   - `backend/modules/ingestion/authority_bridge.py`: added `@_command`-decorated `SyntheticAuthorityBridge.withdraw_upload(actor, upload_id, store)` holding `ReleaseGate._lock` only across `ReleaseGate.invalidate(object_id=str(upload_id), commit_check=...)` (durable DB fence + `on_commit`), then running `complete_withdrawal` strictly outside `ReleaseGate._lock`.
4. **Tests (disjoint owner):**
   - `backend/tests/ingestion/test_authority_bridge.py`: added portable unit tests for caller-transaction rejection, invalid `upload_id` rejection, selective `object_id` invalidation vs unrelated upload, out-of-gate `complete_withdrawal` execution, content-free unchained `authority_denied` on purge error, and fail-closed `reconciliation_required` on fence error (29 passed).
   - `backend/tests/ingestion/postgres_probe.py` & `backend/tests/test_postgres_integration.py`: added 4 PostgreSQL race/concurrency probe groups (`70` total ingestion cases).

## Verification

- **Local checks passed:** `test_authority_bridge.py` (29 passed), `backend/tests/ingestion/` (817 passed, 56 Linux-only skipped), `backend/tests/ -m "not postgres"` (1,285 passed, 57 skipped), Django `manage.py check` (0 issues), `check_foundation.py`, `validate_project.py`, `model_economics.py`, and `tools/tests` (301 tests OK).
- **Independent review:** `ACCEPT_FOR_PREPARATION_AND_CI_VERIFICATION` in [`upload-withdrawal-fence-preparation-review-2026-12-04.json`](upload-withdrawal-fence-preparation-review-2026-12-04.json) after resolving one blocking concurrency race in `postgres_probe.py`.
- **Not run locally:** Live PostgreSQL 17 integration wrapper (`70` cases) and Linux-only memfd/seal tests require CI execution on the pushed branch before any runtime acceptance claim. No learner-visible feature added; F3, native scanner/PDF, and real uploads remain held.

## CI runtime verification (4 December 2026)

- **Tested source commit:** `1201db3fc2cd14a224cd6ae4aef980d5e6303123` (draft PR #28 against `codex/synthetic-authority-bridge-2026-12-04`).
- **Push runs passed:** `Local skeleton phase checks` (`47334654350`), `Foundation checks` (`47334654429`), `Dependency readiness` (`47334654330`).
- **CI counts (`47334654350`):** DB-free backend `1,341 passed, 1 deselected in 13.39s`; real PostgreSQL 17 wrapper `1 passed in 26.49s` enforcing all `70` ingestion cases (`injection_fixtures == 30`, including all 4 new `bridge-upload-withdraw-*` groups); foundation/tool tests `Ran 301 tests in 4.889s`.
- **Fresh pre-use & teardown:** Pre-use passed at `2026-12-04T12:31:59.344761+00:00` strictly before database step start `2026-12-04T12:32:04.3422199Z` (0 Critical/High/Unknown/KEV blockers, `temporary_exception: null`). Teardown passed with empty errors.
- **Artifact & compact receipts:** Artifact `15840922706` (`165` files, CRC OK, SHA-256 `5a5b8f48688cf230358b630fbb87de987016a2ad80f47cacbed52cbc46c61429`); compact receipts stored in [`upload-withdrawal-fence-47334654350/`](upload-withdrawal-fence-47334654350/).
- **Independent runtime review:** `ACCEPTED_FOR_BOUNDED_UPLOAD_WITHDRAWAL_FENCE` in [`upload-withdrawal-fence-runtime-review-2026-12-04.json`](upload-withdrawal-fence-runtime-review-2026-12-04.json) (after fixing `preuse-summary.json` `repository_bindings` lookup to exact 24 SHA-256 hashes + 1 `null`). Subsequent records commit contains no executable/test changes.
