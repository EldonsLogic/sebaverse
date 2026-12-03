# Cross-agent work log

This log records milestones, not a transcript. CURRENT-STATE.md is the short current entry; ACTIVE-HANDOFF.md contains exact restart details; evidence files and Git retain historical test/review records.

- 26 November 2026 — Recovery audit found the current-state file stale after AUTH-017, External design reference review and demo/Node work. U29 makes proactive durable handover first priority. Recorded all pending source, actual prior results, changes invalidating browser evidence, missing final review, local-only artifacts and exact next operations. No phase/runtime status was advanced.

- 26 November 2026 — Pushed recovery checkpoint `3b0f801`. Reconciled only the reviewed Node/demo-script live dependency hashes; final foundation179 and full dependency/import/render smoke passed. User requested wrap at 1% weekly limit. Stopped new work; final demo/browser verification and independent acceptance remain pending. Main not advanced.

- 26 November 2026 — Claude session resumed from pushed recovery checkpoint `a637951` (verified equal to origin, clean). Started final demo verification and independent acceptance per ACTIVE-HANDOFF.md.

- 26 November 2026 — Final demo verification on unchanged source: foundation179, dependencies, model 9/9, typecheck/build, isolation, bundle report and strict browser 29/29 all pass; guard refuses overrides. Independent review: ACCEPTED WITH NOTES (no blockers, three should-fix items on equation direction and feedback clarity). Main not advanced; founder to choose correction round or PR.

- 26 November 2026 — Demo correction round 1 (founder: fix first): right-to-left equations and bars, text outcome in focused heading, chosen answer shown, wording consistency; new model test. Model 10/10, typecheck/build/isolation, bundle 76,061, strict browser 29/29; independent re-review ACCEPTED WITH NOTES, no blockers. Main not advanced; founder to choose PR or final correction round.

- 26 November 2026 — Opened PR 5 (recovery branch → main) with verification, review verdict and known issues. Not merged. Vercel `sebaverse-sqcg` and `skeleton` already failed on main before this PR.

- 26 November 2026 — Traced main's failing `skeleton` CI to the AUTH-014 hold. One read-only supplier check: postgres:17-alpine rebuilt but amd64 still has OpenSSL 3.5.9-r0, so the hold stays. No other eligible work within current authority.

- 26 November 2026 — PR 5 merged into main (`6257945`) on founder approval: local teaching demo, Node 24.22.3 pin, External design reference reference review and handover records. Post-merge records on `claude/post-merge-records-2026-11-26`.

