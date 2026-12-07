# Content-driven local teaching alpha: implementation contract (AUTH-056)

Root-owned. Authority: AUTH-056 (founder approval of §3 of
`evidence/tutoring-journey-next-step-2026-12-07.md`, 7 December 2026). It extends the AUTH-023 alpha
(`connected-alpha-contract.md`); every AUTH-023 boundary not changed here still applies.

**Limits:**
- 2 engineering days and at most 2 correction cycles;
- no new dependencies, accounts, saved progress, AI or model calls, uploads, real learners or spending;
- loopback only and default-disabled;
- not an F3 or F4 gate pass.

## Baseline and checks that apply
- **Branch.** `codex/content-driven-alpha-2026-12-07` starts from `codex/tutoring-journey-2026-12-07` at `9dda5d4b`, whose
  CI was all green: Foundation 47872921330, Dependency readiness 47872921112, Local skeleton 47872921213.
- **Why this baseline and not `main`.** This is a recorded **deviation from approved §3 item 9** ("new branch from
  `main`"). The founder's approval message added: "do not choose main merely to evade a security gate or expiry".
  - This line carries the current handover records.
  - Its alpha source is byte-identical to `main` (`git diff main` on the alpha paths is empty).
  - Its `skeleton` gates on the committed KEV pin (valid until 2026-12-14T13:56:00Z, then red until an authorized
    refresh). `main`'s `skeleton` also gates on KEV, through a live fetch. Neither gate is evaded.
  - **Cost:** the work stacks on the unmerged PR 40 line. Code commits contain no records, so they can be replayed onto
    `main` later if the founder wants.
- **Checks that apply:**
  - `make test-alpha` (alpha backend tests);
  - the full backend `pytest` suite;
  - the documentation checks (`validate_project`, `check_foundation`, `model_economics`) and the tools suite;
  - `npm --prefix web run typecheck`, plus the default build and `make alpha-build`;
  - `tools/browser/alpha-smoke.mjs` against `make alpha-serve`;
  - CI: Foundation, Dependency readiness and Local skeleton.
- PR 40 stays separate and unmerged.

## Ownership (disjoint)
| Owner | Files |
|---|---|
| root | `backend/teaching_alpha/lessons/types.py`, this contract, records, integration |
| content | `backend/teaching_alpha/lessons/{__init__,fractions,melting}.py`, `backend/tests/teaching_alpha/test_lessons.py`; removes `backend/teaching_alpha/content.py` |
| backend | `backend/teaching_alpha/{service,views,urls}.py`, `backend/tests/teaching_alpha/test_api.py` (+ new `test_*.py` except `test_lessons.py`) |
| frontend | `web/src/teaching_alpha/*`, `web/alpha/index.html`, `web/vite.alpha.config.mjs` |
| browser checks | `tools/browser/alpha-smoke.mjs` |
| reviewers | read-only; their receipts go under `development/evidence/content-driven-alpha-2026-12-07/` |

## Hard boundaries for every agent
- No edits under `backend/modules/**`. If the state machine, grader, retrieval or ledger does not fit the contract, the
  agent stops and reports to root.
- One shared checkout: no git writes and no servers started by agents. Only the frontend agent runs `make alpha-build`.
- No new dependencies and no network access beyond what the existing local commands need.

## Deviations from §3, recorded
1. **Baseline:** see above.
2. **Start request:** `start` now needs `{"lesson_id": ...}`. The 15 AUTH-023 backend tests and the browser HTTP checks
   keep every assertion; only their start-request helper changes to send `fractions-same-denominator`.
3. **`test_api.py` adjustments (code review finding 2):** besides the start helper, the `_scope` monkeypatch takes
   `*args` (the service now passes the lesson), and the two hint assertions read `hints` (a list) instead of `hint`; the
   second is tightened to equal the lesson's first-item hints exactly. No assertion was removed or weakened.
4. **Fixed titles (finding 5):** the feedback title is `نراجع اختيارك` for choice items and `نراجع إجابتك` for numeric
   items; the summary title `خلصت التجربة` is shared by both lessons. Neither comes from lesson content.

## Known content limitations (for educator review)
- Melting item 2 states `٥٠ جرام` in its prompt, so the answer can be copied once the conservation idea is accepted; it
  checks the idea, not a calculation (code review finding 9).
- Melting item 1 is a one-step application of the explanation card.
- Both lessons are reviewed by AI only (same model family as the authoring agent for melting); no educator or
  native-speaker review exists.

## Lesson registry (`backend/teaching_alpha/lessons/__init__.py`)
- `LESSONS: Mapping[str, Lesson]`, in this order: `fractions-same-denominator`, then `melting-mass`.
- `get(lesson_id) -> Lesson | None` returns `None` for anything not in the allowlist. It never builds a bundle from input.
- At import, `validate_lessons(LESSONS)` raises `LessonRegistryError` (so the alpha cannot start) unless, for every lesson:
  - `curriculum.contracts.validate_bundle(lesson.bundle)` passes;
  - every record is `status: approved`, with a `reviewer_ref` naming this lesson's review;
  - the item and rubric records are present in the bundle;
  - `items` is exactly (guided, practice); guided hints number 1–2 and practice hints 0;
  - `answer_kind` matches the rubric grader (`choice` → `choice.v1`, `numeric` → `numeric.v1`);
  - choice items have 2–3 options with ids `choice.a`…`choice.c`, and numeric items have `options: []`;
  - the feedback keys are complete for the kind;
  - a numeric item has an `input_label`;
  - `review.educator_reviewed` and `review.native_speaker_reviewed` are True only if a reviewer of that kind is listed;
  - `review.content_sha256 == types.learner_visible_digest(lesson)`, so an edit after review fails closed. The digest
    covers every learner-visible field, including `art` (added after code review finding 8; this rotated both stored
    digests with no learner text change: fractions `110d1acd…`, melting `7ccf7ec6…`).
- **Fractions** (`fractions.py`) moves the AUTH-023 content with learner-visible text unchanged.
  - Its version, edition and objective ids stay as in AUTH-023, and it has exactly 1 hint.
  - Its intro title and body are today's `messages.ts` `introTitle` and `introBody`, moved to the server unchanged.
  - Review: `launcher_review` (a gpt-6.2-sol agent; AI), 30 November 2026, scope: source, HTTP, security and browser
    review of the AUTH-023 alpha. Arithmetic was checked by the root agent, not the reviewer. Receipt
    `evidence/connected-alpha-review-2026-11-29.md`. `educator_reviewed` and `native_speaker_reviewed` are both False.
- **Melting** (`melting.py`) is new original content in Egyptian Arabic, version 1, subject science.
  - Explanation and source card: melting is a physical change; the substance stays water and its mass is conserved in a
    closed container.
  - Item 1 (`choice.v1`, 2 hints): is melting ice a physical or a chemical change? It has 3 options, and the hints never
    state the answer.
  - Item 2 (`numeric.v1`, 0 hints): 50 g of ice melts completely in a closed container; what is the mass of the water in
    grams? The rubric is `expected "50"`, `tolerance "0"`, `unit null`. The feedback covers correct, incorrect and
    unparseable answers.
  - Review fields are completed only after the independent content review has run, by an agent different from the
    author and named by model. Until then, root keeps the commit local.
  - The numeric field shows the unit (grams) as a fixed label and says "number only".

## HTTP contract (same origin, CSRF and cookie rules as AUTH-023)
- **Flow:** picker, then the chosen lesson's intro (its `intro_title` and `intro_body`), then `start`, then the AUTH-023
  stages.
- **`GET /api/alpha/lessons`** returns:
  - the shape `{"lessons": [{"id", "title", "subject", "summary", "intro_title", "intro_body", "art", "review": {"status", "ai_reviewed",
    "educator_reviewed", "native_speaker_reviewed"}}]}`;
  - no item, rubric, answer or feedback data.
- **`POST /api/alpha/start`**:
  - The body is exactly `{"lesson_id": "<id>"}`. A missing, extra, non-string or unknown id gets uniform `400
    invalid_request`.
  - It replaces the browser's previous session, as today, so switching lessons starts fresh. Separate cookies keep separate
    sessions.
- **`POST /api/alpha/action`**:
  - `continue` and `hint` are as today.
  - `answer` carries **exactly one** of `choice` (`a`|`b`|`c`) or `value` (a string of 1–16 characters).
  - Malformed input gets `400 invalid_request` from the view. An answer field of the wrong kind for the current item gets
    `400 invalid_request` from the service, without changing state.
  - **Numeric input:** an empty `value`, or one over 16 characters, gets `400 invalid_request` with no state change. Any
    other string goes to the grader. The accepted-form list in the tests comes from reading the grader; if a run
    disagrees, root changes the list, never the grader.
  - **Replay:** receipts bind `(revision, action, choice, value)`. The same `command_id` with a different `value` gets
    `409 conflicting_command`.
  - `hint` is allowed only on item 1, while revealed hints are fewer than the lesson's hint count. Otherwise it gets `409
    invalid_action` and the state is unchanged.
- **View** (every response that returns state). Additions and changes:
  - `lesson: {id, title, subject, art}`; `lesson_title` is kept.
  - Stage titles come from the lesson.
  - `question: {phase, prompt, answer_kind, choices|null, input: {label, max_length: 16}|null, hint_allowed, hint_limit,
    hints: [revealed hint texts], hint_used}`.
  - `feedback.chosen_label` is the chosen option label, or the learner's submitted value (trimmed, at most 16 characters).
  - `summary` is unchanged: `{first: {correct, assisted}, practice: {correct, assisted}, note}`.
- **Never in any response:** rubric records, `correct_option`, `expected` or `tolerance`, feedback for options not chosen,
  or unrevealed hints.

## Required tests (backend and content)
- **Numeric normalization:** `50`, `٥٠`, `+50`, `50.0`, `٥٠٫٠` and ` 50 ` are correct. `49` and `51` are incorrect.
  `5,0`, `5 0`, `5e1` and `۵۰` (Persian digits) are graded unparseable, never correct. An empty string and 17
  characters get `400`.
- **Malformed answers:** both fields, neither field, the wrong field for the item, non-string `value`, unknown `choice`,
  extra keys.
- **Hint limits:** fractions allows 1, melting 2. A third hint is refused. A hint on item 2 is refused. Any hint makes item
  1 assisted, and an unhinted item 1 is independent.
- **Lesson switching and separation:**
  - starting B after A replaces A for that cookie;
  - two cookies on different lessons do not affect each other;
  - a stale revision or command from the replaced session fails;
  - the 21st concurrent session is refused, whichever lesson it is for.
- **Registry fails closed:** an invalid bundle, an unapproved record, a missing review, 3 guided hints, a kind/grader
  mismatch or a false educator flag each raise `LessonRegistryError`.
- **No leaks:** no answer key, rubric or unrevealed hint appears in any JSON response for either lesson.
- **Summaries:** both lessons produce outcomes plus assisted/independent labels and the no-mastery note.
- **Content runs through the core** (`test_lessons.py`): each lesson is driven through the pure state machine:
  - a grounded explanation with exactly one citation;
  - item 1 with the maximum hints;
  - a numeric or choice submit on item 2;
  - finish, with 2 events in the projection.
- **Replay:** the same `command_id` with a different `value` gets `conflicting_command`.

## Sequencing and correction cycles
- **Wave 1:** content and frontend in parallel. **Wave 2:** backend, once the registry imports. **Last:** browser
  checks, against the integrated server.
- Correction cycles are counted in `ACTIVE-HANDOFF.md`; at most 2.

## Browser checks
- Run the existing 34 fractions assertions unchanged after a picker shim selects fractions. Record the check-list diff.
- New checks for melting at 360, 390, 768 and 1440 px:
  - picker keyboard selection;
  - two hints revealed one at a time;
  - a labelled numeric input with `inputmode="decimal"` and `dir="ltr"` digits in the RTL page;
  - `٥٠` accepted end to end;
  - feedback and summary;
  - focus moves to the stage heading;
  - no horizontal overflow;
  - Arabic `lang` and `dir`;
  - the review note visible on the picker.
