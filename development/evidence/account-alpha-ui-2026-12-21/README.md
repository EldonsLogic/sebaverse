# Arabic synthetic account screens

A pre-provisioned fake learner can sign in, pick an authorized lesson resource, resume hints/answers/summary, return to the list and sign out. The dedicated account build shares the existing teaching presentation; anonymous alpha remains separate. The original 30-minute attempt deadline and terminal expiry/generation policy remain. Contract: ../../account-alpha-ui-contract.md.

## Verification

Root ran 2,198 backend tests (17 skipped), 359 alpha tests, 211 tools tests, typecheck, main/anonymous/account builds and document/foundation checks. Anonymous browser regression: 184 checks. Routed account browser: 15 scenario groups at 360/390/768/1440 pixels, including logout uncertainty, stale bootstrap, A-to-B late responses, actual backend error aliases, CSRF refresh failure, exact command retry, hints and summary reload. These UI checks use deterministic authored service views and mocked APIs; they do not execute PostgreSQL. The separate backend source a30caa44 passed all 27 actual PostgreSQL account/session cases (see ../authenticated-resume-2026-12-20/). A combined real-browser-plus-PostgreSQL journey has not run.

Root inspected phone login, hint and logout-error screenshots and desktop list and summary screenshots. Explicit keyboard order, RTL overflow and 44-pixel button targets pass. Computed text contrast on the new login/list/error screens ranges from a minimum of 6.06:1 to 7.13:1; this is a bounded contrast check, not a full accessibility audit or screen-reader test. Account JavaScript/CSS/logo total approximately 85.39 KB compressed. Screenshot hashes and source hashes are in checks.json; original local screenshots/results/logs stay in ignored work/account-alpha-browser/ and work/authenticated-resume/.

## Review and corrections

Disjoint real workers extracted the shared presentation, built strict account transport and authored browser tests. The available independent AI reviewer found a blocking error-code mismatch: three actual account denial codes would have left the old view visible. Corrected, tested and re-reviewed. The final review found no blocker once the final browser target passed. Opus was signed out; no Opus or human review is claimed. Root also removed redundant navigation and retained content-review labels.

The existing skeleton workflow now builds and runs the routed UI checks after PostgreSQL teardown and the existing browser installation. Its triggers, permissions, supplier pins, pre-use order and thresholds are unchanged. Only authored synthetic screenshots and bounded UI results are added to artifacts. Remote CI is pending the source push.

## Use and limits

`make account-alpha-build` builds only the dedicated account bundle. `make account-alpha-serve` requires explicit qualified loopback PostgreSQL, an independent environment secret and pre-provisioned marked synthetic accounts; it does not install or provision them. It uses port 5175, so stop the owned anonymous preview first if choosing this mode. The Mac preview remains anonymous memory mode. `make test-account-alpha-ui` runs the account API and routed UI checks using the already-installed browser. No signup, real learner activation, email, model calls, new dependencies, local database/model installation, spending, deployment or PR merge occurred. Existing upload and phase holds remain.

## Published checkpoint and loading refinement

Source `842bede31afeecb54134a0be3df38c456172b47a`, draft PR69 on PR68, passed all six push/PR checks. Actual Linux run50783103889 passed three PostgreSQL tests in39.27seconds and all15 routed browser groups, followed by successful teardown. Artifact hashes: runtime-outcome.json. The available independent closing reviewer verified the source/log linkage and bounded claims.

A small follow-on usability correction adds a visible loading announcement and busy state during lesson selection while retaining logout access. Its held-request browser case proves duplicate selection is blocked and loading clears on completion. Independent review found no blocker. This raises the current local routed suite to16 groups; those new source hashes and screenshots are recorded separately from the prior15-group CI result. Its remote CI is pending publication. No browser/database gate timing changed.

Loading refinement source `91462e42c511d6b5605e7e2dda1d601a13547093` also passed all six checks. Linux run50784708155 reports three PostgreSQL passes in45.13seconds and all16 routed UI groups. This supersedes its earlier pending status; no account/phase activation follows.
