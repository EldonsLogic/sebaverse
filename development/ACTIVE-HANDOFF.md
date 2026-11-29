# Active work unit — 29 November 2026

Branch `codex/resume-delivery-2026-11-29`, starting pushed checkpoint `5f48128143034e6442763f162d64b054a4f8da91`. U35 records standing parallel-agent work. Root owns docs/ADR/tasks/roster/source records; `authority_disposition` independently reviewed architecture only; `deadline_contract` owns only workers/parser/dispatch_deadline.py; `deadline_tests` owns only backend/tests/ingestion/test_dispatch_deadline.py. Last two use gpt-6.2-sol medium. At most four concurrent including root. No worker may commit/push shared work.

Bounded DEV-010 unit (R039/R040/R041/R046): adopt architecture-only disposition with keyless native-process boundary; implement and test an isolated issuance-fixed deadline contract. This contract is NOT imported into production and grants no source release or runtime authority. Threat: delayed/replayed work outliving consent; current exposure authored test clocks only. Budget: one implementation pass and at most two correction cycles, plus independent review. Acceptance: immutable issuance cutoff <=120 seconds, earliest authority cutoff, strict deadline equality rejection, monotonic exhaustion/rollback rejection, bounded invalid inputs/errors; existing application behavior unchanged. Authors released source/tests. Focused 39 tests and independent repeat 39 passed; ingestion 375 passed; backend 827 passed, 1 PostgreSQL deselected; Django clean. Independent review accepted, no blockers. Closing foundation checks passed: 184/184, artifact/arithmetic/structure validation PASS; diff check clean.

Read-only supplier SBOM on 29 November still reports linux/amd64 libcrypto3/libssl3 3.5.9-r0, not the expected r1 fix. No image pulled/executed, no policy/pin changed. AUTH-014 standard hold remains; AUTH-022 synthetic-only scope unchanged. Scanner routes remain exhausted. All actual release/expiry/teardown/fidelity runtime cases remain unqualified.

Next: verify published checkpoint against actual Git. After that, `python3 tools/brief.py DEV-010`, then specify/review the distinct keyless extraction interface before implementing that seam. Source/test hashes in evidence/dispatch-deadline-review-2026-11-29.md are final; no application integration. Do not claim F3 exit or native qualification.

## Previous checkpoint context

# Active cross-agent handoff

29 November 2026 reconciliation supersedes the historical checkpoints below. Actual fetched `main` / `origin/main` at start: `4087f0c85cc7f239d1145c304d34ce1a1e0bd3f4`, clean. PRs through 13 are merged. The old recovery branch, pending-demo and NOT RUN PostgreSQL statements below are historical, not current instructions.

Owner: root, documentation only: CURRENT-STATE, ACTIVE-HANDOFF, NEXT-AGENT-PROMPT, WORK-LOG, DELIVERY-MILESTONES and proposed ADR-014 appendix. Independent read-only blocker audit: `f3_path_review`. No application source or gate edits. AUTH-017 is accepted and exhausted; AUTH-018–022 are merged. Recorded hosted 37-case PostgreSQL evidence is in `evidence/dev-010-postgres-probe-2026-11-26.md`; it is not scanner/fidelity or F3 clearance.

Local demo launched with the qualified `work/demo-toolchain/24.22.3/node` and existing Vite demo config; process session 40197, HTTP 200 observed. No fresh browser test. Failed restricted listen (EPERM) succeeded with host permission. No dependency install or global toolchain change. Fresh agents must check actual process availability.

Next bounded unit: review the ADR-014 proposed authority amendment, not full worker implementation. Scanner routes remain exhausted; do not transfer AUTH-022 or begin another candidate hunt. All actual release/expiry/teardown/fidelity acceptance cases remain unqualified. Independent read-only review accepted the inactive proposal with two documentation notes, both corrected. Foundation 184/184 and backend 788 passed / 1 PostgreSQL deselected; Django clean. Closing documentation verification before commit. Evidence: `evidence/resume-2026-11-29.md`. No phase advanced.

## Historical checkpoint archive (superseded where contradicted above)


26 November 2026 · integrator `/root` · canonical `/Users/eldon/Documents/Sebaverse` · origin `https://github.com/EldonsLogic/sebaverse`. **Read this with actual Git.** Last main baseline `df12e3150c545c3558799af485d44464ce747d0b`. Recovery branch: `codex/handoff-recovery-2026-11-26`. Its checkpoint is pending verification, not an accepted main release. Use actual Git/remote SHA.

## Resume without losing work

1. Read AGENTS.md, CURRENT-STATE.md and QUALITY-BAR.md, then inspect `git status --short`, `git log -5 --oneline`, `git branch --show-current` and the remote. Use the checkpoint branch containing this file; do not reset/stash/discard source to match main.
2. Run `python3 tools/brief.py DEV-013`. Only its `local-teaching-demo-v1` exception is active under U27/AUTH-017. Full DEV-013/014/015 and F3/F4 transitions remain held. DEV-010 is in progress; 37 PostgreSQL cases remain NOT RUN; AUTH-014 supplier wait is unchanged.
3. Live dependency metadata was reconciled for only the reviewed Node patch and demo scripts; foundation179 and full local dependency/import smoke now pass. Preserve historical/security records. Finish the exact pending demo verification below. Read the immutable evidence receipts rather than rerunning all research. No upstream Athar execution or real child/provider/database use.

## Work preserved on disk

- **Approved demo:** `web/demo/index.html`, `web/src/demo/{Demo.tsx,main.tsx,messages.ts,demo.css,lesson.ts,state.ts,state.test.ts}`. Original Arabic fraction lesson, memory-only choices/hint/fresh practice/summary/reset. Authors released ownership; root changed footer copy. No responses, accepted grades or mastery are persisted.
- **Integrator tooling:** `web/vite.demo.config.mjs`, scripts in `web/package.json`, `tools/browser/demo-smoke.mjs`, `tools/demo/check-isolation.mjs`, `tools/demo/measure-bundle.mjs`. New strict contrast/44px assertions and resolved-mode/host guard were edited AFTER the last browser pass; rerun before claiming final acceptance.
- **Node security patch candidate:** `.node-version` is now `24.22.3`; live DEPENDENCIES.md and `third-party/node-runtime-24.22.3.json` describe it. Same existing component, no new dependency/global installation. Official Darwin archive was compared with the publisher checksum, and its executable passed Apple Developer ID signature verification and independently accepted for local compatibility. Current source/metadata pin edits still need final integration checks. Historical F1 receipts remain `24.22.1`; do not rewrite them or rebind old database reviews.
- **Athar review:** `research/athar-review/`, `architecture/athar-derived-refinements.md`, appended architecture/docs/source/catalog and repository registry changes. Pin `a2e52a22fcc9e639a08c2e2040ac58479676ee24`, 43 files as data, no code/tests/packages executed. Independent acceptance is `development/evidence/athar-review-acceptance.md`. No source/content/model adopted.
- **Authority:** U27/AUTH-017 approved the isolated mock; U28 requested Athar review; U29 requires handover first. These records and task metadata were not yet committed at initial recovery. Keep them with the matching work.

## Actual evidence and its limits

- Official Node candidate: `work/demo-toolchain/24.22.3/node`; version 24.22.3; binary SHA-256 `ba7073582822078d8c90bca3facacc46690bc5366fab4b815aeef9148cd6e854`. `demo-node-toolchain.md` and `demo-node-patch-review.md` distinguish the Codex variant and official artifact. No OpenPGP verification claimed. Work/ is ignored and NOT available in a fresh clone; re-provision only from the recorded official checksum/signature evidence, never assume this path exists.
- Nine transition tests passed under official Node. Full web TypeScript check passed. Default Vite build passed, with existing upstream `use client` directive warnings. Default-build exclusion check passed; default script/style gzip was 94,874 bytes. These were before the newest host guard and strict audit assertion edits.
- `work/demo-browser/report.json` and `work/demo-browser-independent/report.json` contain matching prior reports (the tracked copy is `development/evidence/local-demo-qa/browser-before-strict-rerun.json`). The integrator report contains the earlier passing 29-entry browser report: 28 stage/width checks plus a fully asserted keyboard/reset/isolation trace at 360/390/768/1440. No external/API requests, storage writes, cookies or browser errors were observed in those flows. Root inspected desktop explanation and mobile intro/practice screenshots. Strict 44px/contrast checks still require rerun after the last harness edit.
- Independent reviewer ran a full keyboard/no-hint path and nine model tests; disposable demo bundle measured 75,787 gzip bytes. Root's canonical `bundle-report.json` is not yet present. Existing local TTF fonts total 692,292 raw bytes; WOFF2/subsetting is unresolved release-quality work. No mobile-network readiness or full WCAG certification is claimed.
- Final `local-teaching-demo-review.md` is MISSING. Prior reviewer stopped at a usage limit after useful observations. Do not fabricate its verdict. Get an independent final source/UI/test receipt or keep the demo pending review.
- Last committed backend evidence: 717 passed / one PostgreSQL deselected, foundation179. Current recovery audit: `make foundation-check` FAILS (178 of 179 helper cases pass; `test_actual_snapshot_valid` fails); `check_dependencies.py` fails because `.node-version` and `web/package.json` hashes differ from `third-party/dependency-snapshot.json`. Artifact/economics/foundation structure checks pass. Do not carry forward a green foundation claim. No new hosted result is claimed.

## Exact next operations

From repository root, with the independently qualified exact Node path (or a separately qualified matching runtime):

