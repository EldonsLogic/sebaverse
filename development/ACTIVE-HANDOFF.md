# Cross-agent transfer checkpoint — 1 December 2026

Transferring cleanly back to Codex from Antigravity.

## Git & PR state (verified)
- `main` (`origin/main`): `bc5ab70` (PR #17 manifest settlement fix).
- PR #18 (`codex/scanner-alternative-2026-11-30`, `0bc32ce`): open/draft, untouched, **6/6 hosted GitHub checks PASSED**; exact SHA-256 hashes verified against `evidence/scanner-fixture-review-2026-12-01.json`. Ready for explicit founder merge approval.
- `agent/release-gate-2026-12-01` (`bb6afca`): pushed to `origin`, **3/3 hosted Linux CI workflows PASSED**.
- `agent/dispatch-provisioner-2026-12-01` (`1e7ad0b`): pushed to `origin`, **3/3 hosted Linux CI workflows PASSED**.
- Active branch: `agent/scanner-controller-2026-12-01` (branched from `1e7ad0b`, pushed to `origin/agent/scanner-controller-2026-12-01`; verify remote SHA matches local HEAD after push).

## Completed bounded units (AFTER)
1. **DEV-010 / `RISK-F3-004` once-only release gate (`bb6afca`):** `workers/parser/release_gate.py` (`2680a98e...`) + 68 tests; `pro` verdict `ACCEPTED_FOR_BOUNDED_RELEASE_GATE_SEAM_ONLY`; Linux CI 3/3 PASSED.
2. **DEV-010 / `RISK-F3-004` per-dispatch key provisioner (`1e7ad0b`):** `workers/parser/dispatch_provisioner.py` (`af6b5e85...`) + 25 tests; `pro` verdict `ACCEPTED_FOR_BOUNDED_PROVISIONER_SEAM_ONLY`; Linux CI 3/3 PASSED.
3. **DEV-010 / `RISK-F3-004` trusted scanner controller (`agent/scanner-controller-2026-12-01`):**
   - `workers/parser/scanner_controller.py` (`sha256: 066c95cab53990abc4d9ca0b740a96ea0b6dcbdc471d8d1483b14ae5dda407b9`) — `Scanner Controller Implementer`
   - `backend/tests/ingestion/test_scanner_controller.py` (`sha256: c369b5a43fa141720ae810f4764a4deb315c383d8686c81e093d7ca8588cf121`) — `Scanner Controller Test Author`
   - `development/evidence/scanner-controller-review-2026-12-01.md` (`sha256: ac51dc40022b4257c35c40ae51327f4b5544a512a6fea94126ea43cbb3113619`) — `Independent Scanner Controller Reviewer` (`pro`) -> `ACCEPTED_FOR_BOUNDED_SCANNER_CONTROLLER_SEAM_ONLY` (0 blocking findings).
   - Root owned `workers/parser/scanner-controller-contract.md`, `workers/parser/README.md`, `development/evidence/scanner-controller-2026-12-01.md`, and handover/work-log files. Zero frozen parser modules modified.

## Actual checks & NOT RUN / failures
- PASSED: `pytest -v backend/tests/ingestion/test_scanner_controller.py` (48 passed in 0.10s; reviewer: 48 passed in 0.06s + standalone compatibility probes against `verify_manifest`, `digital_pdf._verify`, and `digital_pdf.run_job`).
- PASSED: `make test-ingestion` (680 passed, 14 skipped — existing Darwin Linux-only `sealed_source` skips).
- PASSED: `make backend-check` (1147 passed, 14 skipped, 1 deselected `postgres_integration`; `manage.py check` 0 issues).
- PASSED: `make foundation-check` (188 tests OK, `validate_project.py`, `model_economics.py`, `check_foundation.py` PASS) and `git diff --check` clean.
- LOCAL ENV LIMITATION: `python3 tools/check_dependencies.py` failed locally on macOS (lacks exact `npm 10.8.2`; verified passing on Linux CI).
- NOT RUN: Linux-only `sealed_source` tests (14 skipped on Darwin), `postgres_integration` (Linux/PostgreSQL CI), real OS IPC/mTLS/`SCM_RIGHTS`/cgroup v2 isolation, real scanner/PDFium execution, R039 Arabic/bilingual fidelity, full F3 phase exit.

## Exact next step
1. Verify `git status -sb`, remote SHA of `origin/agent/scanner-controller-2026-12-01`, and GitHub Actions push workflows (`gh run list --branch agent/scanner-controller-2026-12-01`).
2. Keep scanner candidate on HOLD (`evidence/fedora-source-rights-disposition-2026-12-01.md`); do NOT retry Fedora source transfers, do per-symbol exploration, or hunt suppliers.
3. Coordinate explicit founder merge approval for PR #18 (6/6 green) and the three stacked `RISK-F3-004` seams (`agent/release-gate-2026-12-01`, `agent/dispatch-provisioner-2026-12-01`, `agent/scanner-controller-2026-12-01`), and present a concrete reviewed options note for the next founder decision (e.g., F3 open-source scanner strategy under U39 vs R039 Arabic/bilingual corpus / RISK-F3-005 retention).
