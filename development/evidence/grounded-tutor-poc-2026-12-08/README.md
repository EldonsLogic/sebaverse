# Grounded tutoring PoC (8 December 2026): evidence

Branch: `codex/grounded-tutor-poc-2026-12-08` from `origin/main` (`c6ff0eb424bbbe8637ff2c7fe851cd0e879bb877`).
Contract: [../../grounded-tutor-poc-contract-2026-12-08.md](../../grounded-tutor-poc-contract-2026-12-08.md).

## What was built (no model ran)
- **`OfflineGroundedResponder` (`backend/teaching_alpha/responder.py`):** default and only runtime responder (`responder_mode='scripted_offline'`), backed by `modules.retrieval.preflight` (`retrieve_scoped(..., top_k=3, max_context_chars=2000)`, `resolve_citation` re-verification on every returned citation). **No model ran;** no paid API calls, downloads, new dependencies, or local-model installation.
- **`MockGroundedResponder` (test-only):** wraps `modules.providers.contracts.Request(task='synthetic', schema='mock.v1')`, `MockProvider`, and `validate_receipt`; never enabled in runtime `service.py` and never presented as real model activity.
- **Stage, input, rate & privacy guards (`views.py`, `urls.py`, `service.py`):**
  - `POST /api/alpha/ask` (`AlphaBoundary`, strict `{'revision', 'command_id', 'query'}`, `1 <= len(query.strip()) <= 300`, no `Cc`/`Cs` chars).
  - Allowed only in `explain` or item-0 `guided`/`practice` (`not core.emitted_events`); `409 invalid_action` on `transfer`, `practice` (`position > 0`), `reason`, `reflect`, `done`.
  - `MAX_ASKS = 6` within `MAX_ACTIONS = 32`; live `_checked_scope(session)` on every request; `TutorSession`, `core.last_citations`, `source()`, `pending_hints`, and grading are never mutated.
- **Beyond keyword overlap & honest assistance:**
  - Affix/punctuation-aware matching rejects off-lesson (e.g., *«التلج طعمه إيه؟»*, *«تلج طعمه إيه؟»*, *«مية لونها إيه؟»*, *«١/٢ + ١/٣»*, *«إزاي أطرح كسور ليها نفس المقام؟»*), cross-item (*«الكتلة 230؟»*, rusting/350 g, `3/8`/`1/8`), and prompt-injection queries with `unsupported_boundary` (`citations=()`).
  - `AttemptEvidence` (`tutor_questions_used`) and `support()` (`tutor_question`, `hint_and_tutor`) record assistance **only** when item-0 support (`kind != 'unsupported_boundary'`) is delivered; `explain` questions and `unsupported_boundary` / `4xx` responses never mark item 0 assisted.
- **UI (`api.ts`, `messages.ts`, `TeachingAlpha.tsx`, `alpha.css`):** sibling Q&A `<form>` outside question `<form>`, explicit pre-scripted/no-external-AI notice, `<bdi dir="ltr">` / `MathText`, `aria-live="polite"`, `44px`+ touch targets.

