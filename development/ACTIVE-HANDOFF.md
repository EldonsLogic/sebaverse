# Handover checkpoint — Restricted-worker cleanup recovery prepared, awaits AUTH-026 — 3 December 2026

Working branch: `antigravity/worker-cleanup-recovery-2026-12-03`, branched from `c20c7727c7d7017fce9c22612b7ee94d74441c79`. No active writers remain.

## Exact reviewed recovery source (`7693448de4dd5456699411c6cdf0911779dcac3a`)

- `tools/proofs/restricted_worker.py`: `7e8263e51ea75e7b8c8a6ae6c6cbe9990b9b5309fb3d4c6a4c2711a8cfe21aa4` (unchanged vs `6fc338b`)
- `tools/proofs/restricted_worker_child.py`: `ad03a65cc2a5096fca727d67206cb5ba76b7b1e8b79ec53d53611b0c27281e10` (unchanged vs `6fc338b`)
- `tools/tests/test_restricted_worker.py`: `7f5c22c2ec47452976b43a1487f448622614a36388d7837e205438d5678011eb` (disjoint test worker added 4 workflow-contract tests; 36/36 pass)
- `.github/workflows/restricted-worker-proof.yml`: `44b5dcbefc51ff1651d77ec7ec2074919f69ee055eff6396fd9e090669b1c5fa` (root added `busctl GetUnit` guard + stderr reason codes in `cleanup()`, switched trigger to absent `codex/worker-proof-authorized-20261203-r2`)
- Independent review (`Independent Cleanup Recovery Reviewer`): **`ACCEPTED_FOR_SYNTHETIC_EXPERIMENT_PREPARATION_ONLY`** (`development/evidence/restricted-worker-recovery-review-2026-12-03.json`). Closing records only changed after `7693448`.

## Verification & remote refs

- Independent 36 portable tests pass (`python3 -B -m unittest discover -s tools/tests -p test_restricted_worker.py -v`); `bash -n` and `git diff --check` pass; root `make foundation-check` passes (252 tests).
- Remote refs verified: `codex/worker-proof-authorized-20261203-r2` **absent**; consumed `codex/worker-proof-authorized-20261203` unchanged at `6fc338ba1eeac3e07d21fdab54ff6ec5356fcdec`; consumed `codex/cgroup-proof-authorized-20261202` unchanged at `21a532977b6a1347e5e9d3474adfda53c6fc27c3`; `codex/worker-identity-preparation-2026-12-03` (PR #23) unchanged at `5eb38588afe51a453c4563737d77a311f058303e`; `main` unchanged at `eaf7a8805d7a502229587dc4d89c869ebc34a301`.

## Next action

- Read `development/evidence/restricted-worker-recovery-run-decision-2026-12-03.md` and verify whether founder has explicitly approved its exact one-run request (`U42` / `AUTH-026`).
- If approved: record `U42` and `AUTH-026`, re-verify the 4 SHA-256 hashes of `7693448de4dd5456699411c6cdf0911779dcac3a` and that `codex/worker-proof-authorized-20261203-r2` is absent, then push exact `7693448de4dd5456699411c6cdf0911779dcac3a` once to `codex/worker-proof-authorized-20261203-r2`.
- Next command: `git status -sb && git log -3 --oneline && python3 tools/brief.py DEV-010`.

## Pre-activation update — U42 / AUTH-026 recorded (3 December 2026)

Founder approved `U42` / `AUTH-026` for one push of exact reviewed source `7693448de4dd5456699411c6cdf0911779dcac3a` to absent `codex/worker-proof-authorized-20261203-r2`. All four SHA-256 hashes verified; both consumed refs verified untouched. Pushing `7693448de4dd5456699411c6cdf0911779dcac3a` once next.
