# Active handoff — 9 December 2026 (`main` `84d7db54` merged, PoC live locally)

- **Merged `main`:** `84d7db544ffcb5be088eed5bcd782e1597a8eaf9` (PR #48 merged, guarded on `f0e18e4e66000a4d5b4a7c85fe79bcc1ff3a6a51`; PR #49 Ubuntu `2.39-0ubuntu8.13` repair merge SHA `05dcb2428b938b5bfa8b4e1fb0ce3fac7b702c3e`). `main` CI 3/3 **success** (`48325904262`, `48325904279`, `48325904378`).
- **What is on `main` (scripted, no AI model runs):** `POST /api/alpha/ask` with `OfflineGroundedResponder` (`scripted_offline`, `retrieve_scoped` + `resolve_citation`, test-only `MockGroundedResponder`), stage-gated to `explain` and item-0 `guided`, honest `AttemptEvidence` (`tutor_question`, `hint_and_tutor`), and RTL Q&A UI with explicit scripted/no-external-AI notice.
- **Verified on merged `main` (`84d7db54`):** `make alpha-build` (`index-CwUdQxdJ.js` / `index-CXO28w6S.css`); `make test-alpha` 291 passed; backend 1423/15; `cd web && npx tsc --noEmit` exit 0; `alpha-smoke.mjs` 167/167 passed against `make alpha-serve` on `http://127.0.0.1:5175/` (supported questions, unsupported boundaries, and assistance labels verified).
- **Handover branch:** `codex/main-poc-handover-2026-12-09` (documentation-only PR into `main`; no direct push to `main`).
- **Unmerged held branches preserved untouched:** PR #40 (`codex/pdf-worker-glibc-base-proposal-2026-12-06`), PR #44 (`codex/transfer-question-2026-12-08`), PRs #18–39, S2, ClamAV.
- **Ownership:** no agent holds source ownership.
