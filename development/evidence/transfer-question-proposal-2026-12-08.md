# Proposal (not authorized): a fresh transfer question and honest support labels in the local alpha

**Status:** PROPOSAL ONLY. Nothing here is implemented, and implementing it needs a new founder authorization (proposed
id AUTH-058).
- The AUTH-057 checkpoint `56e25c392a1b8184cdc737ba6ad6096be63eef9a` stays unchanged (records head `c72cade4`).
- The AUTH-057 correction allowance is **exhausted** (code 2 of 2, content 1 of 2) and is not reused. This proposal
  carries its own allowance.
- An independent AI review (claude-opus-5-5) returned ACCEPT WITH CORRECTIONS (1 blocking, 5 should-fix, 5 nits). All
  are applied below; see §9.

## 1. Why
- **Founder ruling (8 December 2026):** the melting reason question is guided practice, not independent learning
  evidence.
- **Measured basis** (`alpha-refinements-2026-12-07/reason-exposure-check.md`): before the reason step, item 1's
  feedback rules out one distractor and item 2's feedback contradicts the other.
- **What is wrong today:** the summary labels both item 2 and item 3 "من غير تلميح". That is literally true, but it
  reads as independent evidence. Nothing in the alpha today is a fresh, unassisted response to a new situation.

## 2. Proposed change (one bounded unit)
### 2.1 One transfer question in melting (v3)
- **Placement:** a new item, phase `transfer`, placed **second**: right after item 1's feedback and **before** any
  feedback that states conservation of mass.
  - Item 1's feedback (`melting.py:77-84`) states only "same substance, no new substance, physical change", which
    says nothing about mass or containers.
  - The first feedback that states conservation is today's item 2 feedback, which becomes item 3.
  - The explanation card is hidden while the transfer is answered (`service._source_allowed`: state `practice` with 1
    event).
  - The card can still be opened during item 1's feedback, immediately before the transfer. That is teaching
    exposure, not corrective feedback.
- **New order:** item 1 guided choice (hints) → **transfer** (no hints) → prediction (numeric, 50) → reason (choice).
  Existing items keep their text. The transfer item may get its own `family_id` to reflect the different situation;
  nothing scores on it.
- **Example transfer question** (`choice.v1`, 3 options, 0 hints, Egyptian Arabic; final wording is subject to
  content review):
  > حطّينا مسمار حديد مبلول جوّه برطمان إزاز وقفلناه كويس، وحطّينا البرطمان على ميزان، وكان بيقرا ٣٥٠ جرام.
  > بعد أسبوع المسمار صدّى. الميزان هيقرا كام دلوقتي؟
  - a: أكتر من ٣٥٠ جرام
  - b: أقل من ٣٥٠ جرام
  - **c: ٣٥٠ جرام بالظبط (correct)**
- **Why this situation transfers:**
  - It is a **chemical** change of a solid (rusting), not melting.
  - The card's reason applies: closed container, nothing entered or left.
  - The distractors are real misconceptions: "rust is heavier, so more", which is true in open air but not in a sealed
    jar, and "the iron gets eaten, so less".
  - The options are numeric predictions. They deliberately avoid the card's phrase "زي ما هي", which would be a
    lexical cue.
  - The rigid sealed jar avoids buoyancy effects, which an inflating bag would introduce.
- **Far transfer, noted:** the card states conservation only for melting ice (`melting.py:17`), so applying it to
  rusting is far transfer (physical to chemical). A wrong answer may reflect that narrow wording rather than a firm
  misconception. Content review decides whether to broaden the card's closed-container sentence in v3 (covered by the
  new digest) or to accept and record the limit.
- **Transfer feedback** (shown after answering) names the misconception. For example, for a: the rust is heavier than
  the iron alone because it took oxygen from the air already inside the jar; nothing entered from outside, so the total
  stays the same.

