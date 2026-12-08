# Grounded tutoring PoC contract (8 December 2026)

Branch: `codex/grounded-tutor-poc-2026-12-08` from `origin/main` (`c6ff0eb424bbbe8637ff2c7fe851cd0e879bb877`).
Scope: bounded local-alpha PoC on existing authored lessons (`fractions-same-denominator`, `melting-mass`). No new dependencies, no paid API calls, no local-model install, no uploads/accounts/persistence/deployment, no F3/F4 qualification changes.

## 1. Responder & No-Model Boundary
- **`OfflineGroundedResponder`** (`backend/teaching_alpha/responder.py`) is the **default and only runtime responder**. It is deterministic/scripted over `modules.retrieval.preflight` (`retrieve_scoped`, `resolve_citation`) and authored Egyptian Arabic templates (`responder_mode='scripted_offline'`). **No model runs.**
- **`MockGroundedResponder`** (wrapping `modules.providers.contracts.Request`, `MockProvider`, and `validate_receipt`) is **test-only**; never enabled at runtime and never presented as real model activity.
- Learner-facing UI explicitly labels replies as pre-scripted and source-grounded with no external AI (`"ردود معدّة مسبقًا ومرتبطة بمصدر الدرس من غير ذكاء اصطناعي خارجي"`).

## 2. Endpoint, Stage, Input, Rate & Privacy Controls
- **Endpoint:** `POST /api/alpha/ask` with `AlphaBoundary` checks (Host, Origin, Content-Type, Content-Length, CSRF).
- **Payload:** exact keys `{"revision": int, "command_id": str, "query": str}`.
  - `query`: `str`, non-empty after strip, `1 <= len(query) <= 300`, no lone surrogates (`Cs`) or control characters (`Cc`), invalid -> `400 invalid_request`.
  - Never logged (`NullHandler`) or echoed in error responses.
- **Stage gate:** permitted **only** when `core.state == 'explain'` or (`core.state in ('practice', 'guided') and not core.emitted_events`). Rejected with `409 invalid_action` on `transfer`, `practice` (position > 0), `reason`, `reflect`, `done`, or navigation state (`core is None`).
- **Rate & budget:** `MAX_ASKS = 6` per session (within `MAX_ACTIONS = 32`); `retrieve_scoped(..., top_k=3, max_context_chars=2000)`.
- **State isolation:** Does **not** call `TutorSession.select_explain`, does **not** mutate `core.last_citations`, `core.emitted_events`, `pending_hints`, or grades. `GET /api/alpha/source` continues to work unchanged. Returns updated `View` with `tutor_reply` populated (cleared when advancing to `feedback` or next item).

## 3. Grounding, Anti-Leak & Honest Assistance
- **Beyond keyword overlap:** `OfflineGroundedResponder` requires both `retrieve_scoped` hit(s) and explicit lesson-concept intent. Off-lesson, incidental-keyword (e.g. *"التلج طعمه إيه؟"*, *"١/٢ + ١/٣"*), cross-item (`transfer`/`practice`/`reason`), and prompt-injection queries return `kind='unsupported_boundary'` with `citations=[]`.
- **Citation re-verification:** Every `grounded_answer` or `guided_step` re-verifies every `CitationRef` via `resolve_citation(...)` before returning.
- **No answer leakage:** `guided_step` never reveals item-0 answers or pre-answers `transfer` (rusting nail / 350 g), `practice` (`230 - 180`), or `reason`.
- **Honest `AttemptEvidence` & `support()`:**
  - `tutor_questions_in_explanation` tracks prior explanation exposure (does not mark item 0 assisted).
  - `tutor_questions_used` on `AttemptEvidence` increments **only** when `ask` delivers relevant support (`kind != 'unsupported_boundary'`) during an assessed item (`guided`). Unsupported or rejected questions never mark an answer assisted.
  - `SUPPORT_CATEGORIES`: `'hint'`, `'tutor_question'`, `'hint_and_tutor'`, `'after_explanation'`, `'fresh_unassisted'`. `assisted = (hints_used > 0) or (tutor_questions_used > 0)`.
