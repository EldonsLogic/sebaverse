# Tutoring journey: verified state and proposed next step (AUTH-055, 7 December 2026)

Records only. No product source changed under this note.

## 1. What already exists and was re-verified today
The **connected local teaching alpha** (AUTH-023, on `main` since `f94b7f0`, 30 November 2026) already completes the
smallest useful tutoring journey the founder described. It was re-verified on branch `codex/tutoring-journey-2026-12-07`
(from `094190a7`, alpha source unchanged since `main`):

| Element | Present | How (file:line from read-only analysis, spot-checked) |
|---|---|---|
| Authored lesson | yes | Fixed original Arabic same-denominator fractions bundle with an explanation and a source card (`backend/teaching_alpha/content.py` l.7–17, l.51–96). The explanation comes through scoped retrieval and citation resolution (`service.py` l.122–130). |
| Learner answers | yes (choice only) | `choice` a/b/c only (`views.py` l.153–163); the server builds the submission (`service.py` l.278). |
| Guided hints | yes (one hint, first item only) | `state_machine.py` l.573–590 moves the session to `guided`; the hint is offered only on the first item (`service.py` l.273–274). |
| Checked feedback | yes | Server grading through `grader.py` `choice.v1`. The answer key never reaches the client; feedback is chosen server-side for each option. |
| Honest session summary | yes | Built from ledger events. Hinted work is recorded as **assisted** and unhinted work as **independent** (`state_machine.py` l.645–647). The summary states that it measures no mastery and that nothing is saved. |

Checks run on 7 December 2026:
- `make test-alpha`: 15 passed.
- `make alpha-build`: the same output hashes as the reviewed build (`index-27QZX7kf.js`, `index-qi2kEo7i.css`).
- `make alpha-serve`: served on `127.0.0.1:5175`.
- `tools/browser/alpha-smoke.mjs`: **34/34 pass**. These are real HTTP actions, hinted and unaided outcomes, source denial,
  stale sessions, replay, CSRF and cookie checks, and accessibility at 360, 390, 768 and 1440 px. The report is in
  `work/alpha-browser/` (not committed).
- Manual walk-through in the built-in browser:
  - start, explanation and source card;
  - a hint, shown as "used a hint";
  - a wrong answer 5/14, with targeted feedback on the denominator;
  - a fresh question without hints, answered 4/8 and graded correct;
  - the summary: first question needed correction (with hint), new question correct (no hint), no mastery claim.

**Simulated or absent:**
- One fixed lesson only. Sessions live in process memory and expire after 30 minutes.
- No accounts, no persistence, no model or AI calls, no uploads.
- Loopback only, not deployed. Synthetic learner and scope.

## 2. Gap against the founder's goal
- The core is subject-independent: the state machine, grader (`exact-set.v1`, `numeric.v1`, `choice.v1`, `human-review.v1`)
  and ledger have no subject strings.
- The **alpha wrapper is not**. The lesson, item order, two-event summary, choice-only answer route, copy and the fractions
  illustration are hard-coded in:
  - `service.py` l.17–23, l.141–164, l.209–216, l.264–283;
  - `views.py` l.153–163;
  - `web/src/teaching_alpha/messages.ts`;
  - `TeachingAlpha.tsx` l.36–47.

  A second lesson cannot run without source changes.
- The repository already has reviewed authored multi-subject fixtures in `evals/fixtures/curriculum-v1.json` (DEV-007,
  done): quantitative, science and language (German) profiles, items and rubrics. The alpha bundle itself is not passed
  through `curriculum/contracts.py` `validate_bundle` (l.250).
- **Approval boundary.** AUTH-023 permits "fixed original content" only, and the evidence records that both correction
  allowances are used: "no further source changes without a fresh scoped decision"
  (`evidence/connected-alpha-2026-11-29.md` l.15). So the next step needs a new decision. It does not reopen any settled
  decision.

## 3. Proposed decision: AUTH-056 (not yet authorized)
**Content-driven local alpha with a second-subject demonstration lesson.** This is a bounded extension of the AUTH-023
alpha.