- 26 November 2026 — Demo correction round 2 (final under AUTH-017): screen-reader pause after outcome, font tokens, outcome-aware side panel. Model 10/10, typecheck/build/isolation, bundle 76,138, strict browser 29/29; independent re-review ACCEPTED WITH NOTES.
- 26 November 2026 — Founder approved merging PR 7 (demo correction round 2) into main.
- 26 November 2026 — Antigravity verified clean `main` at `c51f84b`, confirmed no eligible implementation work under current authority, reconciled `CURRENT-STATE.md`, and recorded `development/evidence/post-pr7-options-2026-11-26.md` for founder decision.
- 26 November 2026 — Founder selected Option A ("go with the recommended") on `post-pr7-options-2026-11-26.md` and approved merging PR 8 into `main` (merge commit, no force); development paused pending AUTH-014 supplier update or new founder authorization.
- 26 November 2026 — Founder authorized Option B (`U30`/`AUTH-018`: bounded DB-free DEV-012 retrieval and citation preflight). Antigravity implemented `backend/modules/retrieval/preflight.py`, 28 negative/positive tests, and synthetic eval harness; after correction round 1, independent review verdict is ACCEPTED WITH NOTES (28/28 retrieval, 745/745 DB-free backend, 179/179 foundation, dependency check PASS). Founder approved merging PR 9 into `main` (merge commit, no force).
- 26 November 2026 — Founder authorized Option #1 (`U31`/`AUTH-019`: bounded DB-free DEV-014 deterministic grading and replayable learning-evidence ledger). Antigravity implemented `backend/modules/assessment/grader.py`, `backend/modules/learning/ledger.py`, and 18 negative/positive tests; after correction round 1, independent review verdict is ACCEPTED WITH NOTES (18/18 learning-ledger, 763/763 DB-free backend, 179/179 foundation, dependency check PASS). Founder approved merging PR 10 into `main` (merge commit, no force) and continuing with bounded DEV-013 tutoring state machine (`AUTH-020`).
- 26 November 2026 — Founder authorized Option #2 (`U32`/`AUTH-020`: bounded DB-free DEV-013 deterministic tutoring state machine). Antigravity implemented `backend/modules/tutoring/state_machine.py` wired into access, retrieval, grading, and learning-ledger modules plus 7 test suites; after correction round 1 resolving all 4 initial blockers, independent review verdict is ACCEPTED WITH NOTES (7/7 tutoring, 770/770 DB-free backend, 179/179 foundation, dependency check PASS). Founder approved merging PR 11 into `main` (merge commit, no force).
- 26 November 2026 — Founder authorized Option 1 (`U33`/`AUTH-021`: bounded DB-free DEV-015/016 parent progress summary and privacy/redaction/deletion-tombstone slice). Antigravity implemented `backend/modules/learning/parent_summary.py`, `backend/modules/operations/privacy.py`, and 18 tests; after correction round 1 resolving both initial blockers and all 4 should-fix items, independent review verdict is ACCEPTED WITH NOTES (18/18 parent-privacy, 788/788 DB-free backend, 179/179 foundation, dependency check PASS). Founder approved merging PR 12 into `main` (merge commit, no force).
- 26 November 2026 — Founder authorized `U34`/`AUTH-022` aligning `synthetic-ci` pre-use policy with QUALITY-BAR §2 (keeping strict `standard` gate unchanged). PR 13 (`93bd359`) passed ALL 7/7 hosted CI checks including `Local skeleton phase checks` (run `45864202204` + round-1 rerun) and DEV-010's 37 PostgreSQL integration cases; 184/184 foundation tests PASS; independent review verdict is ACCEPTED WITH NOTES (0 blockers, 0 should-fix). Founder approved merging PR 13 into `main` (merge commit, no force) and stopping work cleanly for the day.

- 29 November 2026 — Codex verified main equals fetched origin at `4087f0c`, reconciled stale handover after Antigravity PR 13, launched the accepted loopback demo (HTTP 200), and recorded learner-visible delivery milestones. Independent blocker audit identified worker-authority ADR disposition as the smallest next design unit; added a proposed, inactive ADR-014 appendix. No application/gate/security-policy edits or fresh product acceptance. Checks and proposal review pending.

- 29 November 2026 — Fresh foundation 184/184 and DB-free backend 788 passed (1 PostgreSQL deselected), Django clean. Independent documentation review accepted inactive ADR proposal with two corrected notes. Existing demo responds locally; no new runtime, phase or UI acceptance. Evidence: `evidence/resume-2026-11-29.md`.

- 29 November 2026 — U35 standing efficient parallel-agent rule saved without rewriting U22. Three actual subagents reviewed the authority design, authored an isolated deadline helper and independently authored its tests. Corrected the key-bearing fixture/native process boundary in ADR-014; architecture-only disposition adopted, runtime disabled. Focused/independent 39 pass; ingestion 375; backend 827 with 1 PostgreSQL deselected, Django clean. Supplier metadata still lacks the target OpenSSL fix; no image executed. Independent source review accepted without blockers. Closing foundation checks/checkpoint follow; no F3 transition.

- 29 November 2026 — Closing foundation 184/184 and artifact/arithmetic/structure checks passed, diff clean. No dependency or security bindings changed. Reviewed deadline code/tests unchanged; preparing verified branch push.

- 29 November 2026 — Reconciled saved worker-deadline development branch with public-reference cleanup and owned engine architecture. Shared handover conflicts resolved without changing product source; U35/U36 retained. Merge checks pending.

- 29 November 2026 — Integration merge c99294b preserved both reviewed deadline work and public-reference cleanup; foundation 184 passed. Keyless extraction contract independently accepted after clarifying callback snapshot order, bounded elapsed-clock arithmetic and unconditional teardown. Three disjoint gpt-6.2-sol medium agents now implement, independently test and review the fake-only seam; no active upload/native integration.

