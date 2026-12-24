# Private operator token and spend summary — 22 December 2026

Founder requested solid consumption tracking and continued recommended MVP work. This R069/R070 unit adds one read-only aggregate method and an offline CLI. Contract: ../../operator-usage-report-contract.md. Baseline fb9f641; source/verification details: local-result.json. This is a single-host operator evaluation view; the separate synthetic learner CostBudget/summary_cost API is unchanged.

The report groups settled recorded cost/input/output by exact model and price version. Cache read/write fields retain counts of recorded and missing receipts, separating measured zero from unrecorded values. It separates held and explicitly unknown reservation states, reports existing request slots and budget snapshot, and exposes no reservation/message/request/scope IDs or raw responses. Provider identity is absent from historical ledger records and stays labelled unrecorded. Historical costs are not repriced. This does not select a cheap model or claim qualified learning outcomes.

## Checks and privacy

A disjoint worker authored19 fixture tests; root ran those plus99 existing budget tests (118 passed) and the full resilience suite (669 passed in6.45seconds). Independent available read-only AI review accepted the exact arithmetic, privacy and unchanged control paths before private verification. AST source comparison confirms every existing ledger function is textually unchanged; only usage_report was added. Success/failure, optional cache coverage, grouping, overage, unknown/held records, empty/corrupt ledgers and safe CLI errors are covered. Documentation/foundation and diff checks pass.

Root generated actual local JSON and Markdown reports privately after tests passed, comparing ledger bytes and canonical budget state before/after. Both were unchanged. Reports and private verification stay in gitignored work/operator-usage-report/, owner-only0700 directory/0600 files. No key collection, provider call, database, new component, install, write to ledger entries, hold release, reset or pricing/cap/dispatch change occurred. Actual financial values and private ledger hashes are deliberately excluded from public evidence and vault notes.

The existing transaction may create its directory/lock on a cold filesystem; initialization is reported explicitly. Reading a report does not initialize ledger entries. The CLI writes stdout and offers no arbitrary ledger path or key option. Private file capture is the operator's responsibility; this task's captures were checked for owner-only permissions.

## Use

From this checkout, run `backend/.venv/bin/python tools/provider_usage_report.py` for JSON, or add `--format markdown` for a human-readable summary. Both are offline. The actual current private report is work/operator-usage-report/usage-report.md and its JSON peer. These files must not be staged, uploaded or copied into public logs.

Scope covers only calls recorded by this OS account's evaluator. Held state alone does not establish dispatch or billing. Remaining allowance and request slots preserve the existing guards; grant eligibility and current pricing remain separate dispatch checks. A report does not reconcile an uncertain charge or check provider balances/invoices. Model-app, real-account, combined-browser, upload, deployment and phase holds remain.

Next: publish the reviewed source on a feature branch/draft PR and inspect exact-source standard CI. Preserve all private records and every existing enforcement function.

## Guard explanation follow-up
A small read-only refinement labels the existing guard conditions, including settlement above a reservation even when allowance remains. No rule changed. The follow-up passed23 report tests,122 focused tests and673 resilience tests in6.73seconds. Independent AI review accepted the exact predicate correspondence. Actual private JSON/Markdown reports were refreshed atomically with owner-only permissions; ledger bytes and canonical budget state again matched before/after, with no provider call. Source hashes and generic verification: guard-reasons-followup.json. The first local-result.json remains the original19-test snapshot.


## Guard follow-up CI verified
Source b7f0d3ee4e569c6773cf65cda1412d91441169fc is remote verified and all six standard checks passed. The first source44353e2 also passed six checks. Exact run IDs and generic private-verification outcomes are in guard-source-ci.json; actual financial values stay outside Git. This supersedes pending reporting CI above.

Independent closing review accepted the report follow-up after checking generic source hashes/test counts and the unchanged private-ledger verification, without inspecting financial values.
