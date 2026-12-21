# Current checkpoint — 21 December 2026

- Active branch: `codex/synthetic-account-ui-2026-12-20`; draft PR69 stacked on PR68 (backend). PR67 is its saved-progress baseline. Preserve untracked `.claude/`. No merge/main/force push.
- Saved-progress source `93f8547be8a97133b84c362a5f540dcd2cf6c114` is remote verified and all six standard push/PR checks passed. Complete alpha snapshots and atomic PostgreSQL storage preserve hints, assistance, summaries, navigation, replay and durable revisions.
- Actual gated PostgreSQL: two tests passed, including the new probe asserting 19 completed recovery/rollback/replay/expiry/source/capacity/migration cases. Runtime and teardown pass. Independent closing review accepted this synthetic process-restart slice; account/cross-device durability remains unfinished. Evidence: evidence/saved-progress-2026-12-20/.
- Local checks: backend 2,175 passed/16 skipped; alpha 336, tools 211, browser 184 passed at four widths; screenshots inspected. CI DB-free: 2,189 passed/2 deselected. Build/typecheck/migration/system/docs checks pass. No standalone per-case runtime JSON receipt was saved; passing hook asserts the reviewed 19-case result.
- First source1dcfa48 CI stopped on settings-source binding. Narrow independent review justified updating only six settings hashes/evidence locators; all prior dates, dispositions, conditions and thresholds unchanged. Native/image gate then passed.
- Mac preview last verified at loopback5175 in memory mode; no new database/model install or API calls. Explicit PostgreSQL option is runtime verified in disposable synthetic CI. Sessions remain temporary (30 minutes).
- Recommended next: reviewed authenticated learner-session integration and resume journey. No account activation, real learners, upload/scanner/parser/F3/F4/F5, deployment, extra paid cohort or model app activation is approved by this slice. Existing consumed grants remain consumed.
- Closing records follow the tested source; inspect their normal CI separately. Full history remains in WORK-LOG/Git; current scope contract: saved-progress-contract.md.

## Authenticated backend baseline
Source `a30caa44` and closing `35ed1a6` are pushed in draft PR68, each with six green checks. All 27 real PostgreSQL account/session/recovery/race cases passed. Root owned API/settings/service; disjoint workers owned storage and runtime tests; available independent AI review accepted the source and outcome. Evidence: `evidence/authenticated-resume-2026-12-20/`.

## Latest checkpoint — Arabic account UI
Active branch: `codex/synthetic-account-ui-2026-12-20`; draft PR69 on PR68. Published source `842bede31afeecb54134a0be3df38c456172b47a` is remote verified and all six CI checks passed. Actual Linux PostgreSQL: three tests passed in 39.27 seconds, including 27 account cases; routed browser: 15 groups. Successful teardown. Independent closing review accepted these bounded claims.

A reviewed loading-state refinement is ready: visible status and busy list, duplicate selection blocked, logout available; local routed suite now 16 groups. Prior root checks remain: backend 2,198 passed/17 skipped, alpha 359, tools 211, anonymous browser 184, builds/typecheck/docs pass. Evidence: `evidence/account-alpha-ui-2026-12-21/`. Next: publish the refinement and follow its exact head's six CI checks. Browser mocks and actual backend PostgreSQL remain separate proofs; a combined browser/PG journey has not run. Real-account, provider, deployment, merge and phase holds remain. Mac preview is memory mode on 5175.
