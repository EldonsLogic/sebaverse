# Local teaching alpha refinements: implementation contract (AUTH-057)

Root-owned. Authority: AUTH-057 (founder, 7 December 2026), a follow-up separate from AUTH-056. Branch
`codex/alpha-refinements-2026-12-07` starts from the completed AUTH-056 checkpoint `15c93391` (CI 3/3 green), which is
preserved unchanged. Every AUTH-056 rule in `content-driven-alpha-contract.md` still applies unless this file changes it.

**Limits:**
- only these two refinements, with no other feature expansion;
- no new dependencies, accounts, saved progress, AI or model calls, uploads, deployment, real learners or spending;
- loopback only;
- PR 40 stays unmerged;
- not an F3 or F4 pass;
- human educator and native-speaker review stay outstanding, and AI review is never presented as a substitute.

## Founder decision on the task shape (7 December 2026)
"Prediction-and-reason" is built as **three steps** (founder's choice, asked in chat, among number-only, a core change, or
three steps).
- The core grades one submission per step, and `backend/modules/**` stays untouched.
- Melting therefore becomes: item 1 (guided choice, up to 2 hints), item 2 (independent numeric **prediction**), item 3
  (independent choice **reason**).
- Fractions keeps exactly 2 items and an unchanged experience.

## Refinement 1: melting v2 content (`lessons/melting.py`)
- `VERSION = 2`. Every record moves to version 2, `rights.source_ref` ends `:2`, and there is a new review ref
  `review.auth-057-melting-ai`.
- The AUTH-056 receipt stays as history. A new receipt goes in
  `development/evidence/alpha-refinements-2026-12-07/melting-v2-content-review.md`.
- **Item 2, prediction** (`numeric.v1`, expected `"50"`, tolerance `"0"`, unit null, 0 hints, label kept):
  - A closed (sealed) jar is stated explicitly. The empty jar's mass and the sealed jar-plus-ice total are given, using
    neither 50 nor ٥٠ (for example 180 g and 230 g).
  - The learner predicts the mass of the water after all the ice melts with the jar still closed. It is intended to apply
    conservation plus a subtraction, but as built a learner can reach 50 by subtracting alone (recorded limitation; the
    reason step is what checks conservation).
  - The feedback covers correct, incorrect (naming the likely step that went wrong: forgetting to subtract the jar, or
    thinking the mass shrinks) and unparseable.
- **Item 3, reason** (`choice.v1`, 3 options, 0 hints, phase `reason`): why is the water's mass equal to the ice's?
  - The correct option is conservation in a closed container: no matter entered or left, and the same substance changed
    state.
  - The two distractors are real misconceptions, for example "less volume means less mass" and "a new substance formed".
  - The correct option id is not `a`, so the answer position does not repeat item 1's.
  - Feedback is written for each option.
- **No give-away:** the expected answer (`50`, `٥٠` or any equal form) appears in no learner-visible text a learner sees
  before submitting item 2. That covers the title, summary, intro, source card, explanation title, item 1 (prompt,
  options, hints, feedback), and item 2's title, prompt and label. A test enforces this.
- The intro body and summary note describe three attempts honestly, with no mastery claim.
- The review fields name only reviewers who actually ran. Until the independent content review has run, the reviewer
  entry is a clearly marked placeholder and root does not commit.

## Registry rule change (`lessons/__init__.py`)
- `items` is `(guided, practice)` or `(guided, practice, reason)`.
- A `reason` item is `choice` kind with 0 hints. Practice items still have 0 hints.
- Every other check is unchanged, including fail-closed behaviour and the digest.

## Service and HTTP (`service.py`; views unchanged unless needed)
- The current item index is the number of graded events while in `practice` or `guided`. After a feedback `continue`, the
  next item starts while items remain; otherwise the session finishes.