- 29 November 2026 — Three efficient agents delivered/reviewed the isolated keyless extraction seam. Focused55 and signed64 passed; root ingestion430, backend882 (1 PostgreSQL deselected), Django clean and foundation 184 PASS. Native extraction/transport/scanner remain disabled. Final independent review receipt and verified push follow; no phase transition.

- 29 November 2026 — Independent keyless review accepted the exact hashes after 149 regression tests and eight additional probes. All owners released source; root prepares closing validation and branch push. No native/public runtime or phase gate changed.

- 29 November 2026 — Started the independently accepted trusted-parent preflight plus SKP1 keyless authored transport contract at 7b267ff. Three efficient agents own implementation/tests/review separately. Fixed fake subprocess only; no existing guard changes, native activation or source-release authority. Results pending.

- 29 November 2026 — Trusted parent verification → keyless SKP1 → guarded authored child → result validation completed in fake-only scope. Focused71, independent322+16 probes, root ingestion 501/backend953 (1 PostgreSQL deselected)/foundation 184 all pass, Django clean. No source changes after review. Prior7b hosted workflows green; current additions await hosted run. Supplier advisory fetch stalled and exact process stopped, no new fix claim. Preparing verified checkpoint.

- 29 November 2026 — Prepared and independently assessed a founder choice for a distinct connected local teaching alpha. Actual backend and UI reviewers identified reusable command flow and safety/test boundaries; no alpha code or exception activated. AUTH-017 and existing offline authorizations do not cover connected HTTP/UI work. Plan: evidence/connected-alpha-decision-2026-11-29.md.

- 29 November 2026 — Founder approved connected alpha Option A, recorded U37/AUTH-023 before implementation. Isolated branch starts at a34d56c. Existing default app/demo and phase/security gates retained. Three disjoint efficient-agent streams for server, interface and independent review/testing.

- 30 November 2026 — Recovered unfinished alpha after three usage-limit stops; pushed825752f WIP before testing. API fixture initially11 failures (cookie-age override), corrected to15 pass without relaxing checks. Independently accepted final connected alpha after two UI corrections (atomic expression, heading focus): browser34, backend968 with1 PostgreSQL deselected, foundation 184, original demo29; root inspected phone/tablet/desktop. Source/default routes remain isolated, no model/upload/DB or phase advancement. Evidence and exact hashes in connected-alpha review, final documentation checkpoint follows.

30 November 2026 — Integrated reviewed green PR 14/15 into main ae568ac, no runtime/phase gate changed. Isolated sealed-source passed Darwin negatives/compatibility; 14 Linux positives skipped and explicitly pending hosted proof. Corrected F3 command availability/blockers without changing results/thresholds; logged unconfirmed manifest staging risk. Next publish pending-proof checkpoint and inspect actual Linux execution.

- 30 November 2026 — Actual Linux CI 46424436102 on 7fb15b0 passed 993 backend/1 PG deselected/no skips; fresh independent gpt-6.1-sol verifier accepted scoped sealed-source property after original reviewer usage stop. Source unchanged; final proof/continuity recorded. Two parallel read-only planners prepared manifest rollback/settlement plan, no reproduction/fix claimed. Full phases and scanner holds remain.

- 30 November 2026 — Started manifest settlement under reviewed contract/continuing synthetic DEV-010 scope. Disjoint broker, storage/cleanup and independent-review agents; root actual rollback/migration/legacy tests. No source/results accepted or runtime activation.

- 30 November 2026 — Manifest implementation and updated real rollback/concurrency/migration/legacy probes ready for hosted verification. Local targeted51 and full backend 1006 pass, 14 existing Linux skips/1 PG deselected; migration consistency clean. No actual PostgreSQL result yet. First source checkpoint is explicitly pending proof.

- 30 November 2026 — Manifest settlement source 555d1a9 independently accepted after actual hosted runtime 46481625055: pre-use pass, Linux 1020/no skips and PostgreSQL 45 ingestion cases/teardown pass. Conservative reservation, rollback/cleanup/quota/migration/legacy invariants verified; no source repair after initial hosted snapshot. RISK-F3-006 bounded code window addressed, broader runtime/phase holds retained. Final receipts/checkpoint follow.

## 30 November 2026 — Proactive scanner alternative, U38

