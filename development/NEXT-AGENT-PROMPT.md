# Continue Sebaverse from the current checkpoint

Open `/Users/eldon/Documents/Sebaverse`. Work in this existing repository, not a duplicate. Read `AGENTS.md`, `development/CURRENT-STATE.md`, `development/QUALITY-BAR.md`, and `development/ACTIVE-HANDOFF.md` first, then `development/START-HERE.md` and `development/HANDOVER.md` if unsure of any procedure. Reconcile actual Git status, branch, HEAD, remote, and PRs before edits; preserve others' work.

Current handover state:
- `origin/main` (`05dcb2428b938b5bfa8b4e1fb0ce3fac7b702c3e`): PR #17, PR #46 (`593e3869`), PR #45 (`9557d3b1`), PR #47 (`c6ff0eb4`), and PR #49 (`05dcb242`, Ubuntu `2.39-0ubuntu8.13` CI native-patch approval & `MINIMUM` update) merged.
- `codex/grounded-tutor-poc-2026-12-08` (PR #48, `https://github.com/EldonsLogic/sebaverse/pull/48`): grounded-tutoring PoC (`POST /api/alpha/ask`, `OfflineGroundedResponder`, **no model ran**), synced with `origin/main` `05dcb242`; PoC correction cycles 2/2 **exhausted** (`a45638bb`, independent review `0e3cddd6` **PASS**). Unmerged pending founder decision.
- Local alpha startup: `make alpha-build && make alpha-serve` → `http://127.0.0.1:5175/` (`development/CONNECTED-ALPHA.md`). In-memory loopback demo only; does not pass F3/F4, deploy the product, or qualify uploads.
- Held unmerged branches: PR #40 (`codex/pdf-worker-glibc-base-proposal-2026-12-06`), PR #44 (`codex/transfer-question-2026-12-08`), PRs #18–39, S2 (`codex/s2-bound-launcher-prep-2026-12-07`), ClamAV (`codex/clamav-definitions-rights-2026-12-07`).
- Never push to `main`, never force-push, feature branches only, no attribution lines in commits or PR text. Do not merge PR #40, PR #44, or held PRs #18–39 without explicit founder authorization.
- Preserve U39 (open-source with reviewed commercial-compatible rights only; no paid licenses/services or spend) and U36 (no public naming/linking of private external design reference).
