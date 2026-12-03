# Proposed one-off restricted-worker cleanup recovery run — not authorized

3 December 2026 · DEV-010 R040/R046 · Preparation branch: `antigravity/worker-cleanup-recovery-2026-12-03` (branched from `c20c7727c7d7017fce9c22612b7ee94d74441c79`, preserving PR #23 and both consumed trigger refs untouched). Exact independently reviewed execution source: **`7693448de4dd5456699411c6cdf0911779dcac3a`** (hashes bound in [restricted-worker-recovery-review-2026-12-03.json](restricted-worker-recovery-review-2026-12-03.json)). This proposal grants no execution permission.

## Why a new single-attempt run is needed

In `AUTH-025` run `47097980350` (verdict `FAILED_WORKFLOW_CLEANUP_NOT_ACCEPTED`, [restricted-worker-kernel-2026-12-03.md](restricted-worker-kernel-2026-12-03.md)), the non-root controller completed internally (`receipt.json` reported `"status": "passed", "step": "complete"` across sibling + all 4 `DynamicUser` cases), but Step 3 exited with code 1 because `.github/workflows/restricted-worker-proof.yml` `cleanup()` called `systemctl show` on `.slice` units without a `busctl GetUnit` guard, causing `systemd 255` to implicitly load them with default `Description=Slice /<stem>`.

## Exact changes in `7693448de4dd5456699411c6cdf0911779dcac3a`

- `tools/proofs/restricted_worker.py` and `tools/proofs/restricted_worker_child.py`: **unchanged** (byte-for-byte identical to `6fc338ba1eeac3e07d21fdab54ff6ec5356fcdec`).
- `.github/workflows/restricted-worker-proof.yml`: guards `systemctl show` in `cleanup()` with `/usr/bin/busctl --system --timeout=3s call org.freedesktop.systemd1 /org/freedesktop/systemd1 org.freedesktop.systemd1.Manager GetUnit s "$unit"` (matching `Manager.absent()`), emits concise non-secret stderr reason codes on any `result=1` path, and switches the trigger branch to previously absent `codex/worker-proof-authorized-20261203-r2`.
- `tools/tests/test_restricted_worker.py`: adds 4 portable workflow-contract regression tests (`36/36` passing).

## Request scope (proposed `AUTH-026`)

Push exact reviewed commit **`7693448de4dd5456699411c6cdf0911779dcac3a`** once to previously absent reserved ref **`codex/worker-proof-authorized-20261203-r2`**, triggering one 6-minute Ubuntu 24.04 GitHub Actions attempt.

- Same boundaries as `AUTH-025`: synthetic fixtures only, zero paid services, zero new installations, no security/threshold/pin/binding/exception changes, no held-PR merges, no phase transition.
- Both consumed trigger refs remain untouched: `codex/worker-proof-authorized-20261203` (`6fc338ba1eeac3e07d21fdab54ff6ec5356fcdec`) and `codex/cgroup-proof-authorized-20261202` (`21a532977b6a1347e5e9d3474adfda53c6fc27c3`).
- Success requires workflow conclusion `success` (attempt 1), complete `receipt.json` + zero cleanup errors, and fresh independent live-metadata/hash review. Any workflow failure remains failure with no automatic rerun.

If approved, record a new founder source (`U42`) and `AUTH-026` entry before pushing `7693448de4dd5456699411c6cdf0911779dcac3a` once to `codex/worker-proof-authorized-20261203-r2`.

## Execution outcome — 3 December 2026 (`U42` / `AUTH-026`, consumed)

Approved in [U42](../../sources/restricted-worker-recovery-run-instruction.md) / `AUTH-026` and executed once as run `47100323047` (attempt `1`, `codex/worker-proof-authorized-20261203-r2` @ `7693448de4dd5456699411c6cdf0911779dcac3a`). Overall workflow conclusion: **`success`** (28 s, zero `cleanup:` stderr errors, artifact `15715722379`). Independent verdict: **`ACCEPTED_FOR_BOUNDED_AUTHORED_WORKER_COMPOSITION_MECHANICS_ONLY`**. See [restricted-worker-recovery-2026-12-03.md](restricted-worker-recovery-2026-12-03.md) and [restricted-worker-recovery-kernel-review-2026-12-03.json](restricted-worker-recovery-kernel-review-2026-12-03.json). Allowance consumed; preserve `codex/worker-proof-authorized-20261203-r2` unchanged.
