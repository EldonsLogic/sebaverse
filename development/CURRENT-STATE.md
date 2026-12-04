# Current checkpoint — 4 December 2026

Branch `antigravity/timed-expiry-witness-pinning-2026-12-04`, stacked on preserved `antigravity/upload-withdrawal-authority-fence-2026-12-04` (`a7ba22d`, exact tested source `1201db3`, draft PR #28 untouched). Implemented timed-expiry witness pinning across dispatches: `authorized_witnesses` deterministically pins qualifying `ConsentRecord` and `Entitlement` IDs and original `expires_at` cutoffs at `register_claim`, rejects overlong `DispatchDeadline`s, and re-verifies exact pinned IDs, unchanged original expiry timestamps, and `checked_at < authority_cutoff` at `release_stage` (`authority_check`).

No changes to `workers/parser/release_gate.py`, `dispatch_deadline.py`, `service.py`, `cleanup.py`, migrations, dependencies, native assets, or security pins. Parallel disjoint implementation and test agents completed all source/test changes; independent read-only review returned `ACCEPT_FOR_PREPARATION_AND_CI_VERIFICATION` with 0 blocking defects (`evidence/timed-expiry-witness-pinning-preparation-review-2026-12-04.json`).

Local checks passed: 31 bridge unit tests, 1,287 DB-free backend tests (57 skipped), Django system check (0 issues), `check_foundation.py`, `validate_project.py`, `model_economics.py`, and 301 tool tests. Live PostgreSQL 17 integration (74 ingestion cases) requires gated CI verification and independent runtime review before acceptance.

Scope limit: pins witnesses at `register_claim` and `release_stage` `authority_check` under `ReleaseGate._lock`; does not claim enforcement at the precise OS descriptor transfer / first-readability instant. No learner-visible feature added; F3, real uploads, native scanner/PDF qualification, and held PR merges remain held.
