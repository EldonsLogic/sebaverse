# AUTH-056 content-driven local teaching alpha: evidence

Branch `codex/content-driven-alpha-2026-12-07`. Contract: [../../content-driven-alpha-contract.md](../../content-driven-alpha-contract.md).
Local demonstration only. This is **not** an F3 or F4 gate pass.

## What was built
- **Lesson picker** (`GET /api/alpha/lessons`) listing two server-registered lessons, each with its AI-only review note.
- **Lesson registry** `backend/teaching_alpha/lessons/`, which fails closed at import. It checks:
  - the bundle (`validate_bundle`) and that every record is approved;
  - that a reviewer is always listed, and that lessons do not share a review ref;
  - the item shape and hint counts, and that the answer kind matches the grader;
  - the review flags against the listed reviewer kinds;
  - the learner-visible digest.
- **Fractions** (AUTH-023 content, learner text unchanged; 1 hint) and **melting** ("التلج لما يسيح", new original
  Egyptian-Arabic science content; 2 hints, then a typed-number answer).
- **Numeric answers** use the existing `numeric.v1` grader. `50`, `٥٠`, `+50`, `50.0`, `٥٠٫٠` and ` 50 ` are correct.
  `5,0`, `5 0`, `5e1` and Persian `۵۰` are graded unparseable. An empty answer or one over 16 characters gets `400` with
  no change of state.
- **Server-side boundaries:** grading, stage transitions, hint limits and answer keys stay on the server. No new
  dependency, account, saved progress, AI call, upload, real learner or spending. `backend/modules/**` is unchanged.

## Reviews (all AI; no human, educator or native-speaker review)
| Review | Reviewer | Result |
|---|---|---|
| Melting content | claude-opus-5-5, fresh read-only agent | R1 CHANGES REQUIRED (item 1 could be copied from the card), R2 VERIFIED. Receipt [melting-content-review.md](melting-content-review.md) (content cycle 1 of 2) |
| Code `c7702c72` | claude-opus-5-5, separate read-only run | ACCEPT WITH CORRECTIONS, 0 blocking, 9 findings; applied or recorded in `b65bd597` and the contract (code cycle 1 of 2) |
| Corrections re-check (`b65bd597`) | claude-opus-5-5, read-only | VERIFIED WITH NOTES: all 9 findings fixed, no new defect, no leak, no weakened assertion. Style notes (a redundant type check, blank lines) left as is |
| Fractions content | `launcher_review` (gpt-6.2-sol agent; AI), AUTH-023 | `evidence/connected-alpha-review-2026-11-29.md` |

Melting is authored and reviewed by the same model family; that independence limit is recorded.

## Tested snapshot and results (code `b65bd597`)
- `make test-alpha`: **121 passed**.
- Full backend (`pytest backend/tests -k 'not postgres_integration'`): **2133 passed, 56 skipped, 1 deselected**.
- `tsc --noEmit`: clean. The default web build is unchanged (`index-0bonSWwT.js`, `index-CWMHM6Yy.css`).
- `make alpha-build`: `index-DKIOUPAN.js`, `index-0qLHUwdj.css`.
- **Browser smoke** (`tools/browser/alpha-smoke.mjs`, Playwright with installed Chrome, against `make alpha-serve` on this
  build): **pass, 94 checks**. `report.json` sha256 `ae56088d…bede5c0`.
  - The original 34 labels are identical and in the same order; 60 were added (melting at 360, 390, 768 and 1440 px,
    plus lesson switching).
  - Changed assertions among the original 34: `apiPaths` includes `lessons`; `start` sends `lesson_id`; `hint === null`
    became `hints == []`; the 390 skip-link check moved to the picker, because picking a lesson moves focus to the
    heading.
- `validate_project`, `check_foundation` and `model_economics` exit 0; the tools suite ran 713 tests, OK.
- **Manual browser walk-through** of melting at the 390 width:
  - picker, intro, explanation, hint 1 of 2 then 2 of 2, and the button reading "استخدمت كل التلميحات";
  - numeric field: labelled, `inputmode=decimal`, `dir=ltr`;
  - `٥٠` graded correct;
  - summary with assisted and independent labels and the no-mastery note.

## Limitations
- No educator or native-speaker review; the content is not educator-approved.
- Melting item 2 states `٥٠ جرام` in its prompt. It checks the conservation idea, not a calculation.
- Item 1 is a one-step application of the card.
- At 360–390 px the three text choices sit cramped three across (look-and-feel follow-up).
- There is no way back to the picker in the middle of a lesson; switching works from the intro or the summary.
- Sessions live in memory only, for 30 minutes, with at most 20 at once. Nothing is saved, and there is no mastery claim.
- The baseline is the tutoring branch (a recorded deviation; see the contract). The KEV pin keeps the skeleton gate green
  until 2026-12-14T13:56Z.
- The scanner is unqualified and the ClamAV enquiry stays held (AUTH-055). PR 40 is unmerged.