- `question.phase` is the item's phase (`guided`, `practice` or `reason`). Hints are allowed only on item 1, as today.
- Feedback is shown for every item. The source-card availability rule is unchanged.
- `feedback` gains `has_next: bool`, which is true when another item follows. The client uses it to choose between the
  "next question" and "show summary" labels (raised by the frontend agent). Fractions feedback otherwise keeps every
  existing key and value.
- `summary` keeps `first`, `practice` and `note`. **Only 3-item lessons** add `reason: {correct, assisted}`. The fractions
  summary keys and values are unchanged.
- The ledger check requires the number of events to equal the number of items.
- The answer field must match the item kind (`value` for numeric, `choice` for choice). A mismatch gets `400
  invalid_request` with no state change. `MAX_ACTIONS` is unchanged (32).

## Refinement 2: choices stack on narrow screens (`web/src/teaching_alpha/alpha.css`)
- Below the existing 768 px breakpoint, **every** choice list is one column, fractions included. Fractions keeps its text,
  order and flow; only the layout direction changes on phones. At 768 px and wider, the current columns stay.
- Choice targets are at least 44 px high, with readable wrapping and a clear checked state that does not rely on colour
  alone. Tokens and logical properties only.
- **Amendment (code correction cycle 1 of 2):** the 768 px screenshot showed the reason step's three sentence-length
  options squeezed into narrow columns. `.alpha-options[data-phase="reason"]` therefore stays one column at every width;
  short choices (fractions, melting item 1) keep the phone-only rule.
- The frontend also renders the optional `summary.reason` row and the `reason` phase label. The copy lives in
  `messages.ts`, and the client validator accepts these exact additions and nothing broader.

## Ownership (disjoint)
| Owner | Files |
|---|---|
| root | this contract, records, `lessons/types.py`, integration, receipts |
| content | `backend/teaching_alpha/lessons/{__init__,melting}.py`, `backend/tests/teaching_alpha/test_lessons.py` |
| backend | `backend/teaching_alpha/{service,views}.py`, `backend/tests/teaching_alpha/{test_api,test_content_api}.py` |
| frontend | `web/src/teaching_alpha/*` |
| browser checks | `tools/browser/alpha-smoke.mjs` |
| reviewers | read-only |

No edits under `backend/modules/**`, `fractions.py` learner text, or `tools/run_postgres_smoke.py`. Agents make no git
writes and start no servers.

## Required tests
- **Melting v2:**
  - The 3-step flow runs through the pure core.
  - The no-give-away test.
  - Item 2 normalization is the AUTH-056 list (50, ٥٠, +50, 50.0, ٥٠٫٠ and ` 50 ` correct; 49 and 51 incorrect; `5,0`,
    `5 0`, `5e1` and `۵۰` unparseable).
  - Item 3 is graded independently, and a hint on items 2 or 3 is refused.
  - The summary has the `reason` row and honest assisted/independent flags.
- **Fractions:** the summary has exactly `first`, `practice` and `note`, and the 15 AUTH-023 tests pass unchanged.
- **Malformed input:** `choice` on item 2 and `value` on item 3 both get `400` with no change. Lesson switching
  mid-item-3, separate sessions, and replay of item 3 are tested.
- **Browser:**
  - all existing checks, adapted only where melting now has 3 steps;
  - at 360 and 390 px, choices share one inline position, their block positions increase, each is at least 44 px high,
    and the checked style differs;
  - at 768 and 1440 px, choices stay multi-column;
  - fresh phone screenshots of both lessons, inspected.
- **Correction cycles:** at most 2, counted in `ACTIVE-HANDOFF.md`.

## Code review notes recorded (AUTH-057 code review, AI)
- **N3:** the browser smoke compares numeric feedback text with the API state, so it no longer distinguishes unparseable
  from incorrect feedback text; the backend tests do.
- **N4:** the shared picker body copy changed to describe questions in the plural; it is outside the lesson digest and was
  reviewed only in code review.
- **N5:** the thicker checked border, start-aligned text and non-shrinking radio also apply to fractions on desktop.
