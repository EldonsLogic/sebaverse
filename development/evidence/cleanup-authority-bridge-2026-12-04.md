# DEV-010 explicit cleanup authority bridge

4 December 2026. R040/R046, RISK-F3-004, existing AUTH-004 synthetic scope. Threat: cleanup can change upload generation/status outside the same gate that orders authored capture. Exposure: synthetic actors/files only. Budget: one small bridge/seam, at most two correction cycles, independent preparation/runtime review and normal existing pre-use PostgreSQL CI. No dependency/schema/native asset/privilege/security policy or management command activation.

Baseline `0362ea3` and PR #29 records head six checks verified; inherited witness source independently reviewed against seven hashes and actual code, focused 193 tests passed, no new DB/native run. Prior timed witness runtime acceptance remains source `a920153`, run `47341919974`, 74 cases, not a new claim by root.

Design: explicit SyntheticAuthorityBridge.run_cleanup_batch(store, limit=25), guarded against caller transactions and same-thread reentry. Existing cleanup.run_batch/_process_target accepts a keyword-only internal preparation callback seam; omitted retains exact legacy route. Bridge callback validates UUID and uses existing selective object_id invalidation around durable DB transaction calling unchanged _prepare_target, success witnessed after outer commit. Even a no-op/stale lease/integrity outcome conservatively invalidates that object's registrations after committed check; retain exact outcome tuple. Gate → quota → upload → learner → intent order, no intent lock retained before gate acquisition. Lease checks, file purge/recovery and settlement remain outside gate; do not decorate the nested private callback. No reverse cleanup→bridge import.

Acceptance: preserve 74 previous PGcases, add five groups covering capture-first ordering, cleanup-first ordering, out-of-gate purge/unrelated release, rolled-back mutation with reconciliation fencing, and lease loss while waiting. Require bounded separate-connection choreography and assertions on exact gate state plus database/files/quota. Preserve canonical consent/regrant cleanup selection and legacy default command behavior. Portable entry/seam/redaction and isolated import checks supplement actualDB tests.

Unsupported: direct legacy cleanup/management command path, directcanonical/ORM/SQL, broker process mutation paths, other gates/processes/hosts. Explicit authored same-process capture only; broker staging, actual native descriptor first-readability, transfer-time expiry, supervisor authentication and physical teardown remain unqualified. F3/real uploads/native scanner/PDF and production retention/scheduling remain held.

## Local preparation results

Implementation/source review found no blocker. Source author ran 207 existing focused tests successfully. New test author added five PostgreSQL groups; wrapper now requires 79 cases, preserving all previous 74 labels and the 60-second probe timeout. New portable bridge suite: 53 passed. Root full local backend: 1309 passed, 56 skipped, one deselected; system check passed. Foundation, document validation and arithmetic checks passed with 301 tool tests. Actual PostgreSQL is not run. Final independent source/test review is pending; zero correction cycles used so far.

## 5 December resume verification

The prior test author hit a usage limit after writing tests and running portable checks, before final review. All saved files were preserved. New independent source/test and race reviewers inspected the actual dirty snapshot; root repeated backend checks (1309 passed, 56 skipped, one deselected; system check passed) and foundation checks (301 passed, document validation and arithmetic included). The emitted npm-timeout failure JSON is an expected negative-test fixture, not a live audit failure. Actual new PostgreSQL remains not run. Generated VALIDATION.md date changed to 5 December; no implementation change from the saved snapshot.

## Actual runtime, 5 December

Exact published source `65e61997ac2713be97643250ead7e8699e3fe385` passed push skeleton run `47510325631` and PR #30 skeleton `47510353267`; all six push/PR checks green. Actual PostgreSQL wrapper: 1 passed in 28.72 seconds, enforcing all 79 ingestion cases and the exact five new labels. CI backend1365 passed, one deselected; foundation 301 passed. Fresh security pre-use passed before database execution, no temporary exception; image3 Medium, system-native26 Medium/1 Negligible, core1 Medium, no blocking findings. Teardown receipt passed with empty errors.

Artifact 15928367493 ZIP SHA-256 `a9aa578b03dcb7f110b60c5e621c2ac1dce116e69da0dca7ca0551474ab6024f` downloaded; compact seven receipts in cleanup-authority-bridge-47510325631. Final independent evidence review is recorded separately. All seven preparation source/test/contract hashes remain unchanged; later edits are documentation/evidence only. Forty-four pre-existing remote branch heads, including consumed experiment refs, were compared unchanged. No correction cycle used.
