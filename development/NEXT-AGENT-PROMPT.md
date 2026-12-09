# Continue Sebaverse from the current checkpoint

Open `/Users/eldon/Documents/Sebaverse`. Work in this existing repository, not a duplicate. Read `AGENTS.md`, `development/CURRENT-STATE.md`, `development/QUALITY-BAR.md`, and `development/ACTIVE-HANDOFF.md` first, then `development/START-HERE.md` and `development/HANDOVER.md` if unsure of any procedure. Reconcile actual Git status, branch, HEAD, remote, and PRs before edits; preserve others' work.

Current handover state:
- `origin/main` (`84d7db544ffcb5be088eed5bcd782e1597a8eaf9`): PR #17, PR #46 (`593e3869`), PR #45 (`9557d3b1`), PR #47 (`c6ff0eb4`), PR #49 (`05dcb242`, Ubuntu `2.39-0ubuntu8.13` CI native-patch approval & `MINIMUM`), and PR #48 (`84d7db54`, Grounded tutoring PoC `OfflineGroundedResponder`, **scripted/no AI model runs**) merged (`main` CI 3/3 **success**).
- Proposal branch `codex/local-model-poc-proposal-2026-12-09` (unmerged): `development/local-model-poc-proposal-2026-12-09.md` proposes single U39-verified candidate `Qwen/Qwen2.5-1.5B-Instruct-GGUF` (`q4_k_m`, `Apache-2.0`) + `llama-cpp-python==0.3.38` (`MIT`) in isolated `work/local-llm-venv/`; **all downloads, installs, and model runs ON HOLD** pending founder authorization.
- Handover PR: `codex/main-poc-handover-2026-12-09` (merged into `main` as `6b594a6671e12569e182c0fbd5f785c00c56a1de`).
- Local alpha startup: `make alpha-build && make alpha-serve` → `http://127.0.0.1:5175/` (`development/CONNECTED-ALPHA.md`). In-memory loopback demo only; does not pass F3/F4, deploy the product, or qualify uploads.
- Held unmerged branches: PR #40 (`codex/pdf-worker-glibc-base-proposal-2026-12-06`), PR #44 (`codex/transfer-question-2026-12-08`), PRs #18–39, S2 (`codex/s2-bound-launcher-prep-2026-12-07`), ClamAV (`codex/clamav-definitions-rights-2026-12-07`).
- Never push to `main`, never force-push, feature branches only, no attribution lines in commits or PR text. Do not merge PR #40, PR #44, or held PRs #18–39 without explicit founder authorization.
- Preserve U39 (open-source with reviewed commercial-compatible rights only; no paid licenses/services or spend) and U36 (no public naming/linking of private external design reference).
