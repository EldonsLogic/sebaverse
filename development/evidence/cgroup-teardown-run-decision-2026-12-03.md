# DEV-010 — Exact owned-subtree teardown experiment decision

3 December 2026 · R040/R046, RISK-F3-004. Status: PREPARED AND INDEPENDENTLY REVIEWED, execution NOT RUN; no founder run approval recorded. Threat: a fixture descendant can leave a process group with setsid and outlive its direct parent. No actual untrusted documents, scanner, PDF engine, database or credentials enter this experiment.

## Concrete proposed action

Approve one disposable existing public Ubuntu GitHub Actions experiment from the reviewed preparation snapshot. After approval only, create/push exact source to the previously absent reserved branch `codex/cgroup-proof-authorized-20261202`. The new workflow triggers ONLY that exact branch; normal preparation pushes and PRs cannot start the privileged proof. No merge of held parent PR20/21 or workflow registration on main is needed. No wildcard, dispatch, PR event or user inputs. Do not rerun or push new commits to the reserved branch without applicable approval.

The [prepared workflow](../../.github/workflows/cgroup-teardown-proof.yml) uses existing pinned actions and installed Python/systemd, no installs. It requests one named transient service through sudo systemd-run; payload runs as current non-root runner UID/GID with explicit workspace directory, NoNewPrivileges, 1 CPU/128 MiB/32 tasks/90 seconds, 5-second stop timeout, own control-group kill fallback. It then stops/resets only that exact generated unit on exit. No persistent service, host remount, ancestor chmod/chown, global kill or unrelated process move. The sudo service setup/cleanup is the new privileged part for which the execution decision is requested. No paid service/purchase authorized.

The [original stdlib helper](../../tools/proofs/cgroup_teardown.py) validates Linux/nonroot/exact delegated v2 unit, holds safe directory FDs, creates only unpredictable owned job groups, sets/readbacks pids.max=8, places its waiting source-free child before allowing fork, creates a setsid descendant and an unrelated owned sibling. Four cases: normal, direct-child exit with surviving descendant, cancellation and timeout. Cleanup requires owned cgroup.kill plus recursive populated=0, direct-child reap and empty-directory removal. An unrelated sibling must survive until separately cleaned. Missing capabilities/control failures fail, never skip-pass. Unit-root kill-write authority is not required or used; only new job kill interfaces are probed.

## What was actually checked

Real efficient parallel authors: cgroup_proof_impl helper only, cgroup_proof_tests portable tests only; root workflow/contract/records; containment_contract_review independently reviewed actual files. Final exact [hashes and verdict](cgroup-teardown-preparation-review-2026-12-03.json): ACCEPTED_FOR_PREPARATION_ONLY. Independent 28 portable tests passed; root full foundation 216 passed, link/arithmetic/structure checks and diff whitespace checks pass. Existing mocked npm timeout JSON is a passing negative fixture.

Preserved red/correction evidence: first two regressions reproduced missing WorkingDirectory and leaked descriptors on second pipe failure; an additional positive read-only preflight case errored on unnecessary unit-root kill-write probe. Root corrected them and all 28 passed. Trigger safety test then failed against dispatch-only preparation until exact reserved-branch filter replaced it; all 28 passed again. Two preparation correction cycles, no kernel attempt. No actual systemd/cgroup/sudo commands or workflow run; reserved remote branch absence verified.

## Explicit limits and next result

Same-user trusted fixtures do NOT prove hostile-worker confinement, migration resistance, supervisor protection, filesystem/network isolation, key confidentiality, actual first-readability expiry/revocation or live DB authority. Runtime controls are prepared settings, not measured enforcement. External systemd fallback is declared, not proven controller-death recovery. All source/scanner/PDF/rights/retention/F3 holds remain. Existing skeleton.yml and security/image/source bindings are untouched; database pre-use failure stays failed, not excepted or bypassed by this source-free proof.

If approved, run only the reviewed snapshot once, inspect actual receipt/logs and independent kernel evidence, preserve failure/not-run status honestly. If blocked or unsafe, stop and record exact gaps; no global machine changes or silent second experiment. If not approved, keep this preparation unrun and select unaffected authorized work.

Why this launch method: [GitHub manual dispatch documentation](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow) requires a new dispatch workflow on the default branch; the [exact branch filter](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow) avoids merging held code merely to register a test. Cgroup mechanics/delegation references are in the contract, not legal/runtime clearance.

Final preparation checks: bash -n on the extracted workflow shell passed without execution. Final foundation 216 passed; artifact/link/arithmetic/structure and whitespace checks passed. No worker/product source changed from the prior accepted snapshot; only the standalone preparation and records are new. Final run decision remains pending.

## Outcome — 3 December 2026

U40/AUTH-024 approved the proposed exact snapshot 21a5329. It ran once successfully as 47076023115; [actual independent kernel review](cgroup-teardown-kernel-review-2026-12-03.json). Earlier pending/preparation text is preserved as historical proposal, not current instruction to seek the same approval again. Run allowance consumed; no rerun or broader phase acceptance.
