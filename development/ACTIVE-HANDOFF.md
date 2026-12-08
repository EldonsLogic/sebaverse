# Active handoff — 8 December 2026 (Grounded-tutor PoC on `codex/grounded-tutor-poc-2026-12-08`)

- **Branch:** `codex/grounded-tutor-poc-2026-12-08` from `origin/main` (`c6ff0eb424bbbe8637ff2c7fe851cd0e879bb877`), unmerged PR into `main`.
- **What was built (no model ran):** `POST /api/alpha/ask` with `OfflineGroundedResponder` (`scripted_offline`, `retrieve_scoped` + `resolve_citation`, test-only `MockGroundedResponder`), stage-gated to `explain` and item-0 `guided`, honest `AttemptEvidence` (`tutor_question`, `hint_and_tutor`), and RTL Q&A UI with explicit scripted/no-external-AI notice.
- **Checks & reviews:** `make test-alpha` 291 passed; backend 1423/15; `tsc` 0; `alpha-build` (`index-CwUdQxdJ.js` / `index-CXO28w6S.css`); `alpha-smoke.mjs` 167/167 passed on `http://127.0.0.1:5175/`; `validate_project.py`, `model_economics.py`, `check_foundation.py` PASS. Independent content (`ac8be1c9`) & code (`4d2a2405`) reviews: **APPROVE WITH NOTES** (cycle 1 applied). Evidence: `development/evidence/grounded-tutor-poc-2026-12-08/README.md`.
- **Unmerged held branches preserved untouched:** PR #40 (`codex/pdf-worker-glibc-base-proposal-2026-12-06`), PR #44 (`codex/transfer-question-2026-12-08`), PRs #18–39, S2, ClamAV.
- **Ownership:** no agent holds source ownership.