## Concurrent implementation & independent reviews
- **Backend & Responder Engineer** (`da13bae9-0af1-4235-9676-68ef7abdb293`) and **Frontend & Smoke Engineer** (`05445d64-d174-44a9-8b67-48ac507bbe9f`) implemented with disjoint file ownership.
- **Independent Content & Anti-Leak Review** (`ac8be1c9-f4ad-4cae-b139-f884e9684cbb`): **APPROVE WITH NOTES** (0 blocking, 1 should-fix on affixed 3-letter blocklist terms + off-lesson overlap, 2 NITs).
- **Independent Code & Security Review** (`4d2a2405-533b-4798-a5c5-6b2d78963d77`): **APPROVE WITH NOTES** (0 blocking, 1 should-fix on punctuation-attached short terms, 1 NIT on `isTutorReply` non-boundary citation count).
- **Correction cycle 1 of 2:** Fixed both should-fix items in `responder.py`, tightened `isTutorReply` in `api.ts`, and fixed `test_mock_grounded_responder_receipt_and_zero_network` for full-suite `dummy` DB `connection` compatibility (checkpoint `22a0da8578f556e858a73f28a1f2662e411ffe91`, CI 6/6 passed).
- **Post-cycle-1 independent re-reviews (9 December 2026, on `22a0da8578f556e858a73f28a1f2662e411ffe91`):**
  - **Independent Content & Sequence Re-Review** (`5eb0d96d-ca40-4ae0-818d-8958f32669ec`): **PASS** (0 blocking findings; 1 non-blocking observation on unprefixed `'ضرب'`/`'قسمه'` vs present-tense `'نضرب'`/`'نقسم'`).
  - **Independent Code, Contract & Security Re-Review** (`9e8ecee6-a1bb-4d26-984b-b906eb214726`): **PASS** (0 blocking findings; 0 non-blocking findings).
- **Correction cycle 2 of 2 (final allowance, 9 December 2026):** Synthetic testing established that `'ممكن نضرب البسط والمقام؟'` (fractions) and `'نقسم الكتلة على اتنين؟'` (melting) returned misleading `grounded_answer` / `guided_step` replies because `'نضرب'`/`'نقسم'` were not matched by `'ضرب'`/`'قسمه'`. Added `'اضرب'`, `'نضرب'`, `'قسم'`, `'اقسم'`, `'نقسم'` to `_OFF_LESSON_TERMS` in `backend/teaching_alpha/responder.py` and added regression cases to `test_affixed_off_lesson_and_punctuated_cross_item_queries_hit_boundary` in `backend/tests/teaching_alpha/test_tutor_ask.py`.

## Checks run against final code (re-verified 9 December 2026)
- `make test-alpha`: **291 passed** in 5.01s (exit 0).
- `SEBAVERSE_ENV=local DJANGO_DEBUG=1 backend/.venv/bin/python -m pytest backend/tests -q`: **1423 passed, 15 skipped** in 10.40s (exit 0).
- `cd web && npx tsc --noEmit`: exit 0.
- `make alpha-build`: exit 0 (`index-CwUdQxdJ.js` 245.50 kB / gzip 76.78 kB, `index-CXO28w6S.css` 12.95 kB / gzip 2.89 kB).
- `work/demo-toolchain/24.22.3/node tools/browser/alpha-smoke.mjs` against `make alpha-serve` on `http://127.0.0.1:5175/`: **167/167 passed** (`work/alpha-browser/report.json`, exit 0).
- `python3 tools/validate_project.py`, `python3 tools/model_economics.py`, `python3 tools/check_foundation.py`: all PASS (exit 0).
- **CI status & exact blocker (`a4296a3cf79134ad0da4a5548b6ccdcff5610587`):** `Foundation checks` (`48307493181`, `48307483498`) and `Dependency readiness` (`48307493295`, `48307483571`) **passed**; `Local skeleton phase checks` (`48307493409`, `48307483531`) **failed** at `Apply exact reviewed Ubuntu CI native patch` (`tools/security/apply_ci_native_patch.py:65` `ValueError: Version differs from approval`) because Ubuntu `noble-updates`/`noble-security` published `glibc` `2.39-0ubuntu8.13` (USN-9730-1) while `infra/local/native-patch-approval.json` pins `2.39-0ubuntu8.12`.
- **KEV pin check:** `infra/security/kev-pin.json` is not present on `main` or `codex/grounded-tutor-poc-2026-12-08` (it lives on unmerged PR #40 `codex/pdf-worker-glibc-base-proposal-2026-12-06`).

## Limitations
- **No model ran.** Responses are pre-scripted and source-card-grounded (`OfflineGroundedResponder`); `MockGroundedResponder` is test-only.
- AI-only reviews; no educator or native-speaker review; in-memory loopback sessions only; not an F3/F4 pass, product deployment, or upload qualification.
