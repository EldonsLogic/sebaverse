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
  - `content.py` l.7–17, l.51–96 (lesson text and items); `service.py` l.141–164, l.209–216, l.264–283;
  - `views.py` l.153–163;
  - `web/src/teaching_alpha/messages.ts`;
  - `TeachingAlpha.tsx` l.36–47.

  A second lesson cannot run without source changes.
- The repository has authored multi-subject fixtures in `evals/fixtures/curriculum-v1.json` (DEV-007): quantitative,
  science and language (German) profiles, items and rubrics. Every record is `status: draft` with `reviewer_ref: null`:
  they are authored schema fixtures, **not reviewed content**. The proposed lesson is **new original content** that follows
  that schema; it does not reuse the fixture text.
- The alpha does not call `curriculum/contracts.py` `validate_bundle` (l.250) at runtime. A read-only run on 7 December
  2026 showed the current fractions `content.BUNDLE` **passes** it, so requiring validation does not conflict with keeping
  that lesson unchanged.
- **Approval boundary.** AUTH-023 permits "fixed original content" only, and the evidence records that both correction
  allowances are used: "no further source changes without a fresh scoped decision"
  (`evidence/connected-alpha-2026-11-29.md` l.15). So the next step needs a new decision. It does not reopen any settled
  decision.

## 3. Proposed decision (proposal only; would be recorded as AUTH-056 if approved)
**Content-driven local alpha with a second-subject demonstration lesson.** This is a bounded extension of the AUTH-023
alpha. Each lesson keeps the existing two-item shape: **item 1** is a guided item with hints, and **item 2** is a fresh
independent item without hints. The summary still reads exactly two evidence events (`service.py` l.155).

**Scope**
1. **Lesson registry (`backend/teaching_alpha/`).**
   - Replace the hard-coded lesson with an allowlisted registry of authored bundles keyed by `lesson_id`. `start` takes a
     `lesson_id` from that allowlist and never a client-supplied bundle.
   - Derive item order, hint text, feedback and summary labels from the bundle. There are no lesson-specific branches in
     `service.py` or `views.py`.
2. **Science demonstration lesson.** New original content authored to the `curriculum-v1` schema; it does not reuse the
   draft fixture text. Arabic in the Egyptian register, matching the existing lesson. It is demonstration content, not
   curriculum coverage.
   - Explanation and source card on melting as a physical change, in which mass is conserved.
   - Item 1 (`choice.v1`, up to 2 hints): is melting ice a physical or a chemical change?
   - Item 2 (`numeric.v1`, no hints): "50 g of ice melts completely in a closed container. What is the mass of the water in
     grams?" The rubric is fixed as `expected` 50, `tolerance` 0, `unit` null. It asks for reasoning (conservation), not
     recall.
3. **Typed numeric answer (item 2 only).**
   - Request schema: `answer` actions carry **either** `choice` (a/b/c, as now) **or** `value`. `value` is a string of at
     most 16 characters, enforced in the alpha layer. The view chooses the field from the current item's grader. A request
     carrying both fields, or the wrong one for the item, gets `invalid_request`.
   - Grading uses the existing `numeric.v1` behaviour (`grader.py` l.84–96, l.140–195):
     - absolute tolerance;
     - leading `+`/`-` accepted;
     - Western (0–9) and Arabic-Indic (٠–٩) digits accepted, as is the `٫` decimal mark;
     - internal spaces, thousands separators, scientific notation, the Arabic comma (`،`) and Persian-variant digits
       rejected as unparseable, which grades as incorrect with feedback.
4. **Hint ladder (generic service change).**
   - The service's hint gate (`service.py` l.273) changes from "only in `practice` with no hints yet" to "on item 1 while
     revealed hints are fewer than the bundle's hint count". The bundle's hint count is 1–2 and stays within
     `MAX_HINTS_PER_ITEM = 3` (`state_machine.py` l.27).
   - The fractions lesson keeps exactly one hint, so its learner-visible flow is unchanged.
   - **Hints never state the answer**: an authored-content rule that review checks. The fresh item is unhinted, so the
     learner must finish the last step alone.
5. **Content status and review.**
   - The state machine and grader accept only `approved` items and rubrics (`grader.py` l.71–74, `state_machine.py`
     l.245–246). As in AUTH-023 (`content.py` l.33–34), the new bundle carries `status: approved` with
     `reviewer_ref: review.auth-056-local-fixture`.
   - That ref means only "checked for this local demonstration". It is **not** educator, curriculum or native-speaker
     review, and the records say so.
   - Science facts, numeric rubric values and the hint/answer rule are checked by root and by the independent AI review.
     Egyptian-Arabic register review by a native human reviewer is **open** and named as a limitation.
