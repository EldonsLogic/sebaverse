# Token accounting and optimization controls — 10 December 2026

Founder requests: solid token tracking and optimization; choose the smallest model that passes learning/safety/quality requirements, without wasting tokens. R062/R067/R068/R069/R070/R073/R074. Offline scoped preparation, no phase transition, model calls or live rates. Threat/budget: avoid undercounting spend or trimming necessary teaching context in a synthetic fixture stage; one bounded arithmetic/admission implementation plus independent review.

## Accounting contract

Preserve provider/model/version, usage origin and original input/cache-write/cache-read/output/thinking counters. Normalize provider-specific inclusions before computing cost. Gemini prompt tokens already include cached tokens; Anthropic base input does not include cache-read/write. Count thinking separately only when excluded from reported output. Missing price or invalid usage refuses calculation; it is not zero spend. Use integer micro-USD and a versioned tariff, with conservative rounding. Test tariffs are fictional and never a statement of current vendor prices or actual bills.

Reservations assume no cache savings. Existing shared simulated budget retains uncertain billing and counts failed calls. Cancelled, stale, unsafe or rejected answers can still cost money; actual provider usage must reconcile independently from whether an answer is shown. No automatic retries. The USD 30 Claude evaluation ceiling is aggregate, not reset per run/session; Gemini must incur zero billed spend. No provider calls have run.

## Prompt budget and cache discipline

Bound exact serialized prompt input plus reserved output with an approved model-specific token counter. No character-to-token ratio silently stands in for actual counts, particularly for Arabic. Reject over-budget input rather than silently dropping policy, authorized sources or the current question. Format stable policy/profile/curriculum before summary/current question; fingerprint static prefix and invalidate on source/version changes. Prefix stability does not prove cache eligibility or a discount; only real provider receipts can establish cache use.

Use only relevant authorized source snippets and a bounded summary, not an ever-growing transcript. Future summarization calls count in spend too. Guidance output and thinking budgets are task-specific; excess verbosity must not be rewarded as quality. Deterministic grading/routing/formatting requires no model.

## Quality-first routing before lowest cost

No real model is qualified by this unit. Before enabling routing, freeze task-specific Arabic quality/grounding/safety rubrics and independent cases, record provider terms and capabilities, then exclude every candidate that fails. Choose the lowest estimated total cost among candidates that pass, accounting for retry/escalation cost and latency. Escalate only for a recorded allowed reason, within the same user/run budget; do not silently send content to another provider. Model size and advertised price do not establish quality. Compare all cost per valid completed independent activity, not only cost per message.

## Durable user accounting still required before live product

Existing PostgreSQL Budget/Job/UsageReceipt foundation is synthetic with fixed learner/course/purpose limits. Production must add explicit period/plan semantics, global plus per-learner/per-session limits, an append-only price/usage ledger, idempotent receipt settlement, restart/multiprocess-safe reservations, unknown-charge reconciliation, cancellation/retry receipts, and aggregate read models. A small report/dashboard must show spent, held/uncertain and remaining separately, grouped by period/provider/model/task. No raw learner questions in cost logs. Daily/monthly allowances and invoice reconciliation remain unimplemented.

No claims of live spend reporting, measured savings, production per-user quotas or profitability. This unit implements testable arithmetic and prompt admission only; runtime integration remains separate.

## Dependencies and ownership

Depends on unmerged PR #53 (offline codecs/budget) and #54 (simulated transport). Original branches and holds remain unchanged. token_cost_accounting owns cost module/tests; prompt_token_limits owns prompt module/tests; root owns records and integration; independent reviewer owns no source. No new dependencies, installs, keys, network client or UI changes.

## Actual verification and review

46 cost tests + 34 prompt tests = 80 focused tests passed independently. Resilience suite: 198 passed. Final full backend: 1596 passed, 15 skipped in 11.63 s. Document/economics/foundation and 14 negative foundation fixtures passed. Prior full backend 1595/15 preceded the correction and is superseded. No browser/build repeated because teaching/web/runtime unchanged.

Independent `/root/token_accounting_audit` found a counter returning zero could admit a nonempty prompt. Root rejects <1, added regression; independent rerun of final 80 cases passed, no remaining offline-scope blockers. Real tokenizer/API envelope overhead, actual prices/cache/thinking rules, mutable tariff ownership, persistent budgets and invoice reporting are not tested or implemented here. A prefix digest is not cache proof.

Publication: branch `codex/token-accounting-2026-12-10`, dependent on #54. Tests apply to the source files in the commit containing this record; final CI must be queried for that commit. The preceding #54 final head `498c7fb40f167236c18691e76143fd95806b22ed` passed all six checks. Neither dependency may be treated as merged.