**Scope**
1. **Backend (`backend/teaching_alpha/`, `backend/tests/teaching_alpha/`).**
   - Replace the hard-coded lesson with an allowlisted **lesson registry** of authored bundles keyed by `lesson_id`.
     `start` takes a `lesson_id` from that allowlist and never a client-supplied bundle.
   - Derive the item sequence (guided item with a hint ladder, then a fresh independent item) and the summary from
     the bundle, not from constants.
   - Keep the existing fractions lesson byte-for-byte equivalent in learner-visible behaviour.
2. **Second demonstration lesson.**
   - One short original **science** lesson authored to the `curriculum-v1` schema: an explanation with a source card,
     one guided item with hints, and one fresh independent item, graded by existing rubric types.
   - Use `choice.v1`, plus one `numeric.v1` or `exact-set.v1` item only if the typed-answer route below is in scope.
   - Arabic, Egyptian register, consistent with the existing lesson. It is demonstration content, not curriculum
     coverage.
3. **Typed answers.** Add one strictly validated `answer` field type for numeric or exact-set submissions (bounded length,
   no free text to any model), graded by the existing grader. Choice answers keep their current validation.
4. **Validation.** Every registry bundle must pass `curriculum.contracts.validate_bundle` at load, and fail closed
   otherwise.
5. **Frontend (`web/src/teaching_alpha/`, `web/vite.alpha.config.mjs`).**
   - A lesson picker on the alpha start page.
   - Lesson copy comes from the server response.
   - The fractions illustration is shown only for that lesson. A neutral layout serves lessons without art.
   - Same tokens and accessibility standard.
6. **Browser checks (`tools/browser/alpha-smoke.mjs`).** Extend the checks to both lessons.

**Acceptance criteria**
- **Both lessons** run through the same start, continue, hint, answer and summary flow, with no lesson-specific branches in
  `service.py` or `views.py`.
- **Server authority.**
  - Answer keys and rubric configs are absent from every response.
  - The client cannot select an unlisted lesson, item, rubric or bundle.
  - An unknown `lesson_id` gets the same uniform refusal.
- **Evidence classes.** Hinted attempts are recorded as **assisted** and unhinted as **independent** for both lessons. The
  summary makes no mastery, score or retention claim.
- **Invalid content fails closed.** A registry bundle that fails `validate_bundle` stops the alpha from starting (negative
  test).
- **Typed answers.** Over-long, non-numeric or malformed input gets a uniform `invalid_request`; an equivalent numeric form
  is graded per `numeric.v1`.
- **Regression.**
  - The existing 15 backend tests and 34 browser checks still pass, extended to the new lesson (the browser checks cover
    the second lesson at 360, 390, 768 and 1440 px, keyboard focus on stage change, RTL and no term/operator wrapping in
    worked expressions).
  - The default app build and the AUTH-017 demo are unchanged.
  - The documentation checks pass.
- **Unchanged limits:**
  - no new dependencies;
  - no database writes or persistence;
  - no model, provider or paid calls;
  - no uploads or real people;
  - loopback only and default-disabled.
- **Review.** An independent AI review of the source and tests (recorded as AI), with corrections applied before the
  commit.
- **Budget.** Two engineering days and at most two correction cycles, as for AUTH-023.

**Ownership (concurrent agents, disjoint files):**
- **backend worker:** `backend/teaching_alpha/`, `backend/tests/teaching_alpha/`.
- **content author:** the new lesson bundle module only. Its arithmetic and science facts are checked by root.
- **frontend worker:** `web/src/teaching_alpha/`, `web/alpha/`, `web/vite.alpha.config.mjs`.
- **review agent:** `tools/browser/alpha-smoke.mjs` and the review receipt.
- **root:** integrates and owns the records.

**Not included:**
- DEV-013 activation, AG-UI or SSE, persistence or accounts;
- parent reports;
- F3 or F4 phase passes;
- any upload or scanner work (a separate held workstream);
- normal app integration or deployment.

## 4. Unchanged holds
- The scanner is **not qualified**. The official definitions-rights question is open (assessment
  `clamav-definitions-rights-assessment-2026-12-07/README.md` §3, §5, §10).
- The AUTH-054 enquiry is **held** (AUTH-055).
- Upload-security checks are unchanged. Upload qualification stays a separate workstream.
- PR 40 is unmerged.
