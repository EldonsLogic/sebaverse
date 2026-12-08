# Local-alpha cleanup contract (8 December 2026)

Follow-up to AUTH-058 (`codex/transfer-question-2026-12-08`, code `75894610affb32a70c492eb38bba42e965aadc10`).
Recorded separately from AUTH-057 and AUTH-058; does not reuse exhausted correction budgets.

## Scope and boundaries
- Existing stack and dependencies only.
- No accounts, persistence, model calls, uploads, new lesson content, or broader engine rewrite.
- PR 40 stays unmerged. No scanner experiments, definitions enquiry, KEV fetch, real keys, registry admission, spending, deployment, or qualification changes.

## Acceptance criteria

### 1. Fractions intro wording
- `backend/teaching_alpha/lessons/fractions.py`: `LESSON.intro_body` is updated from `«... لوحدك.»` to `«شوف مثال، جرّب مع تلميح لو احتجته، وبعدين جاوب على سؤال جديد من غير تلميح.»`, consistent with prior teaching (`prior_teaching=True`), hint use, and the `after_explanation` summary label (`«من غير تلميح، بعد شرح أو تصحيح لنفس الفكرة»`).
- `لوحدك` does not appear in any learner-visible string across `fractions`, `melting`, or `web/src/teaching_alpha/messages.ts`.
- `fractions.LESSON.review.content_sha256` matches `learner_visible_digest(fractions.LESSON)` and records this follow-up AI review separately.

### 2. Melting prediction step title
- `backend/teaching_alpha/lessons/melting.py`: `LESSON.items[2]` (`phase='practice'`) has `title='سؤال التوقّع'`, matching the summary row title (`copy.predictionAttempt`).
- `melting.LESSON.review.content_sha256` matches `learner_visible_digest(melting.LESSON)` and records this follow-up AI review separately.

### 3. Navigation vs. explicit reset and reload consistency
- **Navigation (`POST /api/alpha/navigate`):**
  - Accepts strictly `{"screen": "picker"}` or `{"screen": "intro", "lesson_id": "<valid_id>"}` with standard `AlphaBoundary` checks (Host, Origin, Content-Type, CSRF).
  - Clears any active lesson run (`core=None`, `last_answer=None`, `receipts={}`, `evidence=()`, `pending_hints=0`) and advances `_next_revision` so stale actions from other tabs cannot mutate the session.
  - Preserves `answered_before` (merging any `(item_id, item_version)` from `previous.evidence`) and `expires_at` until explicit reset or 30-minute expiry.
  - If no session exists and `screen == "intro"`, creates a navigation-only session (`core=None`, `answered_before=frozenset()`, `expires_at=started + _SESSION_TTL`) and sets the `HttpOnly` `alpha_session` cookie (enforcing `_SESSION_LIMIT`).
  - If no session exists and `screen == "picker"`, returns `{"stage": "picker", "lesson": None}` without creating a session.
- **State (`GET /api/alpha/state`):**
  - Returns `410 session_expired` when no session exists or the session has expired.
  - Returns the active view (`explanation`, `question`, `feedback`, `summary`) when an active run exists.
  - Returns `{"stage": "picker", "lesson": None}` or `{"stage": "intro", "lesson": <LessonRef>}` when the session is in navigation state (`core is None`).
- **Fail-closed guards:** `POST /api/alpha/action` and `GET /api/alpha/source` refuse when `core is None` (`409 invalid_action` and `403 source_denied`).
- **Explicit reset (`POST /api/alpha/reset`):**
  - Deletes `_sessions[cookie]` and clears the cookie (`max_age=0`), wiping `answered_before`. Subsequent `GET /api/alpha/state` returns `410 session_expired`.
- **Frontend (`TeachingAlpha.tsx`, `api.ts`):**
  - Picking a lesson from the picker, clicking «ابدأ من جديد» on summary, and clicking «ارجع لقائمة الدروس» on intro or summary all call `POST /api/alpha/navigate`.
  - Reloading the browser on any screen (`picker`, `intro`, `explanation`, `question`, `feedback`, `summary`) renders the exact same screen and agrees with `GET /api/alpha/state`.
  - Repeating a lesson after navigation preserves `answered_before` (transfer is labelled `after_explanation`), whereas explicit `POST /api/alpha/reset` or expiry clears `answered_before` (new session labels transfer `fresh_unassisted`, which is session-scoped only).

### 4. Evidence label consistency
- All support labels (`hint`, `after_explanation`, `fresh_unassisted`) and summary/privacy notes remain consistent, session-scoped (never claiming cross-session novelty), and honest about no-mastery measurement.
