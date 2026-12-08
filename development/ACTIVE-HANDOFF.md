# Active handoff — 8 December 2026 (`main` `9557d3b1` merged)

- **Merged `main`:** `9557d3b1af12f28671c10894d21eaa99b0b96ea0` (PR #45 merged, guarded on `ba114942258c173516633b54c9a8f1e87ae97ceb`; PR #46 Option C DB merge SHA `593e3869189873f48460e19d723953c2f35de940`). `main` CI 3/3 **success** (`48121232411`, `48121232377`, `48121232514`).
- **Verified on merged `main` (`9557d3b1`):** `make test-alpha` 266 passed; `cd web && npx tsc --noEmit` exit 0; `make alpha-build` (`index-CLSK1ccc.js` / `index-DNezNBmr.css`); `alpha-smoke.mjs` 160/160 passed against `make alpha-serve` on `http://127.0.0.1:5175/` (both lessons open locally).
- **Startup & limits:** `make alpha-build && make alpha-serve` → `http://127.0.0.1:5175/` (`development/CONNECTED-ALPHA.md`). Loopback in-memory demo only (30 min TTL, no accounts/persistence/model calls/uploads, AI-only `demonstration-reviewed`); does not pass F3/F4, deploy the product, or qualify uploads.
- **Unmerged held branches preserved untouched:** PR #40 (`codex/pdf-worker-glibc-base-proposal-2026-12-06`), PR #44 (`codex/transfer-question-2026-12-08`), PRs #18–39, S2 (`codex/s2-bound-launcher-prep-2026-12-07`), ClamAV (`codex/clamav-definitions-rights-2026-12-07`).
- **Handover branch:** `codex/main-alpha-handover-2026-12-08` (documentation-only PR into `main`; no direct push to `main`).
- **Ownership:** no agent holds source ownership.