### 2.2 Support labels in the summary (both lessons; fractions is a founder sub-choice, §8)
- **Derivation:** a pure server function `support(entry, event, index)`, unit-testable directly. It is evaluated per
  graded event, in order, and nothing is stored or scored:
  1. **`hint`** if `event.hints_used > 0`.
  2. **`fresh_unassisted`** only if all of these hold:
     - the item phase is `transfer`;
     - `hints_used == 0`;
     - `answer_revealed` is false;
     - `evidence_class == 'independent'`;
     - the explanation card was not available while answering, i.e. `_source_allowed` is false for that item's
       question state.
  3. **Otherwise `after_explanation`**: the card was open while answering (item 1), or earlier corrective feedback in
     this session covered the same idea or procedure. This covers every later non-transfer item, including fractions
     item 2, whose only difference from "fresh" is that item 1's feedback already stated the same procedure.
- **Fail closed:** any `exposed` or `ambiguous` core class still fails, through the existing `service.py:172-175`
  check.
- **What this rule does not check:** the registry enforces the transfer's position, but not the absence of earlier
  feedback on the same idea. That absence is verified by the AC2 string test and independent content review.

| Category (`support`) | Meaning | Learner label (draft) |
|---|---|---|
| `hint` | at least one hint used | بتلميح |
| `after_explanation` | after the explanation card or corrective feedback on the same idea | من غير تلميح، بعد الشرح أو التصحيح |
| `fresh_unassisted` | new situation, no hint, no corrective feedback on it yet, card hidden | موقف جديد، من غير تلميح ولا تصحيح |

- **Classifications:**

  | Lesson | Item 1 | Transfer | Prediction | Reason |
  |---|---|---|---|---|
  | Melting | `hint` or `after_explanation` | `fresh_unassisted` (or `hint`/`after_explanation` if the conditions fail) | `after_explanation` | `after_explanation` |
  | Fractions | `hint` or `after_explanation` | — | `after_explanation` | — |
- **Fractions visible change:** its second row label changes from "من غير تلميح" to "من غير تلميح، بعد الشرح أو
  التصحيح". Its learner content, its summary note (`fractions.py:20`) and its digest are unchanged.
- **Melting summary note (melting only):**
  - It names only the "موقف جديد" row as an answer given without hints or correction in a new situation.
  - It keeps the no-mastery sentence.
  - It says one answer is not a learning measure.
- **Picker copy** (`messages.ts:8`, today "وبعده أسئلة تحلّها لوحدك") is reworded so it no longer implies that every
  later answer is independent.
- **No mastery score.** The core ledger is unchanged; `backend/modules/**` is not edited.
  - The in-memory core event for the prediction and reason items keeps the core class `independent`.
  - The alpha **presents** them as `after_explanation`, and nothing reads that core class beyond the in-memory summary.
  - This mismatch is a recorded limitation, not an engine rewrite.

### 2.3 HTTP shape (additive; existing rows unchanged)
- `summary` keeps its row objects `{correct, assisted}` exactly, so the AUTH-023 test_api.py equality assertions
  (`test_api.py:263-264`) still pass unedited.
- It adds `transfer` for melting and a map `support: {<row>: "hint" | "after_explanation" | "fresh_unassisted"}`.
- Key order:
  - fractions: `first, practice, note, support`;
  - melting: `first, transfer, practice, reason, note, support`.
- The client validator accepts exactly these shapes.
- **Existing assertions that will change.** These exact-shape assertions will be **updated** to the additive key and
  the 4-item order. None is deleted or loosened.
  - `test_content_api.py:91, 441-447, 530-531, 551, 557, 585-588`;
  - `test_lessons.py:243` (phase list);
  - `tools/browser/alpha-smoke.mjs:371, 486` (fractions summary keys).

