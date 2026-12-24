# Integrated tutoring checkpoint · 24 December 2026

DEV-013 and DEV-014 synthetic verification, R023/R025/R041/R067/R075. A fragmented review could miss lost hints, duplicate submissions or a summary visible to another account. Budget one integration candidate and its ordinary checks. Scope stays within the existing account and source-recovery contracts.

## What to try

Use the project’s existing Python 3.12 environment and reviewed Node toolchain. Run `make alpha-build` then `make alpha-serve` and open http://127.0.0.1:5175/ on the same computer. Use invented questions only.

1. Choose fractions, request a hint or ask «ليه المقام ما بيتجمعش؟», then complete the guided question.
2. Try the follow-up exercise. Compare the assistance labels on the two summary rows.
3. Return to the lesson list and try melting. Compare the new situation with the guided prediction and reason.

The default preview uses scripted lesson sources and 30-minute process memory. Restarting the preview clears progress. Authenticated saved progress is exercised separately with synthetic accounts in the disposable PostgreSQL CI environment. Do not use real learner information.

## Review map

The main baseline is `84d25dfd5e52d8c24f7c68df26e27e7c94ec60c9`. At preflight, every head in [draft-heads.json](draft-heads.json) was an ancestor of local `0bb85ff2986dcc8e79b84bf41897fe16cabf6303`. Each draft targets the preceding branch, starting with PR53 against main. The history contains 95 commits above main before this checkpoint. The six files after PR77 are closing records only.

| Drafts | What to review |
| --- | --- |
| 53–64 | Provider adapters, budgets and isolated synthetic evaluations |
| 65–66 | CI evidence, model comparison and database build repairs |
| 67–71 | Saved progress, account isolation, Arabic screens, restart and cross-tab behavior |
| 72–74 | Browser environment evidence, browser test library and private operator reporting |
| 75–77 | Combined browser and database journey, diagnostic history and source permissions |

The new Makefile entry includes the seven action-capture cases in the standard account suite. Existing tests and limits remain in force. Review the aggregate change before any merge, including workflow and infrastructure differences against main. Merging this tip would include the underlying branches. No separate merge is implied. Historical failures remain in [the source proof](../account-source-resume-proof-2026-12-22/README.md).

## Acceptance

Require both ordinary CI events on the same candidate, matching account, HTTP, browser and teardown receipts, and independent outcome review. Verify hint, deadline, full view, source restrictions, relogin summary, replay and owner isolation. A successful rehearsal covers the authored synthetic flows only. Provider admission, uploads, deployment and phase decisions remain separate.

## Local verification

Both builds, TypeScript and Django checks passed. The backend suite passed 2,362 tests, skipped 14 and deselected three database integration tests. The account target passed 41 runtime tests, 203 browser protocol tests, the API contract, 34 routed interface scenarios and 27 accessibility checks. The Arabic 360 px hint screen was inspected. Routed fixtures simulate account responses. Local PostgreSQL was left untouched.

Review note: the aggregate diff against main has six whitespace warnings inherited from earlier commits (two test files, a historical patch and a license notice). The integration delta passes its own whitespace check. Historical evidence and notices were preserved.

## Local preview correction

The first full lesson walkthrough reached 117 checks, then timed out after seven seconds opening a second tab during lesson switching. One idle connection on the single-threaded anonymous preview delayed a separate GET by 5.21 seconds. This reproduced a source of delay, without establishing the exact cause of that browser timeout.

The preview now gives a connection 250 ms to begin sending bytes before releasing it. The existing five-second active socket timeout stays in place. A local repeat of the idle-connection check returned HTTP 200 in 0.178 seconds. A request sending its first byte immediately and the rest 600 ms later also returned 200. Two socket tests cover idle release and preservation of the first byte and active timeout. Several idle sockets can still add delay. The separate account launcher is unchanged.

Final local walkthrough passed all 184 checks at the existing deadlines. The 213 foundation tests passed. Independent AI review found no blockers in the integration delta or first-byte guard. The full draft history has not received a new line-by-line audit.

## First integrated CI result and exact upgrade