Founder directed finding an alternative. Root and one real independent research agent compared stable distribution packages, official static installers and managed/private alternatives. Recommended first static assessment: stable Fedora 45 ClamAV, exact signed metadata required because web versions disagree. Evidence records licensing, cost and qualification unknowns. No binaries/definitions installed or executed; no scanner/security/phase clearance. Manifest checkpoint 7877341 and PR #17 verified on remote before this scope change.

## 1 December 2026 — Fedora static authenticity checkpoint

Verified main ClamAV RPM signature against official Fedora45 fingerprint, authenticated header/payload hash, header/payload tamper negatives. Real parallel trust/helper and advisory research agents used; root reviewed helper/invoked existing gpgv. Fresh repository still lists OpenSSL3 3.5.9, so no scanner clearance. Evidence distinguishes main package authenticity from unresolved full runtime safety. PR17 merged bc5ab700 after all six final hosted checks passed. No new learner-visible capability this checkpoint.

## 1 December 2026 — U39 and exact native boundary

Founder reaffirmed open-source-only, compatible commercial rights and no-spend rule; recorded U39 and root instruction, excluded paid/proprietary fallbacks. Root authenticated library RPM and captured actual nonexecuted ELF imports; source/build mapping remains incomplete. Fedora default strips restricted UnRAR, exact bundled license closure still open. One real reviewer supplied prerequisite/licensing checklist; source mapping agent failed and no work attributed to it. All five advisory findings remain unresolved; no runtime or learner-visible capability enabled.

## 1 December 2026 — Source/rights disposition and authored scanner inputs

Closed bounded source/rights inspection as HOLD; patch receipts retained, source download incomplete, no licensing/security clearance invented. Parallel license_closure and scanner_review_checkpoint completed real read-only reviews. Fixture agent implemented only original stdlib in-memory bundle/test files; independent review passed four tests and PDF reference checks. No vendor assets executed, real inputs, network submission, paid tool or spending. Native scanner still disabled; test readiness improves, learner-visible uploads not enabled.

## 1 December 2026 — Transfer to another coding agent

Founder requested cross-agent continuation and later Codex return. Verified clean 42ff82c and matching remote/PR18 head. Replaced accumulated stale NEXT-AGENT instructions with one current prompt, refreshed ACTIVE-HANDOFF and current checkpoint. Follow-up is records only; source/test acceptance unchanged, scanner HOLD preserved.

## 1 December 2026 — PR #18 verification and DEV-010 once-only release gate

Verified PR #18 (`codex/scanner-alternative-2026-11-30`, `0bc32ce`): exact SHA-256 hashes match `scanner-fixture-review-2026-12-01.json`, local foundation/fixture checks passed, and all 6/6 hosted GitHub checks passed; left PR #18 untouched pending explicit founder merge approval. Branched `agent/release-gate-2026-12-01` from `0bc32ce` and completed bounded DEV-010 / `RISK-F3-004` once-only stage claim and release/invalidation gate (`workers/parser/release_gate.py`, `backend/tests/ingestion/test_release_gate.py`, `workers/parser/release-gate-contract.md`) using real parallel agents with disjoint ownership (U35) and zero new dependencies/spend (U39). Independent `pro` review (`development/evidence/release-gate-review-2026-12-01.md`) returned `ACCEPTED_FOR_BOUNDED_RELEASE_GATE_SEAM_ONLY` with zero blocking findings. Local checks passed: 68 focused release-gate cases, 607 ingestion (14 Darwin Linux-only skips), 1074 backend (14 skipped, 1 PostgreSQL deselected, Django 0 issues), 188 foundation tests, artifact/economics/diff checks clean. Scanner remains HOLD; no OS descriptor passing, native execution, broker wiring, or F3 phase pass claimed.

## 1 December 2026 — DEV-010 per-dispatch key provisioner and peer/registry binding

