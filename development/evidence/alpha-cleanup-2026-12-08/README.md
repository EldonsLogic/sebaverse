# Local-alpha cleanup (8 December 2026): evidence

Branch: `codex/transfer-question-2026-12-08`.
Contract: [../../alpha-cleanup-contract-2026-12-08.md](../../alpha-cleanup-contract-2026-12-08.md).
Prior AUTH-058 checkpoint: code `75894610affb32a70c492eb38bba42e965aadc10`, records `ff752496661e5d09d7e0b7bcedf757185ce817b4` (preserved; this follow-up is recorded separately and does not reuse exhausted correction budgets).

## What changed
1. **Fractions intro wording (`backend/teaching_alpha/lessons/fractions.py`):**
   - `intro_body` changed from `«... لوحدك.»` to `«شوف مثال، جرّب مع تلميح لو احتجته، وبعدين جاوب على سؤال جديد من غير تلميح.»`.
   - `لوحدك` does not appear in any learner-visible text across `fractions`, `melting`, or `web/src/teaching_alpha/messages.ts`.
   - Updated `review.content_sha256` (`c4d704aa75501ae16e2d5b5adb6bfbb3ab75d8857d799745ab49d78c8222fa7d`) and appended follow-up `Reviewer` entry.
2. **Melting prediction step title (`backend/teaching_alpha/lessons/melting.py`):**
   - `LESSON.items[2]` (`phase='practice'`) `title` changed from `«توقّع من غير تلميح»` to `«سؤال التوقّع»`, matching `copy.predictionAttempt` in the summary.
   - Updated `review.content_sha256` (`a5878119624fc208208767eacce076fde8c97eb6b0cf21d69b649947cfbd452b`) and appended follow-up `Reviewer` entry.
3. **Navigation vs. explicit reset and reload consistency:**
   - Added `POST /api/alpha/navigate` (`views.py`, `urls.py`, `service.py`) accepting strictly `{"screen": "picker"}` or `{"screen": "intro", "lesson_id": "<valid_id>"}`.
   - Navigation clears the active run (`core=None`, `last_answer=None`, `receipts={}`, `evidence=()`, `pending_hints=0`), advances `_next_revision`, and preserves `answered_before` and `expires_at` until explicit reset or 30-minute expiry.
   - `GET /api/alpha/state` returns `{"stage": "picker", "lesson": None}` or `{"stage": "intro", "lesson": <LessonRef>}` when in navigation state, or `410 session_expired` when no session exists or expired.
   - `POST /api/alpha/action` (`409 invalid_action`) and `GET /api/alpha/source` (`403 source_denied`) fail closed when `core is None`.
   - `POST /api/alpha/reset` remains the explicit reset: deletes the session, clears the `alpha_session` cookie (`max_age=0`), and wipes `answered_before`.
   - Frontend (`web/src/teaching_alpha/api.ts`, `TeachingAlpha.tsx`) wires lesson selection, «ابدأ من جديد» on summary, and «ارجع لقائمة الدروس» on intro/summary to `POST /api/alpha/navigate`, and `sync` restores `picker`, `intro`, or active `View` on reload.
4. **Evidence labels:**
   - Verified `hint`, `after_explanation`, `fresh_unassisted`, `SUMMARY_NOTE`, and `copy.privacy` remain session-scoped and honest about no-mastery measurement.

## Concurrent implementation and independent review
- **Backend & Content Engineer** (`63a7d596-fba6-49ea-9358-cbed6ce0667b`): exclusive ownership of `backend/teaching_alpha/{lessons/fractions.py,lessons/melting.py,service.py,views.py,urls.py}` and `backend/tests/teaching_alpha/{test_lessons.py,test_content_api.py}`.
- **Frontend & Smoke Engineer** (`6a3aee61-6125-44fe-9459-8753b381a783`): exclusive ownership of `web/src/teaching_alpha/{api.ts,TeachingAlpha.tsx}` and `tools/browser/alpha-smoke.mjs`.
- **Independent Code Reviewer** (`baa7dfc0-f7d0-468a-97d2-6262f5d076f7`, fresh read-only `research` agent): **APPROVE WITH NOTES** (0 blocking, 0 should-fix, 3 NITs; NIT 1 resolved by writing this evidence record). AI-only review; no educator or native-speaker review.

## Checks run against final code
- `make test-alpha`: **266 passed** in 5.03s (exit 0).
- `SEBAVERSE_ENV=local DJANGO_DEBUG=1 backend/.venv/bin/python -m pytest backend/tests -q`: **2278 passed, 57 skipped, 68 subtests passed** in 15.85s (exit 0).
- `cd web && npx tsc --noEmit`: exit 0.
- `make alpha-build`: exit 0 (`index-CLSK1ccc.js` 241.73 kB / gzip 75.86 kB, `index-DNezNBmr.css` 10.82 kB / gzip 2.64 kB).
- `work/demo-toolchain/24.22.3/node tools/browser/alpha-smoke.mjs` against `make alpha-serve` on `http://127.0.0.1:5175/`: **160/160 passed** (`work/alpha-browser/report.json`, exit 0), covering reload on `picker`/`intro`/`summary`, navigation vs. reset, repeat attempts (`after_explanation` vs. `fresh_unassisted` after reset), Arabic mobile layout (360/390/768/1440 px), and session separation. Inspected `360-intro.png`, `360-melting-numeric.png`, and `390-melting-summary-restart.png`.
- `python3 tools/validate_project.py`, `python3 tools/model_economics.py`, `python3 tools/check_foundation.py`: all PASS (exit 0).

## Limitations
- AI-only reviews; no educator or native-speaker review.
- `answered_before` is in-memory and session-scoped only; explicit API reset, 30-minute expiry, a new tab, or another browser starts a fresh session.
- Browser smoke covers `410 session_expired` after explicit reset; mid-run timer expiry in the browser is verified by backend tests and frontend code inspection rather than a browser sleep test.
- PR 40 stays unmerged; scanner/parser/upload qualification holds remain unchanged.
