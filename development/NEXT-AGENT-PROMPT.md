# Continue Sebaverse from the reconciled checkpoint

Read AGENTS.md, CURRENT-STATE.md, QUALITY-BAR.md and ACTIVE-HANDOFF.md, then query the relevant task with tools/brief.py. Compare actual Git and remote before edits; preserve untracked `.claude/`.

Verified on 10 December: main `84d25dfd5e52d8c24f7c68df26e27e7c94ec60c9`; active proposal branch `codex/claude-gemini-adapter-proposal-2026-12-09`, starting HEAD `8fd52dd2f2cc38b7579cbe0c2b2a18a9f9254a4b`.

Read section 4 of development/claude-gemini-adapter-proposal-2026-12-09.md for corrected implementation boundaries. Implementation/live evaluation remain separate decisions. No budget, keys, provider data-training permission or API call is authorized yet. Existing scripted alpha remains the runtime.

Local model experiment is closed; evidence is on main, model/runtime directories deleted. Do not reinstall or run a model. Keep held infrastructure untouched; no force-push, direct main push, merge or deployment. Follow the handover-first protocol and preserve historical evidence.

10 December implementation: founder authorized offline codecs/tests and simulated accounting. Current branch `codex/provider-offline-adapters-2026-12-10`; see `development/evidence/provider-offline-adapters-2026-12-10/README.md`. No runtime transport, session wiring or API activation. Preserve scripted mode and no-spend default. Review pending PR/checkpoint before proceeding.

Published implementation: draft PR #53 (https://github.com/EldonsLogic/sebaverse/pull/53), tested code commit `d3cfb209d852fa4f62b4f42c8728c8936a40989c`, remote SHA verified. Ordinary CI pending when this record was written; inspect actual checks before claiming readiness. No merge authorization.

Current continuation: `codex/provider-transport-tests-2026-12-10` extends unmerged PR #53. Read `development/evidence/provider-transport-2026-12-10/README.md`. Simulated HTTP exchange (required injected fake connections, no default network/key handling) implemented; independent final review passed, backend 1516/15, new tests 41, resilience 118, tools 195. No runtime/session/UI activation or real calls. Query actual PR head/checks; do not infer live API readiness or merge authorization.

Published dependent draft PR #54 (https://github.com/EldonsLogic/sebaverse/pull/54), base `codex/provider-offline-adapters-2026-12-10`, code `8ecc8a4be3f902b481d3355ad10326a81e2ac047`, remote verified. CI pending at record time; inspect final checks. No merge authorization.

Current token unit: `codex/token-accounting-2026-12-10` based on #54 `498c7fb`. Pure offline token-cost/prompt helpers and 80 independent focused tests complete; backend1596/15. See evidence/token-accounting-2026-12-10/README.md. #54 six checks passed; new unit CI must be queried. No live prices/usage or model qualification. Founder budget Claude USD30 aggregate, Gemini free-tier-only. Do not reset across sessions or infer export/training rights. Preserve `.claude/` and all unmerged work; locate draft PR by branch name.

Latest work: `codex/durable-user-usage-2026-12-10` depends on #55. Read evidence/durable-user-usage-2026-12-10/README.md and actual CI. Synthetic CostBudget/CostReservation/CostUsageReceipt + services and 15-case PostgreSQL probe added through existing wrapper. Local1604/15, tools195; independentreview verified final corrections. PostgreSQL proof must come from realCI, not local skips. Keep all stack PRs unmerged; no production quotas or live provider activation. Guarded populated-ledger reverse refuses; preserve records rather than rolling back destructively.

Durable ledger published as draft PR #56 targeting #55. Code451103e0b5e30e22c01506a68a1051a7bdf462b7 passed all six CI checks, including15 actual PostgreSQL scenarios in both skeleton runs48548119234/48548222455. It is not merged. Query final records-head CI; no actual provider producer/credentials/API evaluation exists yet.

11 December continuation: branch `codex/authenticated-provider-client-2026-12-11` extends #56 (final 88b743d six CI checks passed). Read evidence/provider-authentication-2026-12-11/README.md. Authenticated factory prepared, default disabled, tested using fake keys/connections. Simulator rejects authenticated provenance; no UI/service or native receipt/live eval wiring. Local backend 1644/15, resilience238, auth/transport79 independently passed. Find stacked PR by branch, inspect actual CI; no merges/activation. USD30 Claude aggregate and Gemini free-tier-only remain ceilings, not permission to bypass content/provider eligibility. No real keys/calls yet.