Verified all 3 GitHub Actions Linux CI workflows passed on `agent/release-gate-2026-12-01` (`bb6afca`). Branched `agent/dispatch-provisioner-2026-12-01` from `bb6afca` and completed bounded DEV-010 / `RISK-F3-004` per-dispatch key provisioner and peer/registry binding seam (`workers/parser/dispatch_provisioner.py`, `backend/tests/ingestion/test_dispatch_provisioner.py`, `workers/parser/dispatch-provisioner-contract.md`) using real parallel agents with disjoint ownership (U35) and zero new dependencies/spend (U39). Independent `pro` review (`development/evidence/dispatch-provisioner-review-2026-12-01.md`) returned `ACCEPTED_FOR_BOUNDED_PROVISIONER_SEAM_ONLY` with zero blocking findings. Local checks passed: 25 focused provisioner tests, 632 ingestion (14 Darwin Linux-only skips), 1099 backend (14 skipped, 1 PostgreSQL deselected, Django 0 issues), 188 foundation tests, artifact/economics/diff checks clean. Scanner remains HOLD; no OS IPC/mTLS, native execution, broker wiring, or F3 phase pass claimed.

## 1 December 2026 — DEV-010 trusted scanner controller attestation seam

Verified all 3 GitHub Actions Linux CI workflows passed on `agent/dispatch-provisioner-2026-12-01` (`1e7ad0b`). Branched `agent/scanner-controller-2026-12-01` from `1e7ad0b` and completed bounded DEV-010 / `RISK-F3-004` trusted scanner controller attestation seam (`workers/parser/scanner_controller.py`, `backend/tests/ingestion/test_scanner_controller.py`, `workers/parser/scanner-controller-contract.md`) using real parallel agents with disjoint ownership (U35) and zero new dependencies/spend (U39). Independent `pro` review (`development/evidence/scanner-controller-review-2026-12-01.md`) returned `ACCEPTED_FOR_BOUNDED_SCANNER_CONTROLLER_SEAM_ONLY` with zero blocking findings. Local checks passed: 48 focused tests (including end-to-end pure-stdlib composition across `DispatchProvisioner`, `ReleaseGate`, `ScannerController`, and `launcher_preflight`), 680 ingestion (14 Darwin Linux-only skips), 1147 backend (14 skipped, 1 PostgreSQL deselected, Django 0 issues), 188 foundation tests, artifact/economics/diff checks clean. Scanner remains HOLD; no real scanner execution, OS isolation/IPC, broker wiring, or F3 phase pass claimed.

## 2 December 2026 — Verified incoming changes and cancellation repair

Main eaf7a88/PR18+19 merges and six PR19 checks verified. Actual parallel authority/controller source reviews matched prior hashes and tests; reproduced callback BaseException gap before Linux IPC composition. New 24 regressions failed old source and passed root finally-based correction; independent 236 relevant checks plus 4 probes accepted bounded bookkeeping. Local backend 1171 pass/14 Linux skips/1 PG deselected, foundation 188 pass; no new deps or native activation. Hosted exact-source proof pending publication. Records corrected from stale incoming branch/PR state.

## 2 December 2026 — Exact-source Linux outcome and pre-use hold

Source918a2f0 Linux backend 1185 pass/1 PG deselected/no skips; foundation/dependency SUCCESS. Skeleton46929469056 stopped at unchanged pre-use with 2 Unknown OpenSSL and 3 unlisted High busybox-family matches. Database/later runtime/browser checks not run. Preserved unmodified failure receipt, PR20 draft and source/test acceptance limits. No finding waiver, rebind, threshold change, image acquisition or repeated run.

## 2 December 2026 — Direct-child source channel before Linux proof

Added original stdlib source channel and independent authored child/tests on stacked branch; credentials-ready handshake, strict ancillary cleanup, sealed-reader validation and once-only gate composition. Actual source/test authors disjoint, independent reviewer no blockers; Mac 33 focused pass/42 Linux skip, full backend 1204 pass/56 skip/1 PG deselected, foundation 188 pass. No kernel proof yet, no scanner/OS confinement or phase claim. Parent database security hold unchanged.

## 2 December 2026 — Linux direct-child source channel accepted

Source 1a85283/run 46932320252 actual Linux 1260 backend pass/1 PG deselected/no skips; independent live metadata/log and git-show hash check accepted bounded descriptor/credential seam. Aggregate coverage explicitly distinguished from per-case logs. Full job still failed unchanged pre-use: 5 findings; later DB/browser/phase skipped, no waiver or asset activation. Parent PR #20/stacked PR #21 draft/held. Source/test files unchanged after proof; next worker containment/live-authority contract remains.

