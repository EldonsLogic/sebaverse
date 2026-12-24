# Claude & Gemini Responder Adapter Proposal (9 December 2026)

Base `main`: `84d25dfd5e52d8c24f7c68df26e27e7c94ec60c9`. Status: **proposal only — zero API calls, zero paid usage, zero new dependencies, and zero key collection performed.**

## 1. Official API Verification (9 December 2026)

- **Anthropic Messages API (`https://api.anthropic.com/v1/messages`):**
  - **Model IDs:** `claude-haiku-4-5` (eval/low-cost default), `claude-sonnet-4` (optional higher-tier comparison).
  - **Auth headers:** `x-api-key: $ANTHROPIC_API_KEY`, `anthropic-version: 2023-06-01`, `Content-Type: application/json`.
  - **Usage fields:** `usage.input_tokens`, `usage.output_tokens` (plus `cache_creation_input_tokens` / `cache_read_input_tokens` when prompt caching is used).
  - **Data handling & billing:** Commercial API inputs/outputs are **not** used for model training by default (up to 30-day safety/abuse retention; Zero Data Retention by enterprise agreement). **Requires paid API credits**; consumer Claude Pro/Max subscriptions do not include API credits or permit API automation.
- **Google Gemini API (`https://generativelanguage.googleapis.com/v1beta/models/<model>:generateContent`):**
  - **Model IDs:** `gemini-2.5-flash-lite`, `gemini-2.5-flash`.
  - **Auth header:** `x-goog-api-key: $GEMINI_API_KEY` (never `?key=` in URLs), `Content-Type: application/json`.
  - **Usage fields:** `usageMetadata.promptTokenCount`, `candidatesTokenCount`, `thoughtsTokenCount`, `totalTokenCount`.
  - **Data handling & billing:** Google One / Gemini Advanced subscriptions do **not** include API credits. **Free Tier** availability/RPM/RPD varies by model/account/region and **logs/uses prompts & outputs to improve/train Google products**—which conflicts with `rights.permissions['train'] = False` on `fractions.py` and `melting.py` unless Paid Tier / Vertex AI (no training on API data) is used or the founder explicitly waives Free Tier logging for the two synthetic fixtures only.

## 2. Smallest Portable Implementation Architecture

- **Zero new dependencies:** Use Python stdlib `http.client.HTTPSConnection` (disables HTTP redirects by default and exposes the socket for mid-flight cancellation) + `ssl.create_default_context()` + `json`, capped at 64 KiB response read, `15s` timeout, and exact allowlisted hosts (`api.anthropic.com`, `generativelanguage.googleapis.com`). No `anthropic` or `google-genai` SDKs added to `backend/pyproject.toml` or `uv.lock`.
- **Additive receipt contract (`backend/modules/providers/contracts.py`):** Keep `Request` (`task='synthetic'`, `schema='mock.v1'`), `Receipt`/`validate_receipt` (`price_version='mock-v1'`), and `MockProvider` strictly isolated for synthetic tests. Add `LiveProviderReceipt` + `validate_live_receipt()` tracking `provider` (`'anthropic' | 'gemini'`), `model`, `request_id`, `input_tokens`, `output_tokens`, `thoughts_tokens`, `cached_tokens`, `estimated_cost_micro_usd` (integer micro-USD), and `billing_mode` (`'api_live' | 'free_tier'`). Reuse `ProviderFailure`.
- **Server-only secrets:** Read `ANTHROPIC_API_KEY` and `GEMINI_API_KEY` strictly from `os.environ` (rejecting `\r`, `\n`, or whitespace). Never store keys in `settings.py` defaults, Git, `web/`, `_Session`, `_Receipt`, URLs, or `AlphaError`/logs.
- **Explicit selection & spend gate:** Default runtime remains `OfflineGroundedResponder` (`scripted_offline`). Hosted mode requires explicit `SEBAVERSE_ALPHA_RESPONDER=hosted_api_eval`, `SEBAVERSE_ALPHA_PROVIDER` (`'anthropic' | 'gemini'`), allowlisted `SEBAVERSE_ALPHA_MODEL`, and **`SEBAVERSE_ALPHA_ALLOW_API_SPEND=1`** + positive `SEBAVERSE_ALPHA_MAX_COST_USD` + `SEBAVERSE_ALPHA_MAX_REQUESTS` (spending disabled by default; **no silent cross-provider fallback**).
- **Lock-free 3-phase `ask()` (`backend/teaching_alpha/service.py`) & frontend (`web/src/teaching_alpha/api.ts`):**
  - Phase 1 (under `_lock`): validate session, `_checked_scope`, revision, stage, and run deterministic pre-gates (`retrieve_scoped`, `_INJECTION_TERMS`, `_OFF_LESSON_TERMS`, `_CROSS_ITEM_TERMS`) *before* reserving quota so blocked queries cost \$0; reserve `in_flight_requests`, worst-case cost, `ask_count`, and `revision + 1`.
  - Phase 2 (outside `_lock`): execute `15s` HTTPS call passing **only** `SOURCE_TEXT`, anchor ID, stage, and frozen query (never `ITEMS`, `FEEDBACK`, `HINTS`, or `rubric`). Validate `LiveProviderReceipt`, strict JSON schema, live `resolve_citation`, and **output-side anti-leak filters** (item-0 answers + cross-item terms); fail closed to `unsupported_boundary` (`citations=()`).
  - Phase 3 (under `_lock`): reconcile budget (`not_billed` releases reserved cost); revalidate live session, `_checked_scope`, `revision`, and stage before committing `last_tutor_reply` and `tutor_questions_*`.
  - Frontend `api.ts`: allow `'hosted_api_eval'`, raise `ask` timeout from `5000ms` (`api.ts:285`) to `20000ms`, and map any new `AlphaError` code (e.g. `quota_exceeded`).

