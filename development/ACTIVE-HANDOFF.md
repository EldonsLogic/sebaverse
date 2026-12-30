# Active tutoring handover, 28 December 2026

[Draft PR79](https://github.com/EldonsLogic/sebaverse/pull/79) at ef0ff09eb120d11974f062e82617fb25ff6e2d9f targets [draft PR78](https://github.com/EldonsLogic/sebaverse/pull/78) at 070c67d. Its base main was 84d25df. Use branch `codex/restore-answer-consistency-2026-12-28`. Check with `git status -sb` and `gh pr view 79`. Leave the private untracked .claude directory alone.

- DEV-013/014/017, synthetic only. Root owns restore, lesson listing, migration checks and integration. Separate workers handled UI and cache reporting. See [review](evidence/integrated-tutoring-2026-12-24/review-2026-12-28.md) and [offline verification](evidence/integrated-tutoring-2026-12-24/followup-2026-12-28.md).
- Local preview uses scripted help and 30-minute memory sessions. Authenticated recovery uses synthetic accounts in disposable PostgreSQL CI. Preserve occupied new tables during application rollback. Keep the updated operator reader for receipts marked with cache field provenance.
- Keep provider activation, real learners, uploads, deployment and phase approvals held. Never merge a PR without a specific founder decision. Earlier browser failures remain unexplained.

[Historical handovers through ef0ff09](https://github.com/EldonsLogic/sebaverse/blob/ef0ff09eb120d11974f062e82617fb25ff6e2d9f/development/ACTIVE-HANDOFF.md)

## CI outcome on ef0ff09

Four of six checks passed. Both [push 52368783520](https://github.com/EldonsLogic/sebaverse/actions/runs/52368783520) and [PR 52368797002](https://github.com/EldonsLogic/sebaverse/actions/runs/52368797002) passed 2,398 database-free tests with one skipped and four deselected. Both stopped at the security check before PostgreSQL startup. The four integration tests, including the new populated migration rehearsal, and later CI browser checks did not run.

Grype's database was built on 28 December. The Photon capture was from 23 December at 00:18:54 UTC, over 19 hours beyond the five-day limit at both checks. Each of the six report hashes matched the scanner execution record. Only Photon fell outside the allowed window. This establishes a freshness refusal. The remaining security checks are unresolved.

Keep this draft held. Verify fresh upstream provider timestamps before another authorized CI round. Preserve the existing freshness rule and require all four integration tests and both sets of recovery receipts before considering either draft for merge.

Only the closing handover and evidence changed locally after the tested commit. No second push.

## 29 December — Preflight
Draft heads remain PR79 ef0ff09 over PR78 070c67d. Local d266b18 adds records only. Root owns the data-only feed check and offline migration plan replay. One preflight to avoid wasting a run on stale upstream data or an unexpected reversal. No change to CI policy. Next inspect provider timestamps and replay Django's planner against the verified main graph.

The [verified metadata](evidence/integrated-tutoring-2026-12-24/preflight-2026-12-29.json) records 27 of 28 feeds within the five-day limit at 19:47 UTC. Photon still dates to 23 December. The 29 December build date alone is insufficient. Two temporary files were removed. Next compare the checksum in https://grype.anchore.io/databases/v6/latest.json with the recorded checksum. An unchanged digest means the same stale capture. If changed, verify the actual provider dates before CI. Keep the gate intact.

The test in backend/tests/teaching_alpha/test_migration_plan.py now exercises Django's planner with a disconnected executor. The graph moved from 33 to 36 nodes, back to 33 and forward again. An independent reviewer recommended the added wrong-node refusal. Root ran 517 alpha tests and 2,385 backend tests successfully. Four PostgreSQL tests were deselected, 14 tests skipped. No DDL, populated rollback or new CI result. PR79 remains on ef0ff09. Only records changed after local tests.