## 3 December 2026 — Owned cgroup teardown preparation, no privileged run

Original stdlib helper/test/workflow prepared with actual independent gpt-6.1-sol medium authors/reviewer. 28 portable tests+foundation 216 pass after reproduced working-directory/pipe-allocation/least-privilege and launch-filter corrections. New workflow only exact reserved approval branch, absent at verification; no sudo/service/cgroup/kernel run, no founder approval invented. Decision note concrete for one bounded non-root fixture service on existing Ubuntu CI. Existing skeleton/review bindings/runtime holds unchanged; full hostile confinement unproven.

## 3 December 2026 — One approved real cgroup teardown experiment

Recorded contextual U40/AUTH-024 approval before root activation. Verified 4 hashes and absent trigger ref, pushed exact  21a5329 once. Actual 47076023115 SUCCESS/attempt 1 with 4 cases recursive emptiness/direct reap/removal/sibling control, no rerun. Independent live metadata/receipt review accepted bounded authored same-UID mechanics only; no full isolation/F3/asset claim. Reservedref preserved, allowance consumed, code unchanged; final records next.

## 3 December 2026 — restricted worker design checkpoint

Root opened codex/worker-identity-preparation-2026-12-03 from verified 7f17981. Read-only gpt-6.1-sol medium agents identity_cleanup_design and identity_contract_review assessed disjoint lifecycle and identity/source questions. Observed upstream v255 pruning invalidates RemainAfterExit retention assumption; proposed active parent-slice observation remains untested. Contract records trusted MainPID/process binding, distinct identities, original channel/seals, negative controls and run boundaries. No code/runtime/phase pass claimed. AUTH-024 consumed and reserved ref verified unchanged. No learner-visible feature changed in this unit.

Final contract review accepted design checkpoint only, adding protected staging ancestors and bounded partial-start/handoff cleanup requirements. `make foundation-check` exited 0: economics, document and foundation validators pass, 216 tests pass. Kernel/product execution not run. Final handoff wording changed after first checks; repeat closing checks before commit.

## 3 December 2026 — restricted worker experiment preparation

Root integrated original nonroot controller/child from worker_identity_impl (gpt-6.2-sol high), 32 portable negatives from worker_identity_tests (gpt-6.1-sol medium), separate exact-trigger workflow, and independent worker_identity_review (gpt-6.1-sol high). Two correction cycles resolved workflow uncertain ownership and source cancellation/inherited-FD/control checks. Final independent source acceptance is preparation only; root foundation248 tests pass, shell/compile/diff checks pass. Source hashes in restricted-worker-preparation-review JSON. No Linux/privileged run occurred; new reserved ref must remain absent until a fresh concrete decision recorded. All writers released; continuity records updated. Existing DB/phase holds unchanged and no learner-visible feature activated.

Published and remote-verified source `6fc338ba1eeac3e07d21fdab54ff6ec5356fcdec`; draft PR23 created/verified. New reserved trigger absent and old consumed ref unchanged. Final foundation248 pass and exact four hashes rechecked before publication. Automatic push foundation passed; other checks pending. Concrete one-run approval requested, not yet received.

## 3 December 2026 — PR #23 CI audit and connected local alpha doc verification

Opened continuation branch `antigravity/ci-audit-and-alpha-verify-2026-12-03` from verified handover commit `5eb38588afe51a453c4563737d77a311f058303e` without modifying `codex/worker-identity-preparation-2026-12-03` or PR #23's reviewed source (`6fc338ba1eeac3e07d21fdab54ff6ec5356fcdec`). Audited completed PR #23 CI without reruns: `Foundation checks` (`47092806414`, `47092818324`) and `Dependency readiness` (`47092805929`, `47092818164`) passed; `Local skeleton phase checks` (`47092805799`, `47092818315`) failed solely on the unchanged 5-match database pre-use hold (`Enforce native/image pre-use policy`), with zero new regressions. Verified `codex/worker-proof-authorized-20261203` absent, `codex/cgroup-proof-authorized-20261202` unchanged at `21a532977b6a1347e5e9d3474adfda53c6fc27c3`, `main` at `eaf7a8805d7a502229587dc4d89c869ebc34a301`, and PRs #20–23 held/draft.