## 3. Exact files affected
| File | Change |
|---|---|
| `backend/teaching_alpha/lessons/types.py` | Comment and type note for the `transfer` phase (root) |
| `backend/teaching_alpha/lessons/__init__.py` | Allow shape `(guided, transfer, practice, reason)`. A transfer item is choice kind, has 0 hints and must be second (content agent) |
| `backend/teaching_alpha/lessons/melting.py` | v3 (content agent): <ul><li>version 3, review ref `review.auth-058-melting-ai`, new reviewer entry and receipt;</li><li>rights `source_ref` and restrictions text (`melting.py:111,116`);</li><li>the transfer item, rubric and feedback;</li><li>intro and summary note reworded from three to four steps (`melting.py:25,139-140`);</li><li>an optional broadened card sentence (§2.1);</li><li>new `content_sha256`.</li></ul> |
| `backend/teaching_alpha/service.py` | Pure `support(entry, event, index)`; summary `transfer` row and `support` map; item count 2–4 (`service.py:172`). Everything else is generic already (backend agent) |
| `backend/tests/teaching_alpha/test_lessons.py` | Registry shape tests, including negatives: transfer with hints, numeric transfer, transfer not second, 4-length shape. Core drive with 4 events, the AC2 string test, update of l.243 (content agent) |
| `backend/tests/teaching_alpha/test_content_api.py` | Support for every path, AC3 unit tests on `support()`, card hidden on transfer, no leaks for transfer, updated exact-shape assertions (backend agent) |
| `web/src/teaching_alpha/api.ts` | Validator for `support` and `transfer` |
| `web/src/teaching_alpha/TeachingAlpha.tsx` | Per-row support label; `transfer` phase label |
| `web/src/teaching_alpha/messages.ts` | Three support labels replacing `assisted`/`independent` (l.52-53); picker copy (l.8); transfer stage label (frontend agent) |
| `tools/browser/alpha-smoke.mjs` | Melting 4-step walk; support labels and attributes; fractions second-row label; updated key assertions (browser agent) |
| `development/CONNECTED-ALPHA.md` | Melting described as four steps, plus the new labels |
| records | This proposal; a new contract `development/transfer-question-contract.md` that supersedes, without editing, the summary rules in `connected-alpha-contract.md` and `alpha-refinements-contract.md`; evidence folder; handover files; `APPROVALS.md` (root) |

**Not touched:**
- `backend/modules/**`, `views.py`, `fractions.py`, `test_api.py` (15 AUTH-023 tests),
  `tools/run_postgres_smoke.py`;
- dependencies, persistence, accounts, uploads, AI calls, deployment, PR 40.

## 4. Acceptance criteria
1. **Transfer question:**
   - It is item 2 of melting v3, with no hints and the card hidden while it is shown (`source_available: false`).
   - It is graded on the server; the correct option is never sent before answering.
2. **No give-away (a floor, plus review).** A test lists every learner-visible string shown before the transfer
   submission:
   - picker title and summary, `intro_title` and `intro_body`, explanation title, card text;
   - item 1 title, prompt, options, hints and all three feedback lines;
   - the transfer title and prompt.

   None may contain the transfer's cue words (صدّى/صدأ), any phrase from a reviewed list in the test file that states
   mass is conserved in a sealed container for a change other than melting, or the correct option's text or key
   phrase (also listed in the test). Independent content review confirms this beyond the string check.
3. **Support categories:** computed on the server only, exactly as in §2.2.
   - HTTP tests cover: melting with and without a hint on item 1; transfer answered right and wrong; fractions with
     and without a hint.
   - Unit tests call `support()` directly. They show that a transfer is never `fresh_unassisted` with
     `hints_used > 0`, with `answer_revealed` true, with a non-`independent` class, or with the card available, and
     that a non-transfer phase is never `fresh_unassisted`.
4. **Summary:**
   - It shows the support label as text on every row.
   - The melting note names only the fresh row and keeps the no-mastery sentence.
   - The rows still show correct or incorrect for each item.
   - No percentage, score or mastery wording.
5. **Fractions:** only the second-row label, the picker copy and the additive `support` field change. The 15 AUTH-023
   tests pass unedited, and the exact-shape assertions listed in §2.3 are updated, not loosened.
6. **Unchanged rules:** lesson switching, separate sessions, replay, stale revision, action cap and kind/field
   mismatch keep working; there is a test on the transfer item.
7. **Browser:**
   - existing checks pass, adapted only for the 4-step melting walk, the new labels and the listed key assertions;
   - the transfer question renders at 360, 390, 768 and 1440 px with stacked choices on phones;
   - support labels are visible text;
   - fresh phone screenshots are inspected.
