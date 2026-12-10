# Current checkpoint — 10 December 2026

- Verified remote main remains `84d25dfd5e52d8c24f7c68df26e27e7c94ec60c9`; scripted alpha unchanged. Open #53/#54/#55 dependency stack, each last verified six CI checks passed, unmerged.
- Active branch: `codex/durable-user-usage-2026-12-10` from #55 `5f7fdf42583800622fcc2386f39de9af5206b2f8`. Adds synthetic per-learner/purpose period cost budgets, persistent reservations/receipts, native token/cost summaries and migration rollback guard. No API endpoints or live provider calls.
- Local final checks: backend 1604 passed/15 skipped, tools 195 passed; eight new DB-free contracts; Django system/migration drift checks clean. Independent final review verified scope/dispatch/receipt/rollback fixes. Actual 15-case PostgreSQL probe pending CI; no local DB was run.
- Existing gated PostgreSQL test wrapper invokes the new probe; tools/run_postgres_smoke.py unchanged (SHA256 `1c76368f90bd0581de9bb073d260a239f1a1840294ce97272f63b8fa789ef23d`). No native pin, review binding, threshold or image changes.
- Single backend-selected period budget only: simultaneous daily/monthly/global-plan enforcement, production tariff registry, actual bill reconciliation and dashboard remain pending. Summaries owner-only; no parent/teacher financial permission implied.
- Founder API ceiling: Claude USD30 aggregate, Gemini zero-billed/free-tier-only; no spending so far. Keys absent in session environment. Account/provider/content eligibility and authenticated live integration not enabled.
- Next: publish dependent PR against #55 and follow final CI; do not merge or claim durable concurrency passes before real probe evidence. Held upload/scanner/parser/F3/F4/F5 gates unchanged, #40/#44/#51 unmerged. No local model runs.
- `.claude/` untracked unrelated material preserved; no other writer currently owns source. Handover/evidence details in `evidence/durable-user-usage-2026-12-10/README.md`.
