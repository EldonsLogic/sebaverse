# Handover checkpoint — AUTH-025 run 47097980350 reviewed (failed in workflow cleanup) — 3 December 2026

Working branch: `antigravity/ci-audit-and-alpha-verify-2026-12-03`, branched from `5eb38588afe51a453c4563737d77a311f058303e` (`codex/worker-identity-preparation-2026-12-03`, draft PR #23). No active writers remain. PR #23's reviewed files (`6fc338ba1eeac3e07d21fdab54ff6ec5356fcdec`) and frozen connected-alpha source remain untouched.

## Completed in this session

1. **PR #23 CI audit & connected local alpha verification (`6860438`):**
   - Confirmed PR #23 (`5eb3858`) Foundation checks (`47092806414`, `47092818324`) and Dependency readiness (`47092805929`, `47092818164`) passed; Local skeleton (`47092805799`, `47092818315`) failed only on the unchanged 5-match database pre-use hold.
   - Re-verified AUTH-023 connected local alpha (`make test-alpha` 15 pass, `make alpha-build` pass, `alpha-smoke.mjs` 34/34 pass, server stopped and port 5175 freed) and updated `development/CONNECTED-ALPHA.md` after independent read-only doc audit. Evidence: `development/evidence/ci-audit-and-alpha-verify-2026-12-03.md`.
2. **U41 / AUTH-025 approval and single restricted-worker Linux run (`6465dec` + run `47097980350`):**
   - Recorded `U41` (`sources/restricted-worker-run-instruction.md`) and `AUTH-025` (`development/APPROVALS.md`), verified all four SHA-256 hashes of `6fc338ba1eeac3e07d21fdab54ff6ec5356fcdec` and absent trigger ref, and pushed exact `6fc338b` once to `codex/worker-proof-authorized-20261203`.
   - Run `47097980350` (attempt 1, job `144223937947`, Ubuntu 24.04) finished in 32 s with conclusion **`failure`** (exit code 1 in Step 3), while Step 4 uploaded artifact `15715250825` (`receipt.json`, SHA-256 `884cbe4f3e6bfc1b4cbc1e2b9a25f1575ad4be0867252f1d39ffd09dfbaa0cf9`).
   - Independent read-only review (`Independent Run 47097980350 Reviewer`) verified live metadata, artifact zip digest (`0509df6fe8528b41def10814798cf2860b92d8718ea1497866949fdadf2959ae`), all 4 reviewed + 11 staged SHA-256 hashes, and remote refs, issuing verdict **`FAILED_WORKFLOW_CLEANUP_NOT_ACCEPTED`**.
   - Controller `receipt.json` reported `"status": "passed", "step": "complete"` across sibling + 4 sequential DynamicUser cases (`normal`, `direct_exit`, `cancellation`, `timeout`; distinct UIDs `64359`, `64545`, `62073`, `62758`, `64447`), but workflow `cleanup()` called `systemctl show` on `.slice` units without a `busctl GetUnit` guard; systemd 255 implicitly loaded them with default `Description=Slice /<stem>`, causing `result=1` with no stderr.
   - Preserved `receipt.json`, `run-metadata.json`, and `log-excerpt.txt` under `development/evidence/restricted-worker-kernel-2026-12-03/`, with full analysis and bounded recovery proposal in `development/evidence/restricted-worker-kernel-2026-12-03.md` and `development/evidence/restricted-worker-kernel-review-2026-12-03.json`.

## Preserved boundaries & next action

- **Do NOT touch consumed trigger refs:** `codex/worker-proof-authorized-20261203` (`6fc338ba1eeac3e07d21fdab54ff6ec5356fcdec`, AUTH-025 consumed) and `codex/cgroup-proof-authorized-20261202` (`21a532977b6a1347e5e9d3474adfda53c6fc27c3`, AUTH-024 consumed).
- **Do NOT silently repair PR #23** (two preparation correction cycles already used) or rerun `47097980350`.
- **Next command:** `git status -sb && git log -4 --oneline && python3 tools/brief.py DEV-010`, then check whether founder has approved the bounded workflow-cleanup recovery proposal in `development/evidence/restricted-worker-kernel-2026-12-03.md` (new preparation commit fixing `cleanup()` with `busctl GetUnit` + stderr reason codes + portable test, fresh independent review, and new single-attempt AUTH/reserved ref).