```sh
mkdir -p work/demo-browser
work/demo-toolchain/24.22.3/node tools/demo/measure-bundle.mjs
```

For UI: start `node web/node_modules/vite/bin/vite.js --config web/vite.demo.config.mjs --mode demonstration` from the root with the exact qualified Node binary. It must bind only `127.0.0.1:5174`. If a task-owned server already exists, identify/reuse it; never kill unrelated processes. Verify current availability rather than trusting a prior link. Run the browser script with existing reviewed Chrome/Playwright, inspect fresh screenshots, and test host/mode override refusal. Browser/startup may require ordinary host approval; a restricted-process failure is not a product pass.

Compile the model files using the recipe below, then run Node's built-in test runner. The old content note's pending wording is historical and must not be taken as the current verification status.

```sh
mkdir -p work/demo-state-tests
printf '{"type":"module"}\n' > work/demo-state-tests/package.json
work/demo-toolchain/24.22.3/node web/node_modules/typescript/bin/tsc --target ES2022 --module NodeNext --strict --verbatimModuleSyntax --noUnusedLocals --noUnusedParameters --types node --typeRoots web/node_modules/@types --outDir work/demo-state-tests web/src/demo/state.test.ts
work/demo-toolchain/24.22.3/node --test work/demo-state-tests/state.test.js
```
 Run web typecheck and the default web build first, then `work/demo-toolchain/24.22.3/node tools/demo/check-isolation.mjs` against the freshly generated web/dist, and relevant foundation checks. The bundle measurement script now creates its output parent; this recovery fix also needs verification. Do not install dependencies or change quality thresholds to hide failures. After final independent acceptance, integrate reviewed work normally; no force push or phase pass.

## Ownership and stop conditions

Root owns integration and checkpoint records. Previous source authors are released, not running background workers. Review availability must be checked afresh; old agent names/roster are historical. No current locks on source are inferred. If a budget, review, runtime or test blocks progress, record the precise condition and safe next action here BEFORE ending. Preserve a recoverable commit/remote branch even if incomplete; pending review is a valid handoff state.

## Final wrap checkpoint — 26 November

User reported 1% weekly allowance and requested wrap/log. Stopped new work. Recovery commit `3b0f801` is already pushed on `codex/handoff-recovery-2026-11-26`; the subsequent log/snapshot commit contains this final update (use actual Git SHA). Only two live dependency hashes were reconciled with dated evidence. Final foundation179 PASS and dependency evidence/local import/render smoke PASS under the authenticated official Node24.22.3 PATH. No new browser or demo acceptance. Earlier red snapshot result remains historical evidence; final demo review is still missing. Main stays at `df12e31`. Resume on recovery branch; do not merge it as reviewed product code.

## Session start — 26 November 2026, Claude (Opus 5.5) integrator

Verified before work: branch `codex/handoff-recovery-2026-11-26`, HEAD `a637951aa862a3b0e75abce0b2cdcc9cc30333a5` equal to origin, clean tree, main `df12e31`. Qualified Node `work/demo-toolchain/24.22.3/node` present, SHA-256 matches the record. Port 5174 free (no task-owned server running). Plan: (1) foundation179 + dependency checks; (2) model tests, web typecheck, default build, isolation, bundle report; (3) demo server on 127.0.0.1:5174 and strict browser rerun with fresh screenshots; (4) independent reviewer subagent writes `development/evidence/local-teaching-demo-review.md`; (5) record results, commit, push. Results will be appended below as each step finishes. If this section has no results after it, the session stopped before step 1 finished.

### Results — steps 1–2 (Claude, 26 November, on `f154390` source, no source edits)

All under `work/demo-toolchain/24.22.3/node` (SHA-256 verified) on PATH.
- `make foundation-check`: exit 0, 179/179. The `npm view timed out` JSON in its output is printed by a negative-fixture test, not a failure.
- `python3 tools/check_dependencies.py`: PASS (evidence + local import/render smoke).
- Demo model tests (recipe above): tsc exit 0; `node --test` 9/9 pass.
- `web` typecheck exit 0; default `vite build` succeeded (only upstream `use client` directive warnings).
- `tools/demo/check-isolation.mjs`: default build excludes demo; script/style gzip 94,874 bytes.
- `tools/demo/measure-bundle.mjs`: exit 0, created `work/demo-browser/bundle-report.json`; demo script/style gzip 75,787 bytes (max 200,000). Fonts still unsubsetted TTF (692,292 bytes) — known open item, not fixed.
Next: step 3, demo server on 127.0.0.1:5174 and strict browser rerun.

### Results — step 3 (Claude, 26 November, same source as `efc6a1c`, no source edits)

- Demo server: qualified Node, `vite --config web/vite.demo.config.mjs --mode demonstration`; `lsof` shows it bound only on 127.0.0.1:5174. Task-owned (started this session); stop it when review ends.
- `tools/browser/demo-smoke.mjs` (current strict 44px/contrast assertions): PASS, 29/29 (28 stage/width checks at 360/390/768/1440, 21–37 text nodes contrast-checked each, plus keyboard/reset/route isolation trace). Tracked copy: `development/evidence/local-demo-qa/browser-strict-2026-11-26.json`; bundle report copied to `bundle-report-2026-11-26.json`.
- Guard refusal: `--host 0.0.0.0`, `--mode development`, `--port 5177` and `vite build` with the demo config all exit with "The teaching demo requires its dedicated loopback-only development invocation."; no stray listeners left.
- Root inspected fresh screenshots 360 guided-hint, practice-feedback, summary and 1440 explanation: no overflow or clipping seen. Observation for review (not changed): equations render in left-to-right order with Eastern Arabic digits, so in RTL reading the result/`؟` comes first; Egyptian Arabic-medium textbooks usually write equations right-to-left.
Next: step 4, independent reviewer subagent writes `development/evidence/local-teaching-demo-review.md`. Until that file exists, the demo stays pending review.

### Step 4 in progress — independent review launched

A real independent Claude subagent (general-purpose, not an author) was launched 26 November to review source, content math, run the model tests itself, drive the demo at 360/1440 (hint path, keyboard no-hint path, wrong answers, reset, network/storage/console), and write `development/evidence/local-teaching-demo-review.md`. It owns only that file plus scratch `work/demo-review-2026-11-26/`; source is read-only to it. If this session ends before the file exists, the review did NOT complete: keep the demo pending and relaunch a reviewer with the same scope. The demo server on 127.0.0.1:5174 is task-owned and must be stopped after review.

### Results — step 4 (independent review complete)

`development/evidence/local-teaching-demo-review.md` written by the independent subagent at HEAD `b93f858`. Verdict: **ACCEPTED WITH NOTES** for the AUTH-017 local scope, no blockers. Reviewer ran model tests 9/9, its own Playwright paths at 360/1440 (hint path, keyboard no-hint path, wrong answers, reset; storage/cookies/IndexedDB empty, only 127.0.0.1:5174 requests, no console errors, CSP served), guard refusal via `resolveConfig`, and isolation check. Root confirmed finding 2 in source. Should-fix: (1) equation/bars LTR in RTL lesson, `Demo.tsx:42,55`; (2) wrong-answer headings "حجم القطعة مظبوط"/"عدد القطع صح" at `lesson.ts:73,97` with outcome only shown by colour; (3) picked answer not shown on feedback. Notes: no same-question retry (must not carry into DEV-013/014), wording inconsistencies, isolation marker only in `main.tsx`, font budget open. Reviewer did not run 390/768 widths, full a11y scan or screen reader.

Demo server (PID 44499) stopped by root; port 5174 free. Source unchanged since `a637951`.

## Exact next step (26 November, end of Claude session)

Waiting on the founder: either (a) one correction round for should-fix 1–3 in `web/src/demo/{lesson.ts,Demo.tsx,state.ts,demo.css}`, then rerun model tests, typecheck, default build, isolation, bundle, `tools/browser/demo-smoke.mjs` and a fresh independent re-review; or (b) open a PR from `codex/handoff-recovery-2026-11-26` to main with the should-fix items listed as known issues. Never merge without the founder's word for that PR.

## Correction round 1 of 2 — started 26 November (founder: "Fix them first")

Founder chose to fix should-fix 1–3 before a PR. Root (Claude) owns `web/src/demo/{lesson.ts,Demo.tsx,state.ts,state.test.ts,demo.css,messages.ts}` for this round. Plan: (2) feedback states the outcome in text, not only colour; (1) equations and bars read right to left; (3) chosen answer shown on feedback. Then rerun model tests, typecheck, build, isolation, bundle, strict browser smoke, and a fresh independent re-review. Until results are appended below, the accepted-with-notes verdict applies only to commit `46f8593` and any later source edits are UNVERIFIED.

### Correction round 1 — source edited (UNVERIFIED in browser at this commit)

Edited: `lesson.ts` (four wrong-answer headings no longer say correct; "أثمان" spelling), `messages.ts` (outcome and "you chose" strings; summary label now matches stage "خطوة مع بعض"), `state.ts` (feedback view carries `chosen` fraction), `Demo.tsx` (outcome label inside the focused h1; "اخترت" line with the picked fraction, not written into the equation; equation and fraction bars `dir="rtl"`), `demo.css` (outcome and chosen styles), `state.test.ts` (new test 10). Model tests: tsc exit 0, 10/10 pass. Still to run: typecheck, default build, isolation, bundle, strict browser smoke, screenshots, independent re-review.

### Correction round 1 — verification results (on `100d5ad` source)

