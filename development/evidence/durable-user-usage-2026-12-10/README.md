# Durable user usage accounting — 10 December 2026

R062/R067/R070/R075. Founder continuation after the accounting unit. Threat/budget: duplicate/unknown charges and cross-learner spend disclosure in a synthetic internal-service stage; one bounded ledger/migration/probe unit, independent review and existing CI. No actual provider calls, new dependencies, local native runtime, real keys/data, tariff activation or deployment.

## Scope and semantics

Add explicit per-learner/purpose period money budgets, durable reservation/dispatch state, immutable-by-service price snapshots and unique usage receipts. Budget amounts and periods are synthetic test configuration only; no product plan price/allowance is chosen. Each reservation binds an authorized resource; permission is checked again before dispatch. Accounting after an already attempted call remains necessary even after permission withdrawal; that settlement grants no tutoring authority.

Unknown billing holds stay until reliable receipt reconciliation; nothing releases merely on timeout, restart or period rollover. Non-dispatch releases only before dispatch is marked. Duplicate command and receipt handling must be idempotent, with conflicts refused. Record overage rather than discard real exposure and halt further reservations on that account.

Reports are internal and owner-only under live scope, not a new HTTP endpoint or parent/teacher financial permission. Aggregate settled cost, held/unknown and remaining separately. Group actual simulated receipt units/cost by provider/model without prompts or learner text.

## Deliberate limits

One backend-selected learner/purpose period bucket is enforced per reservation. This does not enforce daily + monthly + evaluation-global ceilings simultaneously. A later plan selector must select applicable buckets atomically; no frontend-controlled budget choice. The USD30 Anthropic evaluation cap and Gemini zero billed-spend policy still require live-runner integration and are not claimed enforced by these synthetic per-user accounts.

Current receipt type remains explicitly simulated. No actual invoice reconciliation, authenticated transport, verified live model/token prices, real credential loading, learning projections, teacher/guardian financial access or dashboard. Current scripted tutor is unchanged. No F3/F4/F5 or upload qualification claim.

## Data/migration behavior

Period boundaries are aware timestamps with a nonempty interval. Settlement always targets its original account/price snapshot, even after rollover. Data is protected by foreign keys and receipt/command uniqueness. Reversing an empty new schema is supported; a populated ledger must refuse rollback to avoid erasing billing history. Retention/archive policy and production operator procedures remain unapproved, so real records are not enabled.

## Verification plan

Existing disposable PostgreSQL CI, gated before use, runs a separate 15-case probe through the established test wrapper. No tools/run_postgres_smoke.py edits, pin changes or security review rebinding. The probe verifies migrations, live scope, replays, dispatch, process restart, late settlements, overages, two-connection races, refunds, reporting, constraints and reversal refusal. Local DB-free tests do not substitute for this probe.

## Final pre-CI review and local results

Independent `/root/durable_accounting_review` examined models/service/migration, tests and wrapper. Root corrections verified: durable dispatch commit and generation/source snapshot; owner-only financial scope; wrong synthetic dispatch nonce rejected; nonzero cache aggregation; budget-only reversal refused. Reviewer reran eight DB-free contracts and migration state comparison, no remaining offline blocker. These do not prove PostgreSQL races.

Local backend: 1604 passed/15 skipped in 11.35s. Tools:195 passed in4.765s (npm-timeout report printed by an intentional mocked negative fixture). Django system check and makemigrations --check --dry-run pass. Artifact/economics/foundation checks pass. No web/runtime edits; browser/build not repeated. Actual15-case DB probe remains pending CI at publication.

Migration rollback refuses if any CostBudget or CostReservation exists, including budget-only configuration. Synthetic settlement echoes the stored reservation UUID; a future real vendor receipt requires a durable attempt/vendor-request binding, not pretending a real provider echoes that nonce. Price snapshots are fixed by service per reservation, but a production immutable tariff registry and receipt producer remain unimplemented.

## Actual database evidence

[Draft PR #56](https://github.com/EldonsLogic/sebaverse/pull/56), based on #55. Code snapshot `451103e0b5e30e22c01506a68a1051a7bdf462b7` was pushed and remote verified. All six CI checks passed, including [push skeleton48548119234](https://github.com/EldonsLogic/sebaverse/actions/runs/48548119234) and [PR skeleton48548222455](https://github.com/EldonsLogic/sebaverse/actions/runs/48548222455). Both invoke the security-gated disposable PostgreSQL wrapper, which asserts all15 distinct cost-probe cases. No local PostgreSQL or provider calls ran. This supersedes pre-CI pending status for that code snapshot only; later record-only commits have their own CI status.
