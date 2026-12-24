# Account display synchronization — 21 December 2026

Latest checkpoint: client implementation and independent review passed locally; publication and exact-source CI are next. Contract: ../../account-session-sync-contract.md. Requirements R023/R025/R067/R075; bounded synthetic DEV-013/DEV-014 slice. This record supersedes the plan-only status in earlier handover notes.

The two-tab audit observed an old lesson staying visible after a peer changed accounts; it did not establish a server-side ownership bypass. The client now uses validated fixed BroadcastChannel events to retire stale delivery epochs before logout dispatch. Leaving a page clears lesson/source/credentials/uncertain retry UI synchronously. Returning requires fresh bootstrap plus authorized listing and, for a selected saved attempt, current progress. A draft restores only at the same resource/progress/revision; pending operations restore no submitted input. Channel failure explicitly refuses account display.

## Validation and independent review

Root ran the final built bundle through 34 routed browser groups, including real same-context tabs and simulated lifecycle handlers. The existing 16 groups remain. There are 27 bounded Chromium accessibility states and computed text contrast minimum6.06:1; keyboard paths and four RTL widths remain checked. Mobile and desktop screenshots of rechecking, failed recovery and unsupported channel were inspected. Raw ignored output: work/account-alpha-browser/results.json and PNGs. Source/output hashes and exact checks: local-result.json.

A disjoint worker authored browser cases; root owned controller/catalogue and ran checks. Independent available read-only AI reviewer accepted the plan, required strict string validation and submitted-input clearing, rechecked the fixes and accepted the final targeted tests. Opus plan request timed out without advice, so no Opus review is claimed. The final targeted suite passed34/34. Alpha tests367 passed; account build/typecheck and documentation/foundation checks passed. An initial attempted npm build script name did not exist; the owning make account-alpha-build target passed. No product failure was hidden by that command correction.

## Scope and remaining limits

Browser APIs are routed fakes; earlier real HTTP/PostgreSQL evidence remains separate. Actual BFCache restoration, a manual screen reader audit and combined real-browser/database journey have not run. Lifecycle events can be missed on mobile. Concurrent login/logout cookie ordering is not atomic; aborting fetch does not guarantee cancellation of Set-Cookie. Existing backend authority remains required. No dependency, backend/schema, provider, native policy, held runner, pin, security threshold, deployment, merge or qualification change.

Next: publish the reviewed source to this feature branch/draft PR, verify its remote SHA and inspect unchanged standard CI. Keep the anonymous Mac preview in memory mode.

## Published source
Reviewed implementation ceb3bc428d900ad3e87d7add9ba1b91c1ab8912d is pushed and remote verified in draft PR71 (https://github.com/EldonsLogic/sebaverse/pull/71), stacked on PR70. Four foundation/dependency checks are green; two skeleton runs50862378606/50862440653 are pending. Next: inspect those exact-source results before accepting runtime. A separate preparation-only combined browser/backend proposal is being documented without workflow or execution changes.

## Exact-source CI outcome
Source ceb3bc428d900ad3e87d7add9ba1b91c1ab8912d passed all six standard checks. Inspected run50862378606: real PostgreSQL three tests in40.03seconds, 28 top-level account cases including four HTTP checks, DB-free2220 passed/3 deselected, and successful task-owned teardown. Separate Linux routed browser suite34/34 with27 accessibility states and contrast minimum6.06:1. Hashed receipts and six run IDs: runtime-outcome.json. This supersedes pending CI above.

Next boundary: existing account functionality meets its scoped contract; a combined real-browser/PostgreSQL journey is still unproven. Preparation-only proposal and cached runtime evidence are in ../account-browser-backend-proposal-2026-12-21/. Installing/running the browser while the database fixture exists changes the current execution boundary and remains unactivated.

Independent closing review accepted these records after checking all four backend receipt hashes and the browser receipt hash/counts. The separate combined-proof proposal and cached runtime assessment were also reviewed as preparation only. Closing records will be pushed on the same draft PR; no implementation changed after the tested source.

## Next permitted preparation in progress
Active branch codex/browser-runtime-receipt-2026-12-21 from closing94c3f48. Contract: ../../browser-runtime-receipt-contract.md. A small read-only observer will record the Linux browser executable/mapped-file evidence from the browser the unchanged suite already runs after database teardown. This does not activate the combined proof. Source/tests and actual receipt review are pending.

## Latest preparation result
Browser observation source4549c60 passed all six checks in draft PR72; independent review accepted its actual Linux metadata. Active branch remains codex/browser-runtime-receipt-2026-12-21. Read ../browser-runtime-receipt-2026-12-21/README.md for the current outcome and next boundary. Earlier in-progress observation status is superseded.

## Current next source-preparation unit
On the founder’s further proceed instruction, active branch is codex/combined-browser-proof-preparation-2026-12-21 from green a42da9d. The new contract ../../combined-browser-proof-preparation-contract.md permits an unwired browser journey library and hermetic tests only; actual combined execution stays unactivated. Preview5175 was restored and184 anonymous browser checks passed.

## Current authorized reporting unit
Active branch codex/operator-usage-report-2026-12-22 from pushedfb9f641. Read ../../operator-usage-report-contract.md. Sourcefe18350 passed6/6; closing records are pushed. The new unit is an offline private aggregate token/spend report using the existing operator ledger; no new calls, counter reset or real-data activation.


## Current combined integration checkpoint
Draft PR75 sourcee4488e081e6c415ef9aa56572d2f139b70ba1aa6 is pushed and remote verified. The earlier agent-added overlap approval hold was corrected after independent reassessment; the adopted CI browser is test tooling. Existing final-host gates remain binding after the reordered install. Actual combined runtime is pending; current outcome/next action: ../account-browser-integration-2026-12-22/README.md.