Draft PR78 source 15507915fbbe3e5e6607d265e7ce73eb071c23dc passed four of six checks. Both [push](https://github.com/EldonsLogic/sebaverse/actions/runs/51633141997) and [PR](https://github.com/EldonsLogic/sebaverse/actions/runs/51633158058) passed 2,375 database-free tests with one skip and three deselections. Both correctly stopped before installation at the exact Ubuntu version check. No new restart result was produced.

DEV-006 / AUTH-003 covers ordinary synthetic CI upgrades. To keep database tests on reviewed packages, budget one six-package upgrade candidate. Both simulations proposed the same installed 2.39-0ubuntu8.12 to 2.39-0ubuntu8.14 upgrade. The previous approval specified 2.39-0ubuntu8.13. The six names and copyright hashes are unchanged. Same-version reinstall is disabled because AUTH-012 is version-specific. No new exceptions, source rebindings, threshold changes or changes to the installer.

Verified Ubuntu's [Noble updates InRelease](https://archive.ubuntu.com/ubuntu/dists/noble-updates/InRelease) dated 24 December using the existing Ubuntu archive key. The signed main/binary-amd64/Packages.xz hash matched the index retrieved by hash. Both candidate/download receipt pairs were hash-linked. All six glibc records matched the signed package names, versions, paths, architectures and SHA-256 values. Both sets of retained notice bytes matched the existing copyright file. Raw packages were absent from the retained artifacts. The installer must independently rehash fresh package and notice bytes before use. [Exact comparison and run identifiers](ci-outcome.json).

The isolated proposal passed 18 synthetic tests. The actual repository passed 25 focused native tests including the upgrade-only regression. A new candidate must pass all existing checks before acceptance. Stop on any new refusal.

## Integrated result on 24 December

Draft PR78 at `c0f97d3c619e05b25497cf065f8221a81a3d1a91` is held at five of seven checks. Both jobs verified the exact six Ubuntu upgrades, passed the pre-use security gate and completed scoped teardown. Each passed 2,375 database-free tests with one skip and three deselections. Neither produced a successful browser recovery receipt.

- [Push 51634360213](https://github.com/EldonsLogic/sebaverse/actions/runs/51634360213) stopped reading the source GET body after restart. PostgreSQL suite 2 passed and 1 failed in 42.23 seconds.
- [PR 51634370855](https://github.com/EldonsLogic/sebaverse/actions/runs/51634370855) stopped reading the first lesson start POST body before the restart request. PostgreSQL suite 2 passed and 1 failed in 50.62 seconds.

Both responses passed status 200 and JSON content-type checks before the test attempted to read the body. The coordinator sets the restart label before waiting for the request and the browser_journey label after acknowledging restart. The root cause and learner impact are unknown. Later CI browser suites were skipped. The local 184-check preview uses memory. PR77's prior green synthetic result remains separate.

**Recommended decision** — Authorize one independently reviewed test-only extension of bounded browser capture to the exact lesson start POST and progress-specific source GET, with offline tests and one ordinary push to PR78. Preserve original request identity, 16 KiB limit, timeouts, duplicate rejection, cleanup, and direct access-denial checks. Instrumentation may affect timing. Alternatively keep the draft held at no further CI cost.

Detailed run IDs and hashes in [upgrade-outcome.json](upgrade-outcome.json). Independent AI review supports the hold and proposed scope.

### Lesson response verification, 24 December

DEV-013/014. Founder approved the test repair and one fresh CI round. Starting at 21e7bdf, the browser harness captures the exact start POST and progress-specific source GET using the same bounded clone as action POST. The app receives its original response. The direct owner and denial checks still use their own HTTP responses. The product, fixture, workflow, deadlines and 16 KiB bound are unchanged.

Root owned the harness and stream tests. A separate worker updated the journey mocks. A stalled start exposed a missing release on interruption. The timeout path now shares idempotent cleanup with normal completion. All 215 protocol tests passed, including the existing real timeout regression. An independent AI reviewer repeated the 215 checks and approved one push. In intercepted Chrome, eight requests produced eight exact byte matches and restored fetch. The alpha suite passed 500 tests. Live restart and database verification require the fresh CI receipts.

## Integrated result on 24 December

All six checks passed on `070c67dba136066b61c0ee0c81d6d8b8e83ae2f7` following one push. [Push 51636952125](https://github.com/EldonsLogic/sebaverse/actions/runs/51636952125) and [PR 51636961809](https://github.com/EldonsLogic/sebaverse/actions/runs/51636961809) passed all three PostgreSQL tests in 64.39 and 53.44 seconds respectively. Each also passed 2,375 database-free tests with one skipped and three deselected, and 34 routed browser groups.

The 29 synthetic account checks include four HTTP and five browser checks. Both events produced identical account, HTTP, browser and teardown receipts. The browser verified the hint before restart, the same view after restart, the summary after signing back in, second-account denial and source restrictions during independent practice. The original deadline held, provider calls were zero and teardown reported zero errors.

The earlier failures on c0f97d3 remain unexplained. The harness now reads the original start and source responses using the same bounded clone as lesson actions. Instrumentation can affect timing. The local preview still uses memory. Recommend an integration review before any merge.

[Run IDs and receipt hashes](lesson-outcome.json). The older four-check reference predates the source restriction. The fifth check matches the current postgres_account_probe.py contract. Both native patch receipts matched the previous signed approval and six installed versions. Offline account UI also passed 41 runtime tests, the API contract and 34 routed groups. Foundation passed 214 tests.