8. **Reviews:** independent AI content review and independent AI code review, recorded as AI only. Educator and
   native-speaker review stay outstanding and are not implied.

## 5. Review and test scope
- **Content review (AI, fresh agent):**
  - science of the rusting scenario (sealed rigid jar, oxygen already inside, no buoyancy issue);
  - far-transfer fairness, and whether to broaden the card sentence;
  - no give-away and no lexical cues before the transfer;
  - distractors are real misconceptions;
  - feedback is specific and gives a next step;
  - Egyptian-Arabic register (an AI language check only);
  - honesty of the support labels, the picker copy and the note.
- **Code review (AI, separate run):**
  - pure server-only derivation of support;
  - registry placement guarantees;
  - no leaks;
  - additive HTTP shape;
  - fractions compatibility;
  - updated assertions are not weakened.
- **Tests:**
  - `make test-alpha` and the full backend `pytest` (`-k 'not postgres_integration'`);
  - `tsc` and the default build unchanged;
  - `make alpha-build` and `tools/browser/alpha-smoke.mjs` against `make alpha-serve`;
  - `validate_project`, `check_foundation`, `model_economics` and the tools suite;
  - CI (Foundation, Dependency readiness, Local skeleton) followed to completion.

## 6. Limits
- About 1 engineering day, at most 2 correction cycles (content and code counted separately, as before).
- Concurrent agents on disjoint files, as in AUTH-056 and AUTH-057.
- The usual restrictions hold: no new dependencies, accounts, saved progress, AI calls, uploads, deployment, real
  learners or spending; loopback only; not an F3 or F4 pass; PR 40 unmerged.
- **The KEV pin expires 2026-12-14T13:56Z.** After that, the skeleton CI check turns red until an authorized refresh,
  so the work should finish before then or record the expiry honestly.

## 7. Known limits of the proposal itself
- **One transfer answer is a single data point.** It can be guessed (1 in 3) and is not a learning measure; the note
  says so. QUALITY-BAR §3 asks for held-out, delayed transfer, which this does not provide and does not claim.
- **The transfer follows teaching.** "Fresh" means a new situation with no hint or corrective feedback on it; it does
  not mean untaught. The card was available just before, during item 1 and its feedback.
- **Far transfer.** Physical to chemical (§2.1): a wrong transfer answer is ambiguous between misconception and the
  card's narrow wording, unless content review broadens the card.
- **Core and summary disagree on two items.** The core in-memory event still classes the prediction and reason items
  as `independent`. Only the alpha presentation reclassifies them, which is acceptable only while nothing persists or
  scores.

## 8. Decision needed from the founder
Authorize AUTH-058 as proposed (melting v3 with the rusting transfer question second, plus support labels), or name
changes. One sub-choice can be decided now: whether the support labels also apply to **fractions**.
- Recommended: yes, for consistency and honesty. Its second answer follows corrective feedback on the same procedure,
  so only its second-row label and the picker copy change.
- Otherwise: melting only, with fractions labels unchanged.

## 9. Proposal review record
Independent AI review: claude-opus-5-5, a fresh read-only agent; **not** educator or native-speaker review. Verdict:
ACCEPT WITH CORRECTIONS.
- **Confirmed:**
  - the ordering claim;
  - the card is hidden during the transfer;
  - hints cannot reach the transfer;
  - the rusting science (rigid sealed jar);
  - classifying fractions item 2 as `after_explanation` is justified;
  - the HTTP change is additive for `test_api.py`;
  - `views.py` needs no change;
  - the fractions digest is unaffected.
- **Applied:**
  - **B1:** complete, ordered, fail-closed rule.
  - **S1:** lexical cue removed; numeric options; AC2 extended to key phrases.
  - **S2:** placement-only guarantee stated.
  - **S3:** updated assertions and missing files listed.
  - **S4:** pure `support()` with unit tests.
  - **S5:** far transfer recorded, and content review asked to judge it.
  - **N1–N5:** applied (card exposure before the transfer, label wording, melting-only note, melting v2 text locations,
    optional `family_id`).
