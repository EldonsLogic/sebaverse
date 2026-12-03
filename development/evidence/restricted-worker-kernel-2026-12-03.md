# Restricted worker Linux experiment — failed in workflow cleanup (`47097980350`)

3 December 2026 · DEV-010 R040/R046 · Authority: `U41` / `AUTH-025` (consumed; one attempt only).

- **Run:** https://github.com/EldonsLogic/sebaverse/actions/runs/47097980350 (job `144223937947`, `ubuntu-24.04`, attempt `1`, conclusion: **`failure`**, 32 s)
- **Exact source:** `6fc338ba1eeac3e07d21fdab54ff6ec5356fcdec` on `codex/worker-proof-authorized-20261203` (pushed once after recording `U41`/`AUTH-025` in `6465dec76c421680277e268af7067a015a0a6b09`)
- **Independent verdict:** **`FAILED_WORKFLOW_CLEANUP_NOT_ACCEPTED`** (see [restricted-worker-kernel-review-2026-12-03.json](restricted-worker-kernel-review-2026-12-03.json))
- **Artifact:** ID `15715250825` (`restricted-worker-composition-proof`, 1329 bytes, zip SHA-256 `0509df6fe8528b41def10814798cf2860b92d8718ea1497866949fdadf2959ae`), containing `receipt.json` (SHA-256 `884cbe4f3e6bfc1b4cbc1e2b9a25f1575ad4be0867252f1d39ffd09dfbaa0cf9`), preserved under [restricted-worker-kernel-2026-12-03/](restricted-worker-kernel-2026-12-03/).

## What actually happened

1. **Non-root controller completed internally (`receipt.json` reports `"status": "passed", "step": "complete"`):**
   - Environment observed: Ubuntu 24.04.5 LTS, kernel `7.0.0-1018-aws`, `systemd 255 (255.4-1ubuntu8.19)`, `/usr/bin/python3` -> `/usr/bin/python3.12` (`3.12.3`).
   - All 4 reviewed file hashes and all 11 staged file hashes reported in `receipt.json` match `git show 6fc338ba1eeac3e07d21fdab54ff6ec5356fcdec:<path>` byte-for-byte.
   - Sibling (`sbw47097980350x1s.service` / `.slice`, PID `2333`, UID/GID `64359`) and four sequential `DynamicUser` cases — `normal` (PID `2353`, UID/GID `64545`), `direct_exit` (PID `2404`, UID/GID `62073`), `cancellation` (PID `2461`, UID/GID `62758`, `synthetic_cancellation: true`), and `timeout` (PID `2522`, UID/GID `64447`) — all reported `fd0_source_verified: true`, `launcher_reaped: true`, `recursive_populated_zero: true`, `slice_removed: true`, `unaffected_sibling: true`, and passing `sibling_cleanup`.
2. **Workflow `cleanup()` trap exited with code 1 (no acceptance):**
   - Step 3 (`Stage original fixture and run bounded nonroot controller`) failed with `Process completed with exit code 1.` and zero stdout/stderr diagnostics.
   - **Root cause:** `tools/proofs/restricted_worker.py` (`Manager.owned()`) guards `systemctl show` with `busctl ... GetUnit` to avoid systemd's on-demand `LoadUnit`, whereas `.github/workflows/restricted-worker-proof.yml` (`cleanup()`) calls `systemctl show "$unit" --property=LoadState --value` directly for `for suffix in service slice`. In systemd 255, querying an already-removed `.slice` via `systemctl show` implicitly loads it (`LoadState=loaded`) with default `Description=Slice /<stem>`, failing the `Description == "Sebaverse restricted worker fixture $stem"` ownership check and setting `result=1` silently.
   - Under [restricted-worker-run-decision-2026-12-03.md](restricted-worker-run-decision-2026-12-03.md), workflow failure or cleanup uncertainty remains **failure**. The run is **not accepted**.

## Bounded recovery proposal (awaits founder decision — not applied)

Per `U41`/`AUTH-025` and the two-correction-cycle budget already used on PR #23, no automatic repair or rerun was performed. `codex/worker-proof-authorized-20261203` remains frozen at `6fc338ba1eeac3e07d21fdab54ff6ec5356fcdec` and `codex/cgroup-proof-authorized-20261202` remains at `21a532977b6a1347e5e9d3474adfda53c6fc27c3`.

**Proposed minimal recovery (1 commit on a new preparation branch, 1 fresh independent review, 1 new founder-approved single-attempt run on a new reserved ref):**
1. Update `.github/workflows/restricted-worker-proof.yml` `cleanup()` to check `busctl --system call org.freedesktop.systemd1 /org/freedesktop/systemd1 org.freedesktop.systemd1.Manager GetUnit s "$unit"` (matching `Manager.absent()` in `restricted_worker.py`) before calling `systemctl show`, so unloaded `.slice` units are treated as absent rather than implicitly loaded; emit concise non-secret reason codes to stderr whenever `cleanup()` sets `result=1`.
2. Add a portable regression test in `tools/tests/test_restricted_worker.py` verifying that workflow `cleanup()` gates `systemctl show` behind `GetUnit`.
3. Keep `tools/proofs/restricted_worker.py` and `tools/proofs/restricted_worker_child.py` untouched unless review finds a defect; obtain fresh independent review of the new SHA-256 hashes, then request a new scoped single-attempt founder approval (new AUTH ID and new reserved branch ref).

No phase gate, security threshold/pin/binding, held PR #20–23, database hold, or F3 status changed.