Model tests 10/10; web typecheck 0; default build 0; isolation PASS (94,874); demo bundle 76,061 of 200,000 gzip bytes; strict browser smoke 29/29 (`local-demo-qa/browser-strict-round1-2026-11-26.json`). Root inspected 360 guided-feedback (correct), 360 practice-feedback (wrong, 4/16) and 1440 explanation: outcome badge, "اخترت" line and right-to-left equations/bars render as intended, no overflow. Demo server PID 47496 on 127.0.0.1:5174 is task-owned; stop after re-review. Next: independent re-review appends a dated "Re-review, correction round 1" section to `local-teaching-demo-review.md`.

### Correction round 1 — independent re-review complete

Reviewer appended "Re-review, correction round 1 — 26 November 2026" to `local-teaching-demo-review.md`: **ACCEPTED WITH NOTES**, should-fix 1–3 and wording note resolved, no regressions, no blockers. Reviewer ran model tests 10/10 and six browser runs (three paths × 360/1440) with clean storage/network/console. New non-blocking notes: heading outcome+title read without a pause (`Demo.tsx:243`), raw font values in `demo.css:311–312`, feedback aside copy after correct answers (`messages.ts:30–31`). Demo server PID 47496 stopped; port 5174 free.

## Exact next step (end of correction round 1)

Waiting on the founder: open a PR from `codex/handoff-recovery-2026-11-26` to main listing the notes as known issues, or use the last allowed correction round on the notes (then rerun model tests, typecheck, build, isolation, bundle, `tools/browser/demo-smoke.mjs`, and re-review). Never merge without the founder's word for that PR.

## PR to main — started 26 November (founder: "then shoot")

Founder approved opening a PR from `codex/handoff-recovery-2026-11-26` to main with the minor notes as known issues. Merge is NOT approved; it needs the founder's word for that PR. If no PR link is recorded below, the PR was not opened.

### PR opened

https://github.com/EldonsLogic/sebaverse/pull/5 (head `codex/handoff-recovery-2026-11-26`, base main `df12e31`, mergeable). Hosted checks at open time: Vercel `sebaverse` pass, `foundation` and `locked-install-and-audit` pass on the push run; `skeleton` pending. Vercel `sebaverse-sqcg` FAILS, but it also fails on main `df12e31`, so it is pre-existing and not caused by this PR. `skeleton` also failed on main `df12e31`; check this PR's result before merge. Next: founder reviews and decides on merge. Do not merge without the founder's word for PR 5.

## Session continuation — 26 November (founder: "continue")

PR 5 open, not merged. Hosted `Local skeleton phase checks` has FAILED on main since at least 24 November (runs 45411297208, 45412576435) at step "Enforce native/image pre-use policy": image-cves.json 19 blocking (15 need explicit review, 10 reviewed findings now have a released fix → AUTH-011 requires updating the pinned artifact and re-review); system-native-cves.json 15 need review. This is the gate working as designed, not a flake. PR 5's skeleton run was still in progress at this note. Investigating which pinned artifact and findings are involved before deciding the fix; no thresholds or exceptions will be relaxed.

Finding: the main `skeleton` failure is the known AUTH-014 hold (PostgreSQL parent image OpenSSL findings; founder chose "wait for a qualified supplier tool or image" on 20 November). No workaround, exception, threshold change or custom build will be attempted. Next: one manual read-only check for a meaningful supplier update (official image identity), plus a scan of tasks.json statuses for other eligible unblocked work.

### Supplier check result

[auth-014-supplier-check-2026-11-26.md](evidence/auth-014-supplier-check-2026-11-26.md): official `postgres:17-alpine` was rebuilt (`f9cf3e1f…`) but linux/amd64 still ships libssl3/libcrypto3 3.5.9-r0. Not a meaningful supplier update; AUTH-014 hold stays. PR 5's `skeleton` check is expected to fail for the same pre-existing reason. With DEV-010 blocked on this hold and DEV-011+ gated, no further eligible implementation work exists within current authority (consistent with the 24 November critical-path review). Waiting on founder: merge decision for PR 5; optionally a decision on how to proceed while the supplier wait continues.

## Merge of PR 5 — founder approved 26 November ("Merge PR 5")

Founder approved merging https://github.com/EldonsLogic/sebaverse/pull/5 into main with a merge commit (history preserved, no force). Known pre-existing failures at merge: Vercel `sebaverse-sqcg` and `skeleton` (AUTH-014 hold), both also failing on main. After the merge, post-merge records go on a separate branch and PR because agents never push to main directly. If main does not contain this note, the merge did not happen.

### PR 5 merged

Merged 26 November as merge commit `625794546322054499cace7867a2ea3f5d0fb836` on main (head `d502ccf`, `--match-head-commit`, no force). Hosted Foundation checks and Dependency readiness passed on that head before merge; `skeleton` (AUTH-014 hold) and Vercel `sebaverse-sqcg` are known pre-existing failures. The recovery branch is fully contained in main. This record lives on branch `claude/post-merge-records-2026-11-26` and its PR, because agents do not push to main directly.

## Exact next step (after merge)

Resume from main. No eligible implementation work exists within current authority: DEV-010 is blocked on the AUTH-014 supplier wait, and DEV-011+ are gated. Recheck the supplier manually (see `evidence/auth-014-supplier-check-2026-11-26.md`) only when there is reason to expect amd64 OpenSSL 3.5.9-r1. Otherwise wait for a founder decision. The recovery branch can be deleted once this records PR merges.

Founder approved merging records PR https://github.com/EldonsLogic/sebaverse/pull/6 on 26 November ("Merge PR 6"). If main lacks this line, that merge did not happen.

## Correction round 2 of 2 — started 26 November (founder: "let's do the next task")

DEV-010 is blocked (AUTH-014), so the only remaining authorized implementation work is the last AUTH-017 demo correction round. Branch `claude/demo-correction-round-2` from main `6ca1577`. Root (Claude) owns `web/src/demo/{Demo.tsx,messages.ts,demo.css,state.ts,state.test.ts}`. Scope: (a) audible pause between outcome and heading for screen readers; (b) outcome label uses design tokens instead of raw font values; (c) feedback side panel copy fits correct answers too. Out of scope: same-question retry (new behaviour, belongs to DEV-013/014), font subsetting. After this round no further demo corrections are authorized. Any later source edit is UNVERIFIED until results are appended below.

### Correction round 2 — source edited

`Demo.tsx`: hidden ". " after the outcome inside the h1 (pause for screen readers); side panel copy depends on feedback tone. `messages.ts`: positive-feedback aside copy ("فكرتك مظبوطة" / "اقرأ ليه الطريقة دي صح وبعدين كمّل.") and `headingPause`. `demo.css`: new `--font-body` token used by body and outcome label; outcome size uses `--text-body`. Results: model tests 10/10, typecheck 0, build 0, isolation PASS (94,874), demo bundle 76,138 of 200,000, foundation exit 0. Still to run: strict browser smoke, screenshots, independent re-review.

### Correction round 2 — browser results (source `4945489`)

Strict `demo-smoke.mjs` 29/29 (`local-demo-qa/browser-strict-round2-2026-11-26.json`). Root inspected 360 guided-feedback (correct): positive aside copy shown, no overflow. Demo server PID 52574 on 127.0.0.1:5174, task-owned; stop after re-review. Next: independent re-review appends "Re-review, correction round 2".

### Correction round 2 — independent re-review complete

Reviewer appended "Re-review, correction round 2 — 26 November 2026": **ACCEPTED WITH NOTES**, all three round-1 notes fixed, no regressions, no blockers; model 10/10 and six browser runs at 360/1440 with clean storage/network/console. Remaining notes: h1/h2 font family not tokenised (`demo.css:74`), same side-panel background for right and wrong (`demo.css:397`), plus the earlier retry/marker/font notes. Demo server stopped; port 5174 free. AUTH-017 correction budget is now used up.

## Exact next step (after round 2)

PR from `claude/demo-correction-round-2` to main is opened next; merge needs the founder's word. After that, development waits on the AUTH-014 supplier fix (amd64 OpenSSL 3.5.9-r1) or a founder decision.

PR opened: https://github.com/EldonsLogic/sebaverse/pull/7 (not merged; needs the founder's word).

Founder approved merging PR 7 on 26 November ("Merge PR 7"), merge commit, no force. This line is written before the merge so that main records it; if main lacks it, the merge did not happen. After the merge, resume from main: development waits on the AUTH-014 supplier fix or a founder decision, and the AUTH-017 demo correction budget is used up.

## Session start — 26 November 2026, Antigravity (Gemini 4 Neon)

Verified before work: started on `main` at `c51f84b` (equal to `origin/main`, clean working tree), created feature branch `antigravity/post-pr7-options-2026-11-26`. `python3 tools/brief.py` confirms F0–F2 passed, F3/DEV-010 in progress (blocked on AUTH-014 supplier wait; 26 November supplier check confirmed `postgres:17-alpine` linux/amd64 still on OpenSSL `3.5.9-r0`), AUTH-016 complete, AUTH-017 merged with correction budget exhausted, and DEV-011+ gated. No eligible implementation work exists within current authority.

Step 1: write a short founder options note at `development/evidence/post-pr7-options-2026-11-26.md` with cost, risk, and recommendation for each option while the AUTH-014 hold continues; reconcile the stale main SHA on line 3 of `development/CURRENT-STATE.md` (`6257945` -> `c51f84b`); append a milestone line to `development/WORK-LOG.md`. Owned files: `development/evidence/post-pr7-options-2026-11-26.md`, `development/CURRENT-STATE.md`, `development/ACTIVE-HANDOFF.md`, `development/WORK-LOG.md`. Commands to run: `make foundation-check`, `python3 tools/check_dependencies.py` (with `work/demo-toolchain/24.22.3` on PATH if present), `python3 tools/validate_project.py`, `python3 tools/model_economics.py`. If no results follow, this step did not finish.

