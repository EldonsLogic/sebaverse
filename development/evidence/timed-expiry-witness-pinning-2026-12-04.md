# Bounded timed-expiry witness pinning — 4 December 2026

DEV-010 · R040/R046 · RISK-F3-004 · Branch `antigravity/timed-expiry-witness-pinning-2026-12-04` stacked on `a7ba22d94eefaf8b407a305f5331f7de6948daae`.

## Risk, acceptance criteria, and budget

- **Threat:** `authorized_resource` evaluated `ConsentRecord` and `Entitlement` dynamically at each check without pinning the original qualifying witnesses, allowing a replacement or renewed witness (or an in-place expiry extension) to silently extend an existing dispatch's authority (`production-authority-proposal.md` L34).
- **Stage impact:** Synthetic, loopback-only, no real users or upload endpoints.
- **Budget:** One bounded integration pass with disjoint parallel implementation/testing and independent read-only review (maximum 2 correction cycles; 0 used in preparation).
- **Acceptance criteria:**
  1. `authorized_witnesses` deterministically selects qualifying `ConsentRecord` and `Entitlement` (`order_by('-expires_at', 'pk').first()`) and enforces pinned IDs when provided; `authorized_resource` remains 100% backwards-compatible.
  2. `SyntheticAuthorityBridge.register_claim` pins `(consent_id, consent_expires_at, entitlement_id, entitlement_expires_at)` and rejects any `DispatchDeadline` whose `expires_at > min(consent_expires_at, entitlement_expires_at)`.
  3. `SyntheticAuthorityBridge.release_stage` (`authority_check`) re-verifies exact pinned IDs, unchanged original `expires_at` timestamps (rejecting in-place extension/mutation), and `checked_at < authority_cutoff`.
  4. Replacement/renewed or competing witnesses cannot rescue or extend a dispatch whose pinned witness expired, was revoked, or was mutated; unchanged valid dispatches continue to pass.
  5. Explicit boundary: witness pinning is enforced at `register_claim` and `release_stage` `authority_check` under `ReleaseGate._lock`, NOT at the precise OS descriptor transfer / first-readability instant.

## What changed

- **Implementation (disjoint owner):** `backend/modules/access/service.py` (`AuthorityWitnesses`, `authorized_witnesses`, `authorized_resource` delegation) and `backend/modules/ingestion/authority_bridge.py` (`PinnedWitnesses`, `_live_binding`, `register_claim`, `release_stage`, `pinned_witnesses`).
- **Tests (disjoint owner):** `backend/tests/ingestion/test_authority_bridge.py` (portable DB-free cutoff, in-place extension, expiry, and revocation tests; 31 passed), `backend/tests/ingestion/postgres_probe.py` (4 new PostgreSQL probe groups), `backend/tests/test_postgres_integration.py` (`74` ingestion cases).
- **Contracts:** Updated `workers/parser/synthetic-authority-bridge-contract.md` and `workers/parser/authority-invalidation-map.md`.
- **Untouched:** `workers/parser/release_gate.py`, `workers/parser/dispatch_deadline.py`, `backend/modules/ingestion/service.py`, `cleanup.py`, migrations, dependencies, native assets, and security pins.

## Preparation verification

- **Local checks passed:** `test_authority_bridge.py` (31 passed), `backend/tests/ -m "not postgres"` (1,287 passed, 57 skipped), Django `manage.py check` (0 issues), `check_foundation.py`, `validate_project.py`, `model_economics.py`, and `tools/tests` (301 tests OK).
- **Independent preparation review:** `ACCEPT_FOR_PREPARATION_AND_CI_VERIFICATION` (`0` blocking defects) in [`timed-expiry-witness-pinning-preparation-review-2026-12-04.json`](timed-expiry-witness-pinning-preparation-review-2026-12-04.json).
- **Not run locally:** Live PostgreSQL 17 integration wrapper (`74` cases) requires gated CI execution and independent runtime review before acceptance.