Verified the connected local teaching alpha (AUTH-023 / U37) using installed dependencies only: `make test-alpha` (15 passed), `make alpha-build` (built `web/alpha-dist/`), and live loopback `tools/run_teaching_alpha.py` + `tools/browser/alpha-smoke.mjs` (34/34 checks passed; server stopped cleanly and port 5175 verified free). An independent read-only doc audit (`Connected Alpha Doc Auditor`, Gemini 4 Flash) identified omissions in `development/CONNECTED-ALPHA.md`; updated `development/CONNECTED-ALPHA.md` with `make test-alpha`, `alpha-smoke.mjs` invocation/prerequisites/output, toolchain/port/secret prerequisites, and markdown links without altering frozen alpha code. Recorded evidence in `development/evidence/ci-audit-and-alpha-verify-2026-12-03.md`.

## 3 December 2026 — AUTH-025 restricted-worker Linux experiment (`47097980350`) — failed in workflow cleanup

Recorded explicit founder approval `U41` (`sources/restricted-worker-run-instruction.md`) and `AUTH-025` (`development/APPROVALS.md`) in commit `6465dec`, verified all four reviewed SHA-256 hashes of `6fc338ba1eeac3e07d21fdab54ff6ec5356fcdec` and absent `codex/worker-proof-authorized-20261203` (with consumed `codex/cgroup-proof-authorized-20261202` unchanged at `21a532977b6a1347e5e9d3474adfda53c6fc27c3`), and pushed exact `6fc338b` once.

Run `47097980350` (attempt 1, Ubuntu 24.04) finished in 32 s with conclusion **`failure`** (exit code 1 in Step 3), while Step 4 uploaded artifact `15715250825` (`receipt.json`, SHA-256 `884cbe4f3e6bfc1b4cbc1e2b9a25f1575ad4be0867252f1d39ffd09dfbaa0cf9`). Independent read-only review (`Independent Run 47097980350 Reviewer`) verified live metadata, artifact zip digest (`0509df6fe8528b41def10814798cf2860b92d8718ea1497866949fdadf2959ae`), and all 15 source/staged hashes, issuing verdict **`FAILED_WORKFLOW_CLEANUP_NOT_ACCEPTED`**. Inside the controller, `receipt.json` passed (`status: "passed", step: "complete"`, kernel `7.0.0-1018-aws`, `systemd 255`, 5 distinct DynamicUser UIDs, all 4 cases + sibling cleanup passed), but workflow `cleanup()` called `systemctl show` on `.slice` units without a `busctl GetUnit` guard, causing systemd 255 to implicitly load them with default `Description=Slice /<stem>` and exit 1 silently. Preserved evidence and bounded recovery proposal in `development/evidence/restricted-worker-kernel-2026-12-03.md` and `development/evidence/restricted-worker-kernel-review-2026-12-03.json`. AUTH-025 consumed; no rerun or automatic repair performed.

## 3 December 2026 — Restricted-worker workflow cleanup recovery prepared (awaits AUTH-026)

Opened `antigravity/worker-cleanup-recovery-2026-12-03` from `c20c772` (preserving PR #23 and both consumed trigger refs untouched). Root updated `.github/workflows/restricted-worker-proof.yml` `cleanup()` to guard `systemctl show` with `busctl GetUnit` (matching `Manager.absent()`), emit concise non-secret stderr reason codes, and target new absent reserved ref `codex/worker-proof-authorized-20261203-r2`; disjoint test worker (`Workflow Cleanup Test Author`) added 4 portable workflow-contract regression tests to `tools/tests/test_restricted_worker.py` (36/36 pass). `tools/proofs/restricted_worker.py` and `restricted_worker_child.py` remain byte-for-byte identical to `6fc338b`.

Fresh independent read-only review (`Independent Cleanup Recovery Reviewer`) accepted exact source commit `7693448de4dd5456699411c6cdf0911779dcac3a` for preparation only (`development/evidence/restricted-worker-recovery-review-2026-12-03.json`). Concrete one-run decision proposal recorded in `development/evidence/restricted-worker-recovery-run-decision-2026-12-03.md`; `codex/worker-proof-authorized-20261203-r2` remains absent pending explicit founder `U42`/`AUTH-026` approval.