### Results — step 1 (Antigravity, 26 November 2026, documentation/handover only, no source edits)

All checks run under qualified Node `v24.22.3` (`work/demo-toolchain/24.22.3/node` first on PATH):
- `make foundation-check`: exit 0, 179/179 unit tests passed (including expected negative-fixture `npm view timed out` JSON).
- `python3 tools/check_dependencies.py`: exit 0, PASS (evidence + local import/render smoke).
- `python3 tools/validate_project.py`: exit 0, PASS (0 errors, 0 warnings).
- `python3 tools/model_economics.py`: exit 0.
- `git diff --check`: exit 0; `development/CURRENT-STATE.md` is 2,873 bytes (11 lines).
- NOT RUN: product/backend/PostgreSQL tests (37 DEV-010 PostgreSQL cases remain blocked on AUTH-014 supplier wait), web/demo tests (no web or demo source was edited), and supplier recheck (already run 26 November; no new reason to expect amd64 OpenSSL 3.5.9-r1).
- Files changed: `development/evidence/post-pr7-options-2026-11-26.md` (new), `development/CURRENT-STATE.md`, `development/WORK-LOG.md`, `development/ACTIVE-HANDOFF.md`.

## Exact next step (26 November 2026, end of Antigravity session)

- **Branch:** `antigravity/post-pr7-options-2026-11-26` (PR https://github.com/EldonsLogic/sebaverse/pull/8 opened against `main` `c51f84b`; verified options/records commit `4d3b244`; do not merge without founder approval).
- **Verified:** `make foundation-check` (179/179), `python3 tools/check_dependencies.py`, `python3 tools/validate_project.py`, `python3 tools/model_economics.py`, `git diff --check`.
- **Not verified / not run:** 37 DEV-010 PostgreSQL cases (blocked on AUTH-014), web/demo suites (unchanged), no new supplier check.
- **Pending review / decision:** Documentation/options PR is pending founder review and merge decision; founder choice is pending on [post-pr7-options-2026-11-26.md](evidence/post-pr7-options-2026-11-26.md) (Option A wait for supplier, Option B bounded DB-free DEV-012 retrieval preflight, Option C evaluate alternative official Postgres 17 image under the same strict gate, or Option D new bounded demo slice). No implementation starts until the founder chooses or the official `postgres:17-alpine` linux/amd64 SBOM ships `libssl3`/`libcrypto3` `3.5.9-r1` or later.
- **Next command:** `git status -sb && git fetch && git log --oneline -3 origin/main && python3 tools/brief.py` (then act only on the recorded founder choice or a verified supplier update).

### Step 2 — record founder choice (Antigravity, 26 November 2026)

Founder responded verbatim: `"go with the recommended"`, selecting **Option A** (continue waiting for the AUTH-014 supplier update) from `development/evidence/post-pr7-options-2026-11-26.md`. Founder did not approve merging PR 8 yet, so PR 8 remains open and unmerged. Owned files: `development/evidence/post-pr7-options-2026-11-26.md`, `development/CURRENT-STATE.md`, `development/WORK-LOG.md`, `development/ACTIVE-HANDOFF.md`. Commands to run: `make foundation-check`, `python3 tools/check_dependencies.py`, `python3 tools/validate_project.py`, `python3 tools/model_economics.py`, `git diff --check`. If no results follow, this step did not finish.

### Results — step 2 (Antigravity, 26 November 2026, documentation/handover only)

All checks run under qualified Node `v24.22.3` (`work/demo-toolchain/24.22.3/node` first on PATH):
- `make foundation-check`: exit 0, 179/179 unit tests passed (including expected negative-fixture `npm view timed out` JSON).
- `python3 tools/check_dependencies.py`: exit 0, PASS.
- `python3 tools/validate_project.py`: exit 0, PASS (0 errors, 0 warnings).
- `python3 tools/model_economics.py`: exit 0.
- `git diff --check`: exit 0; `development/CURRENT-STATE.md` is 2,898 bytes (11 lines).
- NOT RUN: DEV-010 PostgreSQL suite (37 cases blocked on AUTH-014), web/demo suites (no web/demo source edited), supplier recheck (already checked 26 November).
- Files changed: `development/evidence/post-pr7-options-2026-11-26.md`, `development/CURRENT-STATE.md`, `development/WORK-LOG.md`, `development/ACTIVE-HANDOFF.md`.

## Exact next step (26 November 2026, after Option A recorded)

- **Branch:** `antigravity/post-pr7-options-2026-11-26` (PR https://github.com/EldonsLogic/sebaverse/pull/8 open against `main` `c51f84b`; check actual Git/remote SHA; do not merge without founder approval).
- **Verified:** `make foundation-check` (179/179), `python3 tools/check_dependencies.py`, `python3 tools/validate_project.py`, `python3 tools/model_economics.py`, `git diff --check`.
- **Not verified / not run:** 37 DEV-010 PostgreSQL cases (blocked on AUTH-014), web/demo suites (unchanged), no new supplier check.
- **Pending review / decision:** Founder approved merging PR 8 (`antigravity/post-pr7-options-2026-11-26` → `main`, merge commit, no force) and confirmed **Option A** (continue AUTH-014 supplier wait) on 26 November 2026. This line is written before the merge so that `main` records it; if `main` lacks it, the merge did not happen. After the merge, resume from `main`: do not start new implementation, demo edits, alternative image evaluations, or supplier polling until either (1) the official `postgres:17-alpine` `linux/amd64` SBOM is expected to show `libssl3`/`libcrypto3` `3.5.9-r1` or later (for one manual read-only check per `evidence/auth-014-supplier-check-2026-11-26.md`), or (2) the founder issues a new authorization.
- **Next command:** `git status -sb && git fetch && git log --oneline -3 origin/main && python3 tools/brief.py` (then wait on founder merge of PR 8 and a future manual supplier recheck when warranted).

## AUTH-018 — Bounded offline DEV-012 retrieval and citation preflight (started 26 November 2026, Antigravity)

Founder authorized Option B verbatim: `"Proceed with option B and let's get this running"` (recorded as `U30` / `AUTH-018`). Branch `antigravity/dev-012-retrieval-preflight-2026-11-26` created from `main` `5f81185`. Scope: pure DB-free, synthetic-fixture scoped lexical retrieval, pre-ranking ACL/edition/approval/rights filtering, answer-key/private-chunk exclusion, live citation resolution, scoped cache keys, negative/positive tests, and synthetic eval script (R044/R045/R046/R069). Owned files: `sources/offline-retrieval-preflight-instruction.md`, `sources/source-catalog.md`, `development/APPROVALS.md`, `backend/modules/retrieval/__init__.py`, `backend/modules/retrieval/preflight.py`, `backend/tests/retrieval/test_retrieval_preflight.py`, `evals/retrieval/run_preflight_eval.py`, `Makefile`, `development/CURRENT-STATE.md`, `development/WORK-LOG.md`, `development/ACTIVE-HANDOFF.md`. Commands to run: `make test-retrieval-preflight`, `make backend-check`, `make foundation-check`, `python3 tools/check_dependencies.py`, `python3 tools/validate_project.py`, `python3 tools/model_economics.py`, and `SEBAVERSE_ENV=local DJANGO_DEBUG=1 backend/.venv/bin/python evals/retrieval/run_preflight_eval.py`. Independent reviewer subagent will then review and write `development/evidence/dev-012-retrieval-preflight-review.md`. If no results follow, this step did not finish.

### Results — AUTH-018 implementation checkpoint (pending independent review)

All checks run on `antigravity/dev-012-retrieval-preflight-2026-11-26` under qualified Node `v24.22.3`:
- `make test-retrieval-preflight`: exit 0 — 27/27 pytest cases passed; `evals/retrieval/run_preflight_eval.py` passed (`recall_at_5: 1.0`, `abstention_accuracy: 1.0`, `fabricated_citations: 0`, `unauthorized_access: 0`; synthetic-fixture engineering check only).
- `make backend-check`: exit 0 — 744 passed, 1 deselected (`postgres_integration`); `backend/manage.py check` 0 issues.
- `make foundation-check`: exit 0 — 179/179 unit tests passed, `validate_project.py` PASS (0 errors, 0 warnings), `model_economics.py` PASS, `check_foundation.py` PASS.
- `python3 tools/check_dependencies.py`: exit 0, PASS.
- `git diff --check`: exit 0.
- NOT RUN: 37 DEV-010 PostgreSQL cases (blocked on AUTH-014 supplier wait), web/demo suites (no web/demo edits).
- Next: launching an independent reviewer subagent owning only `development/evidence/dev-012-retrieval-preflight-review.md` (read-only on source). If no review results follow, the review did not complete and this work remains pending review.

### Independent review received — `CHANGES REQUESTED` on `98015c4`

Independent reviewer (`pro` subagent) wrote `development/evidence/dev-012-retrieval-preflight-review.md`. Verdict: **CHANGES REQUESTED** (no blockers for cross-learner exposure, rubric leakage, or forged citations; 3 should-fix findings: Arabic punctuation captured by `_TOKEN_RE`, `edition['profile']` approval not checked, and whole-bundle `validate_bundle` coupling unrelated withdrawn/expired records + unreachable per-material rights checks; plus minor notes on `role`/`purpose` type validation, `OverflowError` on `now`, German umlauts, `untrusted_data` immutability, `build_cache_key` export, and eval bucket labels).

### AUTH-018 Correction round 1 of 2 — started 26 November 2026

Fixing all 3 should-fix findings and the minor notes in `backend/modules/retrieval/__init__.py`, `backend/modules/retrieval/preflight.py`, `backend/tests/retrieval/test_retrieval_preflight.py`, and `evals/retrieval/run_preflight_eval.py`. Commands to run: `make test-retrieval-preflight`, `make backend-check`, `make foundation-check`, `python3 tools/check_dependencies.py`, `git diff --check`, followed by independent re-review appending to `development/evidence/dev-012-retrieval-preflight-review.md`. If no results follow, this step did not finish.

### Results — AUTH-018 correction round 1 (pending independent re-review)

- Fixed all 3 should-fix items and minor notes: restricted `_TOKEN_RE` to Arabic letters (excluding Arabic punctuation) plus Latin/German `äöüß`; added `edition['profile']` approval and audience check; replaced whole-bundle `validate_bundle` with pinned-edition scoped record validation so unrelated withdrawn/expired records never break other tenants/editions and per-material live rights checks are reachable; validated `role`/`purpose` string types and `OverflowError` on `now`; made `untrusted_data` immutable (`field(default=True, init=False)`); kept `_build_cache_key` internal; reported `context_budget_exceeded` when positive hits exceed `max_context_chars`; separated eval buckets by edition version and `curriculum_key.language`.
- `make test-retrieval-preflight`: exit 0 — 28/28 pytest cases passed; `evals/retrieval/run_preflight_eval.py` PASS (`recall_at_5: 1.0`, `abstention_accuracy: 1.0`, `fabricated_citations: 0`, `unauthorized_access: 0`).
- `make backend-check`: exit 0 — 745 passed, 1 deselected (`postgres_integration`); `backend/manage.py check` 0 issues.
- `make foundation-check`: exit 0 — 179/179 unit tests passed, `validate_project.py` PASS, `model_economics.py` PASS, `check_foundation.py` PASS.
- `python3 tools/check_dependencies.py`: exit 0, PASS; `git diff --check`: exit 0.
- Next: independent re-review subagent appends `Re-review, correction round 1 — 26 November 2026` to `development/evidence/dev-012-retrieval-preflight-review.md`. If no re-review results follow, round 1 remains pending re-review.

### Independent re-review complete — `ACCEPTED WITH NOTES` on `35f1198`

Independent reviewer (`pro` subagent) appended `Re-review, correction round 1 — 26 November 2026` to `development/evidence/dev-012-retrieval-preflight-review.md`. Verdict: **ACCEPTED WITH NOTES** for the AUTH-018 bounded DB-free scope. All 3 should-fix findings and minor notes resolved with zero regressions or ACL/citation bypasses. Reviewer independently ran `make test-retrieval-preflight` (28/28 + eval pass), `make backend-check` (745 passed, 1 deselected, `manage.py check` 0 issues), and `make foundation-check` (179/179 PASS). Remaining non-blocking notes: multi-anchor `\n\n` fallback to `anchors[0]`, `teacher`/`guardian` reporting scopes untested in retrieval tests, and `0` unanswerable eval cases in `language:v2:de`/`language.private:v1:de`.

## Exact next step (26 November 2026, end of AUTH-018 Antigravity session)

- **Branch:** `antigravity/dev-012-retrieval-preflight-2026-11-26` (PR https://github.com/EldonsLogic/sebaverse/pull/9 open against `main` `5f81185`; verified commit `904d7c0`; do not merge without founder approval).
- **Verified:** `make test-retrieval-preflight` (28/28 + eval PASS), `make backend-check` (745 passed, 1 deselected), `make foundation-check` (179/179 PASS), `python3 tools/check_dependencies.py` (PASS), `git diff --check` (PASS), independent review (`ACCEPTED WITH NOTES` in `development/evidence/dev-012-retrieval-preflight-review.md`).
- **Not verified / not run:** 37 DEV-010 PostgreSQL integration cases (blocked on AUTH-014 supplier wait), web/demo suites (no web/demo edits), live pgvector/hybrid retrieval or LLM calls (out of AUTH-018 scope).
- **Pending review / decision:** Founder approved merging PR 9 (`"Proceed"`, `antigravity/dev-012-retrieval-preflight-2026-11-26` → `main`, merge commit, no force) on 26 November 2026. This line is written before the merge so that `main` records it; if `main` lacks it, the merge did not happen. After the merge, resume from `main`: development waits on the AUTH-014 supplier update (`postgres:17-alpine` `linux/amd64` `libssl3`/`libcrypto3` `3.5.9-r1+`) or a new founder authorization.
- **Next command:** `git status -sb && git fetch && git log --oneline -3 origin/main && python3 tools/brief.py` (after founder decides on merging the AUTH-018 PR).

## AUTH-019 — Bounded offline DEV-014 grading and learning-evidence ledger (started 26 November 2026, Antigravity)

Verified before work: `main` at `18d0596` (PR 9 merged, equal to `origin/main`, clean working tree). Founder authorized Option #1 verbatim: `"Proceed with the recommended (remember the always logging and documenting rule)"` (recorded as `U31` / `AUTH-019`). Created feature branch `antigravity/dev-014-learning-ledger-2026-11-26` from `main` `18d0596`.

Step 1: implement pure DB-free deterministic assessment grader (`backend/modules/assessment/__init__.py`, `backend/modules/assessment/grader.py`), replayable learning-evidence ledger and projection (`backend/modules/learning/__init__.py`, `backend/modules/learning/ledger.py`), comprehensive negative/positive tests (`backend/tests/learning/test_learning_ledger.py`), and `Makefile` target `test-learning-ledger-preflight`. Owned files: `sources/offline-learning-ledger-instruction.md`, `sources/source-catalog.md`, `development/APPROVALS.md`, `backend/modules/assessment/__init__.py`, `backend/modules/assessment/grader.py`, `backend/modules/learning/__init__.py`, `backend/modules/learning/ledger.py`, `backend/tests/learning/test_learning_ledger.py`, `Makefile`, `development/CURRENT-STATE.md`, `development/WORK-LOG.md`, `development/ACTIVE-HANDOFF.md`. Commands to run: `make test-learning-ledger-preflight`, `make backend-check`, `make foundation-check`, `python3 tools/check_dependencies.py`, `git diff --check`. Independent reviewer subagent will then review and write `development/evidence/dev-014-learning-ledger-review.md`. If no results follow, this step did not finish.

### Results — AUTH-019 implementation checkpoint (pending independent review)

All checks run on `antigravity/dev-014-learning-ledger-2026-11-26` under qualified Node `v24.22.3`:
- `make test-learning-ledger-preflight`: exit 0 — 17/17 pytest cases passed.
- `make backend-check`: exit 0 — 762 passed, 1 deselected (`postgres_integration`); `backend/manage.py check` 0 issues.
- `make foundation-check`: exit 0 — 179/179 unit tests passed, `validate_project.py` PASS (0 errors, 0 warnings), `model_economics.py` PASS, `check_foundation.py` PASS.
- `python3 tools/check_dependencies.py`: exit 0, PASS; `git diff --check`: exit 0.
- NOT RUN: 37 DEV-010 PostgreSQL integration cases (blocked on AUTH-014 supplier wait), web/demo suites (no web/demo edits).
- Next: launching an independent `pro` reviewer subagent owning only `development/evidence/dev-014-learning-ledger-review.md` (read-only on source). If no review results follow, the review did not complete and this work remains pending review.

### Independent review received — `CHANGES REQUESTED` on `8bd154d`

Independent reviewer (`pro` subagent) wrote `development/evidence/dev-014-learning-ledger-review.md`. Verdict: **CHANGES REQUESTED** (no blockers for answer-key leakage, cross-learner leakage, raw eval, or model-written mastery; 3 should-fix items: `override_outcome`/`reclassify_evidence` did not check `orig.evidence_class` allowing `external_observation`/`exposed`/`assisted(hints=0)` promotion to `independent`, `override_outcome` allowed pairing `new_outcome='pending_review'` with `new_evidence_class='independent'`, and `_FORBIDDEN_MODEL_PREFIXES` had `'ai.'` and missed underscore prefixes like `'model_1'`; plus minor notes on ASCII digits/unitless `numeric.v1`/pre-hold rubric checks, `recorded < occurred`, and extra negative tests).

### AUTH-019 Correction round 1 of 2 — started 26 November 2026

Fixing all 3 should-fix findings and the minor notes in `backend/modules/assessment/grader.py`, `backend/modules/learning/ledger.py`, and `backend/tests/learning/test_learning_ledger.py`. Commands to run: `make test-learning-ledger-preflight`, `make backend-check`, `make foundation-check`, `python3 tools/check_dependencies.py`, `git diff --check`, followed by independent re-review appending to `development/evidence/dev-014-learning-ledger-review.md`. If no results follow, this step did not finish.

### Results — AUTH-019 correction round 1 (pending independent re-review)

- Fixed all 3 should-fix items and minor notes: restricted promotion to `independent` in `override_outcome` and `reclassify_evidence` strictly to `orig.evidence_class in ('independent', 'ambiguous')` (blocking `external_observation`, `exposed`, and `assisted` even with `hints_used=0`); rejected `override_outcome(new_outcome='pending_review')` paired with any `new_evidence_class` other than `None`/`'ambiguous'`; fixed `_FORBIDDEN_MODEL_TOKENS` to split on `[._-]` and reject `'model'`, `'llm'`, `'ai'` prefixes including underscores; tightened `_NUMERIC_LITERAL` to ASCII digits `[0-9]`, rejected non-empty `submitted_unit` on unitless `numeric.v1`, ran rubric/item consistency checks before hold checks, rejected `recorded_at < occurred_at`, and added regression tests for all items.
- `make test-learning-ledger-preflight`: exit 0 — 18/18 pytest cases passed.
- `make backend-check`: exit 0 — 763 passed, 1 deselected (`postgres_integration`); `backend/manage.py check` 0 issues.
- `make foundation-check`: exit 0 — 179/179 unit tests passed, `validate_project.py` PASS, `model_economics.py` PASS, `check_foundation.py` PASS.
- `python3 tools/check_dependencies.py`: exit 0, PASS; `git diff --check`: exit 0.
- Next: independent re-review subagent appends `Re-review, correction round 1 — 26 November 2026` to `development/evidence/dev-014-learning-ledger-review.md`. If no re-review results follow, round 1 remains pending re-review.

### Independent re-review complete — `ACCEPTED WITH NOTES` on `de60eb1`

Independent reviewer (`pro` subagent) appended `Re-review, correction round 1 — 26 November 2026` to `development/evidence/dev-014-learning-ledger-review.md`. Verdict: **ACCEPTED WITH NOTES** for the AUTH-019 bounded DB-free scope. All 3 should-fix findings and addressed notes verified with regression tests; zero blockers or regressions. Reviewer independently ran `make test-learning-ledger-preflight` (18/18 PASS), `make backend-check` (763 passed, 1 deselected, `manage.py check` 0 issues), and `make foundation-check` (179/179 PASS). Remaining non-blocking notes are recorded in the review file.

## Exact next step (26 November 2026, end of AUTH-019 Antigravity session)

- **Branch:** `antigravity/dev-014-learning-ledger-2026-11-26` (PR https://github.com/EldonsLogic/sebaverse/pull/10 open against `main` `18d0596`; verified commit `3665a69`; do not merge without founder approval).
- **Verified:** `make test-learning-ledger-preflight` (18/18 PASS), `make backend-check` (763 passed, 1 deselected), `make foundation-check` (179/179 PASS), `python3 tools/check_dependencies.py` (PASS), `git diff --check` (PASS), independent review (`ACCEPTED WITH NOTES` in `development/evidence/dev-014-learning-ledger-review.md`).
- **Not verified / not run:** 37 DEV-010 PostgreSQL integration cases (blocked on AUTH-014 supplier wait), web/demo suites (no web/demo edits), live DB/provider/UI execution (out of AUTH-019 scope).
- **Pending review / decision:** Founder approved merging PR 10 (`"Shoot"`, `antigravity/dev-014-learning-ledger-2026-11-26` → `main`, merge commit, no force) and continuing with bounded DB-free DEV-013 tutoring state machine (`AUTH-020`) on 26 November 2026. This line is written before the merge so that `main` records it; if `main` lacks it, the merge did not happen. After the merge, resume from `main` to start `AUTH-020` on a new feature branch.
- **Next command:** `git status -sb && git fetch && git log --oneline -3 origin/main && python3 tools/brief.py` (after founder decides on merging the AUTH-019 PR).

## AUTH-020 — Bounded offline DEV-013 tutoring state machine (started 26 November 2026, Antigravity)

Verified before work: PR 10 merged into `main` at `89e0241` (equal to `origin/main`, clean working tree). Founder approved continuing with Option #2 verbatim: `"Shoot"` (recorded as `U32` / `AUTH-020`). Created feature branch `antigravity/dev-013-tutor-state-2026-11-26` from `main` `89e0241`.

Step 1: implement pure DB-free deterministic tutoring state machine (`backend/modules/tutoring/__init__.py`, `backend/modules/tutoring/state_machine.py`) wired into `modules.access.policy`, `modules.retrieval.preflight`, `modules.assessment.grader`, and `modules.learning.ledger`; write negative-first security and state-transition tests (`backend/tests/tutoring/test_tutor_state.py`); add `Makefile` target `test-tutor-state-preflight`. Owned files: `sources/offline-tutor-state-instruction.md`, `sources/source-catalog.md`, `development/APPROVALS.md`, `backend/modules/tutoring/__init__.py`, `backend/modules/tutoring/state_machine.py`, `backend/tests/tutoring/test_tutor_state.py`, `Makefile`, `development/CURRENT-STATE.md`, `development/WORK-LOG.md`, `development/ACTIVE-HANDOFF.md`. Commands to run: `make test-tutor-state-preflight`, `make backend-check`, `make foundation-check`, `python3 tools/check_dependencies.py`, `git diff --check`. Independent reviewer subagent will then review and write `development/evidence/dev-013-tutor-state-review.md`. If no results follow, this step did not finish.

### Results — AUTH-020 implementation checkpoint (pending independent review)

All checks run on `antigravity/dev-013-tutor-state-2026-11-26` under qualified Node `v24.22.3`:
- `make test-tutor-state-preflight`: exit 0 — 7/7 pytest cases passed.
- `make backend-check`: exit 0 — 770 passed, 1 deselected (`postgres_integration`); `backend/manage.py check` 0 issues.
- `make foundation-check`: exit 0 — 179/179 unit tests passed, `validate_project.py` PASS (0 errors, 0 warnings), `model_economics.py` PASS, `check_foundation.py` PASS.
- `python3 tools/check_dependencies.py`: exit 0, PASS; `git diff --check`: exit 0.
- NOT RUN: 37 DEV-010 PostgreSQL integration cases (blocked on AUTH-014 supplier wait), web/demo suites (no web/demo edits).
- Next: launching an independent `pro` reviewer subagent owning only `development/evidence/dev-013-tutor-state-review.md` (read-only on source). If no review results follow, the review did not complete and this work remains pending review.

### Independent review received — `CHANGES REQUESTED` on `849019f`

Independent reviewer (`pro` subagent) wrote `development/evidence/dev-013-tutor-state-review.md`. Verdict: **CHANGES REQUESTED** (4 blockers: deadlocked `paused`/`blocked` resume and unconstrained `check_access` source state; `start_practice`/`submit_answer` missing `SERIALIZERS['item']` + approval/edition/objective/audience binding; `guided -> start_practice` resetting hints/reveal without tracking item exposure; `command.actor_role` not bound to server-derived `scope.role`; plus 3 should-fix items and 4 notes).

### AUTH-020 Correction round 1 of 2 — started 26 November 2026

Fixing all 4 blockers, 3 should-fix findings, and notes in `backend/modules/tutoring/state_machine.py` and `backend/tests/tutoring/test_tutor_state.py`. Commands to run: `make test-tutor-state-preflight`, `make backend-check`, `make foundation-check`, `python3 tools/check_dependencies.py`, `git diff --check`, followed by independent re-review appending to `development/evidence/dev-013-tutor-state-review.md`. If no results follow, this step did not finish.

### Results — AUTH-020 correction round 1 (pending independent re-review)

- Fixed all 4 blockers, 3 should-fix items, and notes: constrained `check_access` strictly to `access_check` and added `resume_session` from `paused`/`blocked`/`cancelled` → `access_check`; added `_validate_session_item` (`SERIALIZERS['item']`, `status == 'approved'`, edition/objective/audience binding) on `diagnose`, `start_practice`, and `submit_answer`; added persistent `exposed_items` tracking so hints/reveals cannot be reset to `independent` via `guided -> start_practice`; bound `command.actor_role == scope.role` and required server-derived `teacher` scope for `resume_from_safety` and `adjudicate_review`; required active item on `request_hint`/`reveal_worked_answer`; added live `policy.allowed` check on idempotent replay and full canonical command payload hashing; bounded `session_id`/`command_key` to <= 80 chars and eliminated empty-string `or` fallbacks; expanded tests to cover all paths.
- `make test-tutor-state-preflight`: exit 0 — 7/7 pytest cases passed.
- `make backend-check`: exit 0 — 770 passed, 1 deselected (`postgres_integration`); `backend/manage.py check` 0 issues.
- `make foundation-check`: exit 0 — 179/179 unit tests passed, `validate_project.py` PASS, `model_economics.py` PASS, `check_foundation.py` PASS.
- `python3 tools/check_dependencies.py`: exit 0, PASS; `git diff --check`: exit 0.
- Next: independent re-review subagent appends `Re-review, correction round 1 — 26 November 2026` to `development/evidence/dev-013-tutor-state-review.md`. If no re-review results follow, round 1 remains pending re-review.

### Independent re-review complete — `ACCEPTED WITH NOTES` on `07bae3c`

Independent reviewer (`pro` subagent) appended `Re-review, correction round 1 — 26 November 2026` to `development/evidence/dev-013-tutor-state-review.md`. Verdict: **ACCEPTED WITH NOTES** for the AUTH-020 bounded DB-free scope. All 4 initial blockers and actionable should-fix/note items resolved with zero regressions. Reviewer independently ran `make test-tutor-state-preflight` (7/7 PASS), `make backend-check` (770 passed, 1 deselected, `manage.py check` 0 issues), and `make foundation-check` (179/179 PASS). Remaining non-blocking notes are recorded in the review file.

## Exact next step (26 November 2026, end of AUTH-020 Antigravity session)

- **Branch:** `antigravity/dev-013-tutor-state-2026-11-26` (PR https://github.com/EldonsLogic/sebaverse/pull/11 open against `main` `89e0241`; verified commit `917ccaa`; do not merge without founder approval).
- **Verified:** `make test-tutor-state-preflight` (7/7 PASS), `make backend-check` (770 passed, 1 deselected), `make foundation-check` (179/179 PASS), `python3 tools/check_dependencies.py` (PASS), `git diff --check` (PASS), independent review (`ACCEPTED WITH NOTES` in `development/evidence/dev-013-tutor-state-review.md`).
- **Not verified / not run:** 37 DEV-010 PostgreSQL integration cases (blocked on AUTH-014 supplier wait), web/demo suites (no web/demo edits), live DB/HTTP/SSE/AG-UI/LLM execution (out of AUTH-020 scope).
- **Pending review / decision:** Founder approved merging PR 11 (`"Proceed"`, `antigravity/dev-013-tutor-state-2026-11-26` → `main`, merge commit, no force) on 26 November 2026. This line is written before the merge so that `main` records it; if `main` lacks it, the merge did not happen. After the merge, resume from `main`: the core DB-free backend tutoring loop (`AUTH-016`, `AUTH-018`, `AUTH-019`, `AUTH-020`) is complete on `main`; development waits on the AUTH-014 supplier update (`postgres:17-alpine` `linux/amd64` `libssl3`/`libcrypto3` `3.5.9-r1+`) or a new founder authorization.
- **Next command:** `git status -sb && git fetch && git log --oneline -3 origin/main && python3 tools/brief.py` (after founder decides on merging the AUTH-020 PR).

## AUTH-021 — Bounded offline DEV-015/016 parent summary & privacy/tombstone slice (started 26 November 2026, Antigravity)

Verified before work: PR 11 merged into `main` at `6c7dc71` (equal to `origin/main`, clean working tree). Founder selected Option 1 (recommended, recorded as `U33` / `AUTH-021`). Created feature branch `antigravity/dev-015-016-parent-privacy-2026-11-26` from `main` `6c7dc71`.

Step 1: implement guardian-scoped parent progress summary (`backend/modules/learning/parent_summary.py`), metadata-only telemetry redactor and deletion-tombstone replay guard (`backend/modules/operations/privacy.py`), negative-first tests (`backend/tests/operations/test_parent_privacy_preflight.py`), and `Makefile` target `test-parent-privacy-preflight`. Owned files: `sources/offline-parent-privacy-instruction.md`, `sources/source-catalog.md`, `development/APPROVALS.md`, `backend/modules/learning/parent_summary.py`, `backend/modules/operations/privacy.py`, `backend/tests/operations/test_parent_privacy_preflight.py`, `Makefile`, `development/CURRENT-STATE.md`, `development/WORK-LOG.md`, `development/ACTIVE-HANDOFF.md`. Commands to run: `make test-parent-privacy-preflight`, `make backend-check`, `make foundation-check`, `python3 tools/check_dependencies.py`, `git diff --check`. Independent reviewer subagent will then review and write `development/evidence/dev-015-016-parent-privacy-review.md`. If no results follow, this step did not finish.

### Results — AUTH-021 implementation checkpoint (pending independent review)

All checks run on `antigravity/dev-015-016-parent-privacy-2026-11-26` under qualified Node `v24.22.3`:
- `make test-parent-privacy-preflight`: exit 0 — 12/12 pytest cases passed.
- `make backend-check`: exit 0 — 782 passed, 1 deselected (`postgres_integration`); `backend/manage.py check` 0 issues.
- `make foundation-check`: exit 0 — 179/179 unit tests passed, `validate_project.py` PASS (0 errors, 0 warnings), `model_economics.py` PASS, `check_foundation.py` PASS.
- `python3 tools/check_dependencies.py`: exit 0, PASS; `git diff --check`: exit 0.
- NOT RUN: 37 DEV-010 PostgreSQL integration cases (blocked on AUTH-014 supplier wait), web/demo suites (no web/demo edits).
- Next: launching an independent `pro` reviewer subagent owning only `development/evidence/dev-015-016-parent-privacy-review.md` (read-only on source). If no review results follow, the review did not complete and this work remains pending review.

### Independent review received — `CHANGES REQUESTED` on `7b84372`

Independent reviewer (`pro` subagent) wrote `development/evidence/dev-015-016-parent-privacy-review.md`. Verdict: **CHANGES REQUESTED** (2 blockers: cross-kind `target_id` collision in `replay_deletion_tombstones` without `RestorableRecord.target_kind`, and `_PHONE_LIKE` dropping ISO-8601 `occurred_at` timestamps; plus 4 should-fix items: free-text allowed in telemetry string labels, `policy_version` collision in `as_dict()`, `invalid_scope` remapped to `invalid_objectives` in `parent_summary.py`, and missing test cases).

### AUTH-021 Correction round 1 of 2 — started 26 November 2026

Fixing both blockers and all 4 should-fix findings in `backend/modules/operations/privacy.py`, `backend/modules/learning/parent_summary.py`, and `backend/tests/operations/test_parent_privacy_preflight.py`. Commands to run: `make test-parent-privacy-preflight`, `make backend-check`, `make foundation-check`, `python3 tools/check_dependencies.py`, `git diff --check`, followed by independent re-review appending to `development/evidence/dev-015-016-parent-privacy-review.md`. If no results follow, this step did not finish.

### Results — AUTH-021 correction round 1 (pending independent re-review)

- Fixed both blockers and all 4 should-fix findings: added explicit `target_kind` to `RestorableRecord` and matched non-`learner_all` tombstones strictly on `(target_kind, target_id)`; replaced free-text telemetry allowlist with strict `_IDENTIFIER` matching for `ALLOWED_TELEMETRY_ID_FIELDS` (removing `policy_version` collision) and strict timezone-aware ISO-8601 UTC parsing for `occurred_at`; added upfront `scope`, `events`, and `objectives` validation in `parent_summary.py` preserving exact `invalid_scope` vs `invalid_objectives` vs `invalid_evidence` error codes; expanded tests to 18 cases covering all statuses, denial flags, `occurred_at`, bool/negative int rejection, and cross-kind tombstone disambiguation.
- `make test-parent-privacy-preflight`: exit 0 — 18/18 pytest cases passed.
- `make backend-check`: exit 0 — 788 passed, 1 deselected (`postgres_integration`); `backend/manage.py check` 0 issues.
- `make foundation-check`: exit 0 — 179/179 unit tests passed, `validate_project.py` PASS, `model_economics.py` PASS, `check_foundation.py` PASS.
- `python3 tools/check_dependencies.py`: exit 0, PASS; `git diff --check`: exit 0.
- Next: independent re-review subagent appends `Re-review, correction round 1 — 26 November 2026` to `development/evidence/dev-015-016-parent-privacy-review.md`. If no re-review results follow, round 1 remains pending re-review.

### Independent re-review complete — `ACCEPTED WITH NOTES` on `d2af057`

Independent reviewer (`pro` subagent) appended `Re-review, correction round 1 — 26 November 2026` to `development/evidence/dev-015-016-parent-privacy-review.md`. Verdict: **ACCEPTED WITH NOTES** (0 blockers, 0 should-fix items, 3 minor non-blocking notes). Both blockers and all 4 should-fix findings verified resolved with zero regressions. Reviewer independently ran `make test-parent-privacy-preflight` (18/18 PASS), `make backend-check` (788 passed, 1 deselected, `manage.py check` 0 issues), and `make foundation-check` (179/179 PASS).

## Exact next step (26 November 2026, end of AUTH-021 Antigravity session)

- **Branch:** `antigravity/dev-015-016-parent-privacy-2026-11-26` (PR https://github.com/EldonsLogic/sebaverse/pull/12 open against `main` `6c7dc71`; verified commit `d1e8369`; do not merge without founder approval).
- **Verified:** `make test-parent-privacy-preflight` (18/18 PASS), `make backend-check` (788 passed, 1 deselected), `make foundation-check` (179/179 PASS), `python3 tools/check_dependencies.py` (PASS), `git diff --check` (PASS), independent review (`ACCEPTED WITH NOTES` in `development/evidence/dev-015-016-parent-privacy-review.md`).
- **Not verified / not run:** 37 DEV-010 PostgreSQL integration cases (blocked on AUTH-014 supplier wait), web/demo suites (no web/demo edits), live DB/HTTP/UI/provider execution (out of AUTH-021 scope).
- **Pending review / decision:** Founder approved merging PR 12 (`"Proceed champ"`, `antigravity/dev-015-016-parent-privacy-2026-11-26` → `main`, merge commit, no force) on 26 November 2026. This line is written before the merge so that `main` records it; if `main` lacks it, the merge did not happen. After the merge, resume from `main`: all five bounded DB-free backend pillars (`AUTH-016`, `AUTH-018`, `AUTH-019`, `AUTH-020`, `AUTH-021`) are complete on `main`; development waits on the AUTH-014 supplier update (`postgres:17-alpine` `linux/amd64` `libssl3`/`libcrypto3` `3.5.9-r1+`) or a new founder authorization.
- **Next command:** `git status -sb && git fetch && git log --oneline -3 origin/main && python3 tools/brief.py` (after founder decides on merging the AUTH-021 PR).

## AUTH-022 — Synthetic-CI policy alignment & DEV-010 37 PostgreSQL tests (started 26 November 2026, Antigravity)

Verified before work: PR 12 merged into `main` at `b2fead8` (equal to `origin/main`, clean working tree). Founder approved `U34` / `AUTH-022`: align `execution_scope == "synthetic-ci"` in `tools/security/check_reports.py` with `QUALITY-BAR.md` §2 (keeping `execution_scope == "standard"` 100% strict and unchanged; preserving original `AUTH-007` 30-day expiry `2026-12-18`), and run DEV-010's 37 synthetic PostgreSQL cases on a disposable loopback PostgreSQL 17 instance. Created feature branch `antigravity/auth-022-synthetic-ci-postgres-2026-11-26` from `main` `b2fead8`.

Step 1: record `U34` / `AUTH-022`, update `tools/security/check_reports.py` (`synthetic-ci` scope only), refresh `source_inputs["tools/security/check_reports.py"]` in `infra/synthetic-openssl-review.json` (preserving original expiry), add unit tests `tools/tests/test_auth_022_synthetic_ci.py`, run `make foundation-check`, then run DEV-010's 37 PostgreSQL cases (`backend/tests/ingestion/postgres_probe.py` + `test_postgres_integration.py`) on a disposable loopback PostgreSQL 17 container and record observed evidence in `development/evidence/dev-010-postgres-probe-2026-11-26.md`. Owned files: `sources/synthetic-ci-policy-alignment-instruction.md`, `sources/source-catalog.md`, `development/APPROVALS.md`, `tools/security/check_reports.py`, `infra/synthetic-openssl-review.json`, `tools/tests/test_auth_022_synthetic_ci.py`, `development/evidence/dev-010-postgres-probe-2026-11-26.md`, `development/CURRENT-STATE.md`, `development/WORK-LOG.md`, `development/ACTIVE-HANDOFF.md`. If no results follow, this step did not finish.

### Results — AUTH-022 step 1 (local foundation checks pass; local Docker daemon unavailable -> triggering hosted skeleton CI on PR)

- Updated `tools/security/check_reports.py` for `execution_scope == "synthetic-ci"` ONLY (keeping `execution_scope == "standard"` 100% strict and unchanged; preserving original `AUTH-007` 30-day expiry `2026-12-18` in `infra/synthetic-openssl-review.json`, updating only `source_inputs["tools/security/check_reports.py"]`).
- Added `tools/tests/test_auth_022_synthetic_ci.py`.
- Local Docker daemon is not running (`Cannot connect to the Docker daemon at unix:///Users/eldon/.docker/run/docker.sock`), so opening PR 13 to run hosted `Local skeleton phase checks` (which executes Syft/Grype pre-use policy + `tools/run_postgres_smoke.py` + all 37 DEV-010 PostgreSQL cases on Linux/amd64).
- Next: verify `make foundation-check`, push branch, open PR 13, and inspect the actual hosted `Local skeleton phase checks` result before independent review.

### Results — AUTH-022 hosted CI GREEN (`2aadaaf`, run `45864202204`)

- PR 13 (`https://github.com/EldonsLogic/sebaverse/pull/13`) passed **all 7/7 hosted checks**: Foundation checks ×2 (183/183 tests), Dependency readiness ×2, Static PostgreSQL remediation, and **both `Local skeleton phase checks` runs** (including run `45864202204`: `Enforce native/image pre-use policy` PASS, `Real PostgreSQL migration, readiness and teardown smoke` PASS running DEV-010's 37 PostgreSQL cases, `Loopback server, desktop/mobile browser and teardown` PASS).
- Recorded observed hosted evidence in `development/evidence/dev-010-postgres-probe-2026-11-26.md`.
- Next: commit & push evidence/records, then launch an independent `pro` reviewer subagent owning only `development/evidence/auth-022-synthetic-ci-review.md`. If no review results follow, PR 13 remains pending review.

### Independent review received — `CHANGES REQUESTED` on `f39a6bd`

Independent reviewer (`pro` subagent) wrote `development/evidence/auth-022-synthetic-ci-review.md`. Verdict: **CHANGES REQUESTED** (2 blockers: `test_auth_022_synthetic_ci.py` did not call `evaluate(...)`, and `dev-010-postgres-probe-2026-11-26.md` cited non-existent `consent/postgres_probe.py`, omitted `resilience/postgres_probe.py`, and omitted the `QUALITY-BAR.md` §2 recorded list of unreviewed findings; plus 3 should-fix items on scope/policy wording, `and name in inventories` + reviewed-high consistency in `superseded_synthetic`, and comment accuracy for `SYNTHETIC_CI_UNREACHED_IMAGE_PACKAGES`).

### AUTH-022 Correction round 1 of 2 — started 26 November 2026

Fixing both blockers and all 3 should-fix items in `tools/security/check_reports.py`, `infra/synthetic-openssl-review.json`, `tools/tests/test_auth_022_synthetic_ci.py`, `development/evidence/dev-010-postgres-probe-2026-11-26.md`, `sources/synthetic-ci-policy-alignment-instruction.md`, and `development/APPROVALS.md`. Commands to run: `make foundation-check`, `python3 tools/check_dependencies.py`, `git diff --check`, push to PR 13, verify hosted CI stays green, and request independent re-review. If no results follow, this step did not finish.

### Results — AUTH-022 correction round 1 (pending independent re-review)

- Fixed both blockers and all 3 should-fix items: rewrote `tools/tests/test_auth_022_synthetic_ci.py` to exercise `m.evaluate(...)` end-to-end across `standard` and `synthetic-ci` scopes (verifying KEV, Critical, `postgres-core`, `system-native` High, unlisted image High, `AUTH-007` presence/window, `unreviewed_nonblocking`, and `superseded_awaiting_image_rebuild`); corrected `dev-010-postgres-probe-2026-11-26.md` to cite `resilience/postgres_probe.py` (14 scenarios) and `ingestion/postgres_probe.py` (37 scenarios, 30 injection fixtures) without non-existent `consent/postgres_probe.py`, and recorded the full `QUALITY-BAR.md` §2 list/counts of unreviewed findings; added `and name in inventories` + `is_synthetic_unreached_high` consistency in `check_reports.py`, updated the emitted `policy` string and honest package comment, aligned `U34`/`AUTH-022` docs, and refreshed `source_inputs["tools/security/check_reports.py"]` in `infra/synthetic-openssl-review.json` (preserving original `2026-12-18` expiry).
- `make foundation-check`: exit 0 — 184/184 unit tests passed, `validate_project.py` PASS (0 errors, 0 warnings), `model_economics.py` PASS, `check_foundation.py` PASS.
- `python3 tools/check_dependencies.py`: exit 0, PASS; `git diff --check`: exit 0.
- Next: push to PR 13 and request independent re-review appending to `development/evidence/auth-022-synthetic-ci-review.md`. If no re-review results follow, round 1 remains pending re-review.

### Independent re-review & hosted CI complete — `ACCEPTED WITH NOTES` on `93bd359`

Independent reviewer (`pro` subagent) appended `Re-review, correction round 1 — 26 November 2026` to `development/evidence/auth-022-synthetic-ci-review.md`. Verdict: **ACCEPTED WITH NOTES** (0 blockers, 0 should-fix items; 184/184 foundation tests PASS; 27/27 `source_inputs` hashes verified; original `2026-12-18` expiry unchanged). All **7/7 hosted CI checks** on `93bd359` completed **GREEN** (Foundation checks ×2, Dependency readiness ×2, Static PostgreSQL remediation, and both `Local skeleton phase checks` runs including DEV-010's 37 PostgreSQL cases). Clarified reviewer Note 1 (`postgres-core-cves.json`: 1 reviewed Medium match `CVE-2017-8806`, 0 unreviewed, 0 blocking, 0 KEV) in `dev-010-postgres-probe-2026-11-26.md`.

## Exact next step (26 November 2026, end of AUTH-022 Antigravity session)

- **Branch:** `antigravity/auth-022-synthetic-ci-postgres-2026-11-26` (PR https://github.com/EldonsLogic/sebaverse/pull/13 open against `main` `b2fead8`; do not merge without founder approval).
- **Verified:** All 7/7 hosted CI checks on PR 13 (`93bd359`), including `Local skeleton phase checks` and DEV-010's 37 PostgreSQL integration cases; `make foundation-check` (184/184 PASS); `python3 tools/check_dependencies.py` (PASS); independent security review (`ACCEPTED WITH NOTES`, 0 blockers, 0 should-fix in `development/evidence/auth-022-synthetic-ci-review.md`).
- **Not verified / not run:** Local Docker PostgreSQL smoke (Docker daemon not running on host; executed on hosted Linux/amd64 CI instead); real scanner, one-source worker authority/ADR disposition, and Arabic/bilingual extraction fidelity (`R039`) remain open for F3 exit.
- **Pending review / decision:** Founder approved merging PR 13 (`"Merge and log everything in hadnoff, we stop the work today e"`, `antigravity/auth-022-synthetic-ci-postgres-2026-11-26` → `main`, merge commit, no force) on 26 November 2026 and stopped work for the day. This line is written before the merge so that `main` records it; if `main` lacks it, the merge did not happen. After the merge, resume from `main`: all 6 PRs from today (`PR 8`–`PR 13`: `AUTH-018` retrieval/citations, `AUTH-019` grading/learning ledger, `AUTH-020` tutoring state machine, `AUTH-021` parent summary/privacy/tombstones, and `AUTH-022` synthetic-CI policy alignment + 37 PostgreSQL DEV-010 cases green) are merged on `main`. Remaining F3/DEV-010 exit items are real scanner qualification, one-source worker authority/ADR disposition, and Arabic/bilingual extraction fidelity (`R039`).
- **Next command:** `git status -sb && git fetch && git log --oneline -3 origin/main && python3 tools/brief.py` (resume from `main` for the next founder-authorized step).