6. **Validation.** Every registry bundle must pass `curriculum.contracts.validate_bundle` when the server starts, or the
   alpha refuses to start. The current fractions bundle already passes (§2).
7. **Frontend (`web/src/teaching_alpha/`, `web/alpha/`, `web/vite.alpha.config.mjs`).**
   - Allowed UI changes:
     - a lesson picker on the start page;
     - a numeric input (`inputmode="decimal"`, visible label, RTL-safe digit entry, result announced to screen readers);
     - a neutral layout for lessons without art.
   - Lesson copy comes from the server. The fractions illustration appears only for that lesson.
   - After the picker, the fractions lesson's learner-visible flow and copy are equivalent to today's.
8. **Browser checks (`tools/browser/alpha-smoke.mjs`).**
   - First run the **unmodified** 34 fractions assertions behind a picker shim. Then add the new checks. Record the diff of
     the check list.
9. **Base branch.** A new branch from `main`, where the alpha lives, not the held PR 40 ingestion stack. This keeps the
   work independent of that stack's KEV pin date: skeleton goes red there after 2026-12-14T13:56Z without a refresh.

**Acceptance criteria**
- **Same flow for both lessons:** start, continue, hint, answer and summary, with no lesson-specific branches in
  `service.py` or `views.py`.
- **Server authority.**
  - Answer keys and rubric configs are absent from every response.
  - The client cannot select an unlisted lesson, item, rubric or bundle.
  - An unknown `lesson_id` gets the same uniform refusal.
- **Hints.**
  - Each revealed hint is recorded, and any hint makes the item-1 attempt **assisted**.
  - A hint request beyond the bundle's count, or on item 2, is refused without changing state.
  - The fractions lesson offers exactly one hint.
- **Numeric answers.**
  - `50` and `٥٠` are graded correct; `49` is graded incorrect with feedback.
  - Over 16 characters, both fields, or the wrong field for the item gets uniform `invalid_request`.
  - `5,0`, `5 0` and `5e1` are graded as unparseable or incorrect, never correct.
- **Summary.** Outcomes and assistance only, with no mastery, score or retention claim, for both lessons.
- **Fail closed.** A registry bundle that fails `validate_bundle`, or a record that is not approved, stops the alpha from
  starting (negative tests).
- **Memory bounds unchanged:** `_SESSION_LIMIT = 20` and the 30-minute TTL (`service.py` l.17–18). A concurrency test
  shows the 21st session is refused, whichever lesson it is for.
- **Regression.**
  - The existing 15 backend tests pass unchanged.
  - The unmodified 34 browser assertions pass for fractions through the picker shim.
  - New browser checks pass for the science lesson at 360, 390, 768 and 1440 px: keyboard focus on stage change, RTL,
    numeric input accessibility, and no wrapping of worked expressions.
  - The default app build and the AUTH-017 demo are unchanged.
  - The documentation checks pass.
- **Unchanged limits:**
  - no new dependencies;
  - no database writes or persistence;
  - no model, provider or paid calls;
  - no uploads or real people;
  - loopback only and default-disabled.
- **Review.** An independent AI review of the source, tests and authored content (recorded as AI), with corrections
  applied before the commit.
- **Budget.** Two engineering days and at most two correction cycles, as for AUTH-023.

**Ownership (concurrent agents, disjoint files):**
- **backend worker:** `backend/teaching_alpha/{service,views,urls}.py`, `backend/tests/teaching_alpha/`.
- **content author:** a new `backend/teaching_alpha/lessons/` package, holding the existing fractions content moved
  unchanged and the science bundle.
- **frontend worker:** `web/src/teaching_alpha/`, `web/alpha/`, `web/vite.alpha.config.mjs`.
- **review agent:** `tools/browser/alpha-smoke.mjs` and the review receipt.
- **root:** integrates and owns the records.

**Not included:**
- DEV-013 activation, AG-UI or SSE, persistence or accounts;
- parent reports;
- retry after a wrong answer;
- `exact-set.v1` answers;
- F3 or F4 phase passes;
- any upload or scanner work (a separate held workstream);
- normal app integration or deployment.

**Review of this proposal:** independent AI review (fresh read-only agent; not human), ACCEPT WITH CORRECTIONS: 3 blocking
(two-item numbering, a single-hint service gate, approval status of the new content), 4 should-fix and 5 missing criteria.
All are addressed in this version. The §2 citation that pointed `service.py` l.17–23 at lesson content was corrected; those
lines are session limits.

## 4. Unchanged holds
- The scanner is **not qualified**. The official definitions-rights question is open (assessment
  `clamav-definitions-rights-assessment-2026-12-07/README.md` §3, §5, §10).
- The AUTH-054 enquiry is **held** (AUTH-055).
- Upload-security checks are unchanged. Upload qualification stays a separate workstream.
- PR 40 is unmerged.
