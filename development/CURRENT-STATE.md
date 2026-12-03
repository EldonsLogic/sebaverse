# Current checkpoint — 3 December 2026

Recovery preparation branch `antigravity/worker-cleanup-recovery-2026-12-03`, based on `c20c772` (`antigravity/ci-audit-and-alpha-verify-2026-12-03`). Reviewed recovery execution source **`7693448de4dd5456699411c6cdf0911779dcac3a`** is independently accepted for preparation only, not executed.

Changes in `7693448`: `.github/workflows/restricted-worker-proof.yml` guards `systemctl show` in `cleanup()` with `busctl GetUnit` (fixing the `AUTH-025` run `47097980350` failure), adds concise non-secret stderr reason codes, and switches the trigger to previously absent `codex/worker-proof-authorized-20261203-r2`; `tools/tests/test_restricted_worker.py` adds 4 portable workflow-contract tests (36/36 pass). `tools/proofs/restricted_worker.py` and `restricted_worker_child.py` are byte-for-byte unchanged from `6fc338b`.

Checks: independent 36 portable tests pass; `bash -n` and `git diff --check` pass; root `make foundation-check` passes (252 tests). Hashes bound in `development/evidence/restricted-worker-recovery-review-2026-12-03.json`. No Linux run has occurred on `7693448`.

Next: seek explicit founder approval (`U42` / `AUTH-026`) for [restricted-worker-recovery-run-decision-2026-12-03.md](evidence/restricted-worker-recovery-run-decision-2026-12-03.md) before pushing exact `7693448de4dd5456699411c6cdf0911779dcac3a` once to absent `codex/worker-proof-authorized-20261203-r2`. Never infer approval from a general continuation.

Preserve BOTH consumed trigger refs unchanged: `codex/worker-proof-authorized-20261203` (`6fc338ba1eeac3e07d21fdab54ff6ec5356fcdec`, AUTH-025 consumed, run `47097980350` failed in cleanup) and `codex/cgroup-proof-authorized-20261202` (`21a532977b6a1347e5e9d3474adfda53c6fc27c3`, AUTH-024 consumed). `main` remains `eaf7a88`; draft PRs #20–23 remain held/unmerged. F3 (`DEV-010`), database pre-use hold, scanner (`R040`), native PDF/OCR (`R039`), and storage/retention (`RISK-F3-005`) remain open.

U42/AUTH-026 recorded (3 December 2026): founder explicitly approved one push of exact reviewed source `7693448de4dd5456699411c6cdf0911779dcac3a` to absent `codex/worker-proof-authorized-20261203-r2` (four SHA-256 hashes verified; both consumed refs untouched). Activating single run next; actual Linux results pending independent review.
