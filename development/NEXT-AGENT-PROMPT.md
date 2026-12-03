# Continue Sebaverse from reviewed restricted-worker cleanup recovery

Use existing `/Users/eldon/Documents/Sebaverse` (https://github.com/EldonsLogic/sebaverse). Read root `AGENTS.md`, `development/CURRENT-STATE.md`, `development/QUALITY-BAR.md`, and `development/ACTIVE-HANDOFF.md`. Inspect actual Git status, branches, remote refs, open PRs, and CI before trusting narrative records, and run `python3 tools/brief.py DEV-010`.

Current branch: `antigravity/worker-cleanup-recovery-2026-12-03`. It contains independently reviewed recovery preparation source **`7693448de4dd5456699411c6cdf0911779dcac3a`** (review JSON: `development/evidence/restricted-worker-recovery-review-2026-12-03.json`), which fixes the `AUTH-025` run `47097980350` workflow `cleanup()` defect by guarding `systemctl show` with `busctl GetUnit` + stderr reason codes and adding 4 portable workflow-contract tests (36/36 pass; `restricted_worker.py` and `restricted_worker_child.py` are byte-for-byte unchanged from `6fc338b`). No Linux run has occurred on `7693448`.

Next: read `development/evidence/restricted-worker-recovery-run-decision-2026-12-03.md` and check whether the founder has subsequently recorded explicit approval (`U42` / `AUTH-026`) for its exact one-run request. If absent, do NOT push to `codex/worker-proof-authorized-20261203-r2`. If approved, record `U42` and `AUTH-026` first, verify the 4 SHA-256 hashes of `7693448de4dd5456699411c6cdf0911779dcac3a` and that `codex/worker-proof-authorized-20261203-r2` is absent, then push exact `7693448de4dd5456699411c6cdf0911779dcac3a` once to `codex/worker-proof-authorized-20261203-r2` and run an independent live-metadata/receipt review.

Keep BOTH consumed trigger refs untouched (never push, rerun, delete, or recreate):
- `codex/worker-proof-authorized-20261203` at `6fc338ba1eeac3e07d21fdab54ff6ec5356fcdec` (AUTH-025 consumed)
- `codex/cgroup-proof-authorized-20261202` at `21a532977b6a1347e5e9d3474adfda53c6fc27c3` (AUTH-024 consumed)

Do not modify PR #23 (`5eb3858`), merge held PRs #20–23, alter security thresholds/pins/bindings/exception dates, install new dependencies/native assets, spend money, deploy, or mark a phase passed. Keep continuity records updated, run `make foundation-check`, commit, push, and verify remote SHA.
