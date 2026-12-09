# Continue Sebaverse from the current checkpoint

Open `/Users/eldon/Documents/Sebaverse`. Work in this existing repository, not a duplicate. Read `AGENTS.md`, `development/CURRENT-STATE.md`, `development/QUALITY-BAR.md`, and `development/ACTIVE-HANDOFF.md` first, then `development/START-HERE.md` and `development/HANDOVER.md` if unsure of any procedure. Reconcile actual Git status, branch, HEAD, remote, and PRs before edits; preserve others' work.

Current handover state:
- `origin/main` (`84d7db544ffcb5be088eed5bcd782e1597a8eaf9`): PR #17, PR #46 (`593e3869`), PR #45 (`9557d3b1`), PR #47 (`c6ff0eb4`), PR #49 (`05dcb242`, Ubuntu `2.39-0ubuntu8.13` CI native-patch approval & `MINIMUM`), and PR #48 (`84d7db54`, Grounded tutoring PoC `OfflineGroundedResponder`, **scripted/no AI model runs**) merged (`main` CI 3/3 **success**).
- Local `Qwen2.5-1.5B-Instruct` (`Q4_K_M`) experiment (`codex/local-llm-1-5b-experiment-2026-12-09`, unmerged PR into `main`): empirically **REJECTED** on 8 GiB M2 (`F-EX-1` aborted at `total_ms=16988.7`, `swap_delta=+696.8 MiB`, `unverified_anchor` hallucination). `OfflineGroundedResponder` (`scripted_offline`) remains the default runtime responder.
- Handover PR: `codex/main-poc-handover-2026-12-09` (merged into `main` as `6b594a6671e12569e182c0fbd5f785c00c56a1de`).
- Local alpha startup: `make alpha-build && make alpha-serve` → `http://127.0.0.1:5175/` (`development/CONNECTED-ALPHA.md`). In-memory loopback demo only; does not pass F3/F4, deploy the product, or qualify uploads.
- Held unmerged branches: PR #40 (`codex/pdf-worker-glibc-base-proposal-2026-12-06`), PR #44 (`codex/transfer-question-2026-12-08`), PRs #18–39, S2 (`codex/s2-bound-launcher-prep-2026-12-07`), ClamAV (`codex/clamav-definitions-rights-2026-12-07`).
- Never push to `main`, never force-push, feature branches only, no attribution lines in commits or PR text. Do not merge PR #40, PR #44, or held PRs #18–39 without explicit founder authorization.
- Preserve U39 (open-source with reviewed commercial-compatible rights only; no paid licenses/services or spend) and U36 (no public naming/linking of private external design reference).
