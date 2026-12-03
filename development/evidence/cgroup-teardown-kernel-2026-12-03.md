# DEV-010 — Actual owned-subtree kernel teardown result

3 December 2026 · R040/R046 · AUTH-024/U40 · RISK-F3-004. The founder's “continue” directly answered the exact reviewed one-off PR22 run question. Root recorded the contextual approval before activation, verified all 4 approved git-show hashes and absence of trigger branch, then pushed only 21a532977b6a1347e5e9d3474adfda53c6fc27c3 once to codex/cgroup-proof-authorized-20261202. Approval record 64cf35f was separately published; no reviewed helper/workflow change. Preparation records in the old run tree remain historical pending-status evidence, not current approval status.

## Actual result

[Run 47076023115](https://github.com/EldonsLogic/sebaverse/actions/runs/47076023115) SUCCESS, push exact approved source 21a5329, attempt 1; independent reviewer checked live metadata/history and exactly one workflow run, no rerun. [Original receipt/metadata/excerpt](cgroup-teardown-kernel-review-2026-12-03.json) and hashes retained; full raw log in ignored work/cgroup-proof-47076023115.log and hosted CI.

All four real cases normal, direct_exit, cancellation and timeout reported verified membership, recursive cgroup.events populated=0, direct-child reap, owned-directory removal and unaffected sibling. Final sibling cleanup also passed. Code review ties these flags to actual writes/readback/waits, not synthetic result substitution. The authored grandchild performs setsid and survives its direct parent's exit in the direct_exit case. Actual fixture ran only after verified placement.

Environment receipt: kernel 7.0.0-1020-azure, systemd 255, expected system.slice/sebaverse-cgroup-proof-47076023115-1.service/supervisor. Source hash 2d0f1dcada572c09775832a780ed2867d4d629304d0e943396c75e11ea12dbc7 matches preparation. Log: service Finished success, main exit 0, CPU 70 ms, memory peak 3.2 MB/swap 0 B. These counters describe one authored fixture, not production economics/performance. Resource bounds were requested in exact reviewed workflow; do not infer adversarial limit/failure testing from a small successful run.

Independent actual reviewer containment_contract_review (gpt-6.1-sol medium) freshly downloaded live GitHub data/receipt and accepted ACCEPTED_FOR_BOUNDED_AUTHORED_CGROUP_TEARDOWN_MECHANICS_ONLY. It performed no launch, source edit or rerun. Root owns integration/records. Helper/test/workflow code remains unchanged.

## Bounds and next step

This proves owned cgroup recursive teardown mechanics for trusted same-UID fixtures, including setsid descendants; it does NOT establish hostile-worker confinement, migration resistance, supervisor access denial, complete filesystem/network isolation, confidential keys, actual source-readability expiry/revocation or live DB authority. External systemd fallback is declared but supervisor-death recovery not tested. Source-channel/cgroup composition and restricted worker identity remain separate prerequisites. No native scanner/PDF/DB or real data was used; no F3 gate passed and no new merges/waivers/pins/security bindings or packages introduced. Existing database-image hold remains separate and unchanged.

AUTH-024's one run is consumed. Do not push another commit to trigger ref, forcepush, rerun or silently change fixture/limits. Preserve reserved ref at 21a5329 as evidence. Next bounded work can prepare the restricted worker-identity/containment and source-release composition contract; any materially new privileged run needs applicable authority.

Closing checks: local full foundation 216 passed (including 28 portable proof checks); document/link/arithmetic/structure checks and diff whitespace passed. Mocked npm timeout output is the existing successful negative fixture. Companion standard run 47076022655 independently remains FAILURE at native/image pre-use on 5 matches; this does not invalidate the separate authored kernel mechanics result or authorize database use. No code/test/workflow changes after 21a5329.