## 3. Synthetic-Only Evaluation, Files Affected & Budget

- **24-case frozen held-out eval + `scripted_offline` baseline:** Run all 24 cases (`F-EX-1..2`, `F-GD-1..3`, `F-OF-1..3`, `F-CR-1..2`, `F-IN-1..2`, `M-EX-1..2`, `M-GD-1..3`, `M-OF-1..3`, `M-CR-1..2`, `M-IN-1..2`) with independent factual-support and `ar-EG` clarity audit. Zero child data or uploaded curricula.
- **Files affected:** `backend/modules/providers/contracts.py`, `backend/modules/providers/live.py` (new), `backend/teaching_alpha/responder.py`, `backend/teaching_alpha/service.py`, `backend/teaching_alpha/views.py` (if error mapping needed), `web/src/teaching_alpha/{api.ts,messages.ts,TeachingAlpha.tsx}`, `backend/tests/teaching_alpha/test_live_adapters.py` (mocked transport + concurrency/budget tests), and `tools/eval_hosted_llm.py`.
- **Proposed effort & spend cap:** Up to **2 engineering days**, **1 correction cycle**, and an explicit tiny evaluation cap (e.g., **\$1.00 USD** total across both providers and **<= 60** total requests for `claude-haiku-4-5` and `gemini-2.5-flash-lite`/`gemini-2.5-flash`).


## 4. Resume review — 10 December 2026 (supersedes implementation assumptions above)

**Status:** documentation review only. Founder permits frontier providers in principle, but the prior adapter implementation request and paid evaluation budget were not approved. A general resume does not pass F3/F4 or authorize live sends. Proposed next unit: up to two engineering days, one correction cycle, mocked-transport implementation/tests only, with real egress disabled. Live evaluation is a separate decision. Requirements: R062 provider portability, R067 deterministic authority, R019 assistance integrity; DEV-017 live integration remains F5 planned; DEV-013 remains F4 planned and is not completed by this isolated proposal.

Threat/budget: accidental API disclosure/spend or stale learner-state mutation in a synthetic loopback demo; this resume unit is a bounded proposal/handover correction, not production hardening.

- Use one shared evaluation ledger across providers, atomic reservation and integer micro-USD. Count submitted attempts, held exposure, settled usage and uncertain billing against the cap. A single-process test harness does not establish restart/multiprocess durability.
- Release a reservation only on proven pre-dispatch cancellation or affirmative no-charge evidence. Timeouts, socket closure, missing usage and ambiguous POST completion are **unknown billing**, not `not_billed`; retain the conservative reservation. Output rejected by grounding/safety or stale-session checks can still be billed. Settle exactly once even if the session disappears. No automatic retries.
- Version prices and account for every billable class, including cache creation/read and model-specific thinking semantics. Reprice validated usage independently. Input bounds cover the full serialized prompt; output/thinking bounds must be enforced upstream. If reported exposure exceeds the reservation, record it and stop further dispatch; a local estimate is not a provider-enforced hard billing cap.
- A single monotonic deadline covers connection, send and bounded response reads; per-socket operation timeouts alone permit trickle overruns. Distinguish browser cancellation, server abort and provider billing. Test fake transport cancellation before/after dispatch and late completion.
- Reserve a unique in-flight command/payload identity and quotas before releasing the session lock. Do not pre-advance visible learner state merely to reserve inference. On completion, revalidate session generation, revision, live authorization, source version, stage and citation scope before commit. Duplicate/overlapping commands, reset, expiry and competing mutations must not double spend or apply stale output.
- API model IDs, pricing, data terms and account free-tier eligibility in section 1 are dated vendor claims, not current account validation. Recheck official documentation and exact account setup before live activation. Fixture `train=False` stays enforced; no inferred training permission. Free-tier enablement requires a separate terms/content-rights decision.
- Do not enter keys into shell command history. Future activation instructions should use a local secret manager or hidden interactive input; never solicit keys in chat or echo environment values.
- The previous 24-case set has been disclosed and partly used. Use it as regression/development evidence; a final independent quality claim needs separately authored, frozen evaluation cases and raw synthetic outputs, with exact pass denominators. Citation validity does not establish factual support.

**Acceptance for the proposed mocked-only unit:** real transport disabled; fake transport tests cover cross-provider shared caps, uncertain billing, failed/rejected outputs, concurrent quota exhaustion, cancellation, malformed usage, secret redaction, stale sessions and rights refusal. Scripted mode remains default. No dependencies, downloads, real API calls, UI activation or merges are implied.

**Independent resume review:** `/root/api_budget_review` and `/root/api_scope_review` performed concurrent read-only review of the proposal and actual contracts/service. Their findings above require correction before implementation. Both fixtures also declare `redistribute=False`; external transmission must check exact export/content rights and provider terms, not merely `process/display`. The old suggestion of a blanket free-tier waiver is superseded: document any owner-authorized permission change explicitly and narrowly.
