# Cross-agent transfer checkpoint — 1 December 2026

Transferring cleanly back to Codex from Antigravity.

## Git & PR state (verified)
- `main` (`origin/main`): `bc5ab70` (PR #17 manifest settlement fix).
- PR #18 (`codex/scanner-alternative-2026-11-30`, `0bc32ce`): open/draft, untouched, **6/6 hosted GitHub checks PASSED**; exact SHA-256 hashes verified against `evidence/scanner-fixture-review-2026-12-01.json`. Ready for explicit founder merge approval.
- `agent/release-gate-2026-12-01` (`bb6afca`): pushed to `origin`, **3/3 hosted GitHub Actions push workflows PASSED** on Linux CI (`Foundation checks`, `Dependency readiness`, `Local skeleton phase checks`).
- Active branch: `agent/dispatch-provisioner-2026-12-01` (branched from `bb6afca`, pushed to `origin/agent/dispatch-provisioner-2026-12-01`; verify remote SHA matches local HEAD after push).

## Completed bounded units (AFTER)
1. **DEV-010 / `RISK-F3-004` once-only release gate (`bb6afca`):** `workers/parser/release_gate.py` (`sha256: 2680a98e9f31687b27d1c5174eebe036b74c2a32ca0257b5e9b011aee2343bf9`) + `backend/tests/ingestion/test_release_gate.py` (`sha256: 31c319b0bd24765cdce6e68d0dfa199ab91a6d26253ccf38dd7c4747ba90c44c`); independent `pro` review `evidence/release-gate-review-2026-12-01.md` -> `ACCEPTED_FOR_BOUNDED_RELEASE_GATE_SEAM_ONLY` (0 blocking findings); Linux CI 3/3 PASSED.
2. **DEV-010 / `RISK-F3-004` per-dispatch key provisioner (`agent/dispatch-provisioner-2026-12-01`):**
   - `workers/parser/dispatch_provisioner.py` (`sha256: af6b5e85ed3566f0c2dfd4a80669333dfd5e8f03ce21349cdcabe5dff4b4c552`) — `Provisioner Implementer`
   - `backend/tests/ingestion/test_dispatch_provisioner.py` (`sha256: 9f68b12d42d8cdfd0cca5120c8c8f137e501911e653707fed5554ae787867e15`) — `Provisioner Test Author`
   - `development/evidence/dispatch-provisioner-review-2026-12-01.md` (`sha256: ab4c64efebda28e4dda35318b1b8d0ccf37526915c0bd572c6049b466217fbb8`) — `Independent Provisioner Reviewer` (`pro`) -> `ACCEPTED_FOR_BOUNDED_PROVISIONER_SEAM_ONLY` (0 blocking findings).
   - Root owned `workers/parser/dispatch-provisioner-contract.md`, `workers/parser/README.md`, `development/evidence/dispatch-provisioner-2026-12-01.md`, and handover/work-log files. Zero frozen parser modules modified.

## Actual checks & NOT RUN / failures
- PASSED: `pytest -v backend/tests/ingestion/test_dispatch_provisioner.py` (25 passed in 0.08s; reviewer: 25 passed in 0.04s + standalone probes `ALL_PROVISIONER_PROBES_OK`).
- PASSED: `make test-ingestion` (632 passed, 14 skipped — existing Darwin Linux-only `sealed_source` skips).
- PASSED: `make backend-check` (1099 passed, 14 skipped, 1 deselected `postgres_integration`; `manage.py check` 0 issues).
- PASSED: `make foundation-check` (188 tests OK, `validate_project.py`, `model_economics.py`, `check_foundation.py` PASS) and `git diff --check` clean.
- LOCAL ENV LIMITATION: `python3 tools/check_dependencies.py` failed locally on macOS (lacks exact `npm 10.8.2`; verified passing on Linux CI).
- NOT RUN: Linux-only `sealed_source` tests (14 skipped on Darwin), `postgres_integration` (Linux/PostgreSQL CI), real OS IPC/mTLS/`SCM_RIGHTS`/cgroup v2 isolation, real scanner/PDFium execution, R039 Arabic/bilingual fidelity, full F3 phase exit.

## Exact next step
1. Verify `git status -sb`, remote SHA of `origin/agent/dispatch-provisioner-2026-12-01`, and GitHub Actions push workflows on `agent/dispatch-provisioner-2026-12-01`.
2. Keep scanner candidate on HOLD (`evidence/fedora-source-rights-disposition-2026-12-01.md`); do NOT retry Fedora source transfers, do per-symbol exploration, or hunt suppliers.
3. Coordinate explicit founder merge approval for PR #18 (6/6 green) and the two stacked `RISK-F3-004` seams (`agent/release-gate-2026-12-01` and `agent/dispatch-provisioner-2026-12-01`), then select the next eligible bounded unit from `python3 tools/brief.py DEV-010` / `development/APPROVALS.md` (e.g., trusted scanner-controller attestation seam composing `DispatchProvisioner` + `ReleaseGate` + `DispatchDeadline` + `launcher_preflight` in pure stdlib, or founder options note on F3 scanner strategy under U39).
