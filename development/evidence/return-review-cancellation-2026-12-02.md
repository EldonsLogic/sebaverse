# DEV-010 — Return review and callback cancellation repair

2 December 2026 · R040/R041/R046 · RISK-F3-004 · continuing AUTH-004 synthetic scope. Threat: cancelled or otherwise unwound transfer can leave an owned resource without teardown obligation, or uncertain withdrawal commit without reconciliation hold. Current exposure remains authored synthetic tests; no actual learner incident observed. Budget: one small repair, at most two correction cycles; first source patch passed. Zero dependencies, scanner assets or spending.

## Incoming state independently verified

Local main and origin/main matched eaf7a8805d7a502229587dc4d89c869ebc34a301, clean. GitHub confirmed PR18 merge 26b2311294a3fa747405ef7e2736e88bfc6eeaed and PR19 merge eaf7a88; all six PR19 push/PR checks SUCCESS on head cc8b1de70cbe7226027a1dcc72b44a46b852deb7. Open PR list empty at inspection. Existing CURRENT/ACTIVE were stale; updated, historical evidence preserved. [C2](../../sources/agent-return-handoff-2026-12-02.txt) is the supplied agent report, not proof or native execution authority.

Actual parallel efficient gpt-6.1-sol medium reviewers inspected source, not merely old pro receipts. handoff_authority_review matched six authority source/test/contract hashes and ran 93 tests; handoff_scanner_review matched four controller hashes and ran 212 composition tests. Bounded ordinary-exception seams accepted. Actual source-descriptor/peer authentication, caller timing/registry composition, durable replay, live DB authority and OS isolation remain unqualified. Calling PDFium qualified in C2 does not resolve asset gates. YARA/rules are not automatically equivalent antivirus coverage or approved rights. No scanner packaging restarted.

## Reproduction and repair

Authority reviewer reproduced asyncio.CancelledError escaping the transfer callback after claim burn with invalidated=False and teardown_pending=False. Existing catch Exception misses BaseException. The same callback pattern exists at authority_check and invalidate.commit_check. Written prior contracts did not establish cancellation safety.

Test author handoff_authority_review owned only new test_release_gate_cancellation.py: 24 old-source failures (exit1) before root source edits, then24 passes (exit0) with assertions unchanged. Four exception forms (CancelledError, custom BaseException, KeyboardInterrupt, SystemExit) cover scanner/parser authority and transfer plus active/inactive commit. Tests preserve exact exception object, prevent transfer after authority cancellation, assert appropriate teardown, reconciliation hold and no dispatch reuse. Original source frozen in main eaf7a88 remains historical.

Root changes only three callback finally blocks in release_gate.py. Authority failure fences first; uncertain transfer always marks invalidated and teardown pending even before an active-stage record exists; commit failure sets global reconciliation and invalidates matching dispatches. BaseException propagates unchanged after bookkeeping, while normal Exception/false return retain fixed ReleaseGateError outcomes. No OS resource is actually torn down by a flag. No claim against SIGKILL, interpreter crash or arbitrary asynchronous interruption between statements. Explicit amendment appended to release-gate-contract.md; old review/security bindings not re-dated/rebound.

## Actual verification before source commit

- Root combined cancellation/authority/provisioner/controller: 165 passed.
- Test author cancellation 24 passed, combined authority/provisioner 117 passed.
- Independent handoff_scanner_review five relevant suites 236 passed, plus four additional BaseExceptionGroup/zero-match probes passed, exact exception identity preserved and partial transfer teardown required. [Exact reviewed source/contract/test hashes](release-cancellation-review-2026-12-02.json). Reviewer made no edits.
- make backend-check: 1171 passed, 14 existing Linux-only Darwin skips, 1 PostgreSQL deselected; Django zero issues.
- make foundation-check: 188 passed; artifact/link/arithmetic/structure checks pass. Mocked npm timeout JSON is the existing passing negative fixture, not an actual npm audit failure.
- git diff --check clean. Hosted proof still pending at this source checkpoint. No real scanner/PDFium, OS IPC/cgroup, full F3 exit or real data test run locally.

Next: verify hosted exact-source Linux checks after publication, then bounded Linux descriptor handoff plan before implementation. Preserve all remaining phase and native gates.

## Actual hosted outcome — source 918a2f0

PR20 run [46929469056](https://github.com/EldonsLogic/sebaverse/actions/runs/46929469056) ran exact source 918a2f006a9144c640951c24a06425307793ce5a. Linux backend 1185 passed,1 PostgreSQL deselected, zero skips; build/API boundaries passed. Foundation46929468985 and dependency 46929469122 checks SUCCESS. Skeleton overall FAILURE at unchanged native/image pre-use policy; PostgreSQL and later runtime/browser/phase checks did not run. Do not call this a successful full Linux/phase run.

[Unmodified failure result and bounded receipt](release-cancellation-ci-2026-12-02/receipt.json) preserve the exact failed policy/hash. Five blocking matches: CVE-2026-120666 Unknown on libcrypto3/libssl3 3.5.9-r0 (reported fix 3.5.10-r0); CVE-2026-140044 High on busybox/busybox-binsh/ssl_client 1.37.0-r31 (reported fix 1.37.0-r32). This scanner report is evidence, not independent advisory/package qualification. No exception covers Unknown findings, and the latter packages are outside AUTH-022's listed unused-feature High scope. No re-date, rebind, threshold change, image acquisition or rerun attempted.

Cancellation source acceptance remains independently bounded; entire PR/runtime gate remains held. Preserve PR20 as draft. Next work must distinguish stdlib Linux descriptor proof from database/native qualification, and prepare a scoped exact-runtime recovery decision without weakening the unchanged gate or reusing a prior allowance for new packages. A fixed version reported by a scanner is not proof of an available qualified supplier image.
