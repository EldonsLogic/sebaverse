# Active handoff — 8 December 2026 (local alpha integration)

- **Branch:** `codex/alpha-main-integration-2026-12-08` from `origin/main` (`eaf7a8805d7a502229587dc4d89c869ebc34a301`).
- **Scope on this branch:** completed local teaching alpha only (AUTH-056, AUTH-057, AUTH-058, and 8 Dec cleanup from `9c64c15ac9bb09fa178c337402665db6ce6d7e38`) plus surgical alpha-only documentation updates. Zero unrelated scanner/parser/ingestion infrastructure imported.
- **Unmerged branches preserved untouched:** PR #44 (`codex/transfer-question-2026-12-08`, head `c367e0f0`), PR #40 (`codex/pdf-worker-glibc-base-proposal-2026-12-06`), PRs #18–39, S2 (`codex/s2-bound-launcher-prep-2026-12-07`), and ClamAV definitions rights (`codex/clamav-definitions-rights-2026-12-07`) remain unmerged and held.
- **Verification & review:** `make test-alpha` 266 passed; `pytest backend/tests -q` 1398 passed, 15 skipped; `cd web && npx tsc --noEmit` exit 0; `make alpha-build` (`index-CLSK1ccc.js` / `index-DNezNBmr.css`); `alpha-smoke.mjs` 160/160 passed; `validate_project.py`, `model_economics.py`, `check_foundation.py` PASS. Independent integration review (`57bd2d17-dfd4-4bb9-b348-4415ec8356de`): **APPROVE** (0 blocking, 0 should-fix).
- **Ownership:** no agent holds source ownership.
