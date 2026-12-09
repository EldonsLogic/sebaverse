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
