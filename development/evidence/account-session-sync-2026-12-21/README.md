# Account display synchronization — 21 December 2026

Latest checkpoint: client implementation and independent review passed locally; publication and exact-source CI are next. Contract: ../../account-session-sync-contract.md. Requirements R023/R025/R067/R075; bounded synthetic DEV-013/DEV-014 slice. This record supersedes the plan-only status in earlier handover notes.

The two-tab audit observed an old lesson staying visible after a peer changed accounts; it did not establish a server-side ownership bypass. The client now uses validated fixed BroadcastChannel events to retire stale delivery epochs before logout dispatch. Leaving a page clears lesson/source/credentials/uncertain retry UI synchronously. Returning requires fresh bootstrap plus authorized listing and, for a selected saved attempt, current progress. A draft restores only at the same resource/progress/revision; pending operations restore no submitted input. Channel failure explicitly refuses account display.

## Validation and independent review

Root ran the final built bundle through 34 routed browser groups, including real same-context tabs and simulated lifecycle handlers. The existing 16 groups remain. There are 27 bounded Chromium accessibility states and computed text contrast minimum6.06:1; keyboard paths and four RTL widths remain checked. Mobile and desktop screenshots of rechecking, failed recovery and unsupported channel were inspected. Raw ignored output: work/account-alpha-browser/results.json and PNGs. Source/output hashes and exact checks: local-result.json.

A disjoint worker authored browser cases; root owned controller/catalogue and ran checks. Independent available read-only AI reviewer accepted the plan, required strict string validation and submitted-input clearing, rechecked the fixes and accepted the final targeted tests. Opus plan request timed out without advice, so no Opus review is claimed. The final targeted suite passed34/34. Alpha tests367 passed; account build/typecheck and documentation/foundation checks passed. An initial attempted npm build script name did not exist; the owning make account-alpha-build target passed. No product failure was hidden by that command correction.

## Scope and remaining limits

Browser APIs are routed fakes; earlier real HTTP/PostgreSQL evidence remains separate. Actual BFCache restoration, a manual screen reader audit and combined real-browser/database journey have not run. Lifecycle events can be missed on mobile. Concurrent login/logout cookie ordering is not atomic; aborting fetch does not guarantee cancellation of Set-Cookie. Existing backend authority remains required. No dependency, backend/schema, provider, native policy, held runner, pin, security threshold, deployment, merge or qualification change.

Next: publish the reviewed source to this feature branch/draft PR, verify its remote SHA and inspect unchanged standard CI. Keep the anonymous Mac preview in memory mode.
