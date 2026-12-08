# Transfer question and support labels: implementation contract (AUTH-058)

Root-owned. Authority: AUTH-058 (founder, 8 December 2026), with the founder's conditions in `APPROVALS.md`. It
implements `evidence/transfer-question-proposal-2026-12-08.md` as reviewed. **§4 amends that proposal** (an explicit
alpha evidence record), so §4 is implemented only after its own independent review (see §9).

This contract supersedes, without editing them, the summary rules in `connected-alpha-contract.md`,
`content-driven-alpha-contract.md` and `alpha-refinements-contract.md`. Their other rules still apply.

- **Branch:** `codex/transfer-question-2026-12-08`, from records head `bfe54df6`. Its code is identical to the AUTH-057
  checkpoint `56e25c392a1b8184cdc737ba6ad6096be63eef9a`, which stays unchanged.
- **Limits:**
  - 1 engineering day;
  - 2 new correction cycles (content and code counted separately; the AUTH-057 allowance stays exhausted);
  - no mastery scoring, dependencies, accounts, saved progress, AI calls, uploads, deployment or spending;
  - loopback only; not an F3 or F4 pass; PR 40 unmerged; qualification holds unchanged.

## 1. Meaning of the support categories (founder definition)
- **`fresh_unassisted`:** a **new application** answered **without hints** and **without answer-revealing feedback for
  that item** before answering. Prior teaching (the explanation card, and item 1 with its feedback) is allowed and stays
  acknowledged. It is never described as "unexposed", "untaught" or "proof of independent understanding".
- **`after_explanation`:** no hint, but either the item is in the taught situation, or earlier corrective feedback in
  this session covered the same idea or procedure.
- **`hint`:** at least one hint used.

## 2. Learner wording (replaces the proposal's draft)
| Category | Label (Egyptian Arabic) | What it conveys |
|---|---|---|
| `hint` | بتلميح | a hint was used |
| `after_explanation` | من غير تلميح، بعد شرح أو تصحيح لنفس الفكرة | no hint, but after teaching or correction on the same idea |
| `fresh_unassisted` | موقف جديد بعد الشرح، من غير تلميح (reviewer suggestion; content review decides) | a new situation and no hint. It says nothing about "no explanation"; the note states that every question came after the explanation |

- **Summary note** (melting, new text in content):
  - every question came after the explanation;
  - only the "new situation" row is an application in an unfamiliar situation without a hint;
  - one answer is not a measure of learning;
  - nothing is measured as mastery or saved.
- **Fractions** keeps its own note; only its labels change.
- **Picker copy** (`messages.ts`): it describes an explanation, then a question with hints, then questions. It does not
  call later questions "on your own".
- Final wording is subject to the content review.

## 3. Melting v3 content
- **Order:** item 1 guided choice (2 hints) → **transfer** (choice, 0 hints, phase `transfer`) → prediction (numeric,
  50) → reason (choice).
- **Unchanged:** items 1, prediction and reason keep their reviewed text.
- **Updated:** version 3; review ref `review.auth-058-melting-ai`; rights `source_ref` `:3` and the restrictions text;
  intro and summary note for four steps; new digest; new receipt
  `development/evidence/transfer-question-2026-12-08/melting-v3-content-review.md`.
- **Transfer question (rusting).** A wet iron nail rusts inside a sealed glass jar on a scale reading ٣٥٠ جرام. Options:
  more than ٣٥٠, less than ٣٥٠, ٣٥٠ exactly (correct; the option id is not `a`).
- **Scientific assumptions** (founder condition). They are stated in the prompt, or shown by the content review to be
  implied unambiguously:
  1. the sealed jar and **all** its contents stay on the **same** scale the whole time;
  2. nothing enters or leaves; the jar is airtight, and the oxygen used is the air already inside;
  3. the intended model ignores measurement noise; the scale is treated as accurate.
- **Further constraints:**
  - The jar is rigid, so the inflating-bag buoyancy issue does not arise.
  - The options are numeric predictions, without the card's phrase "زي ما هي".
  - The transfer feedback names the misconception and the step to apply.
- **Card sentence:** the content agent may broaden the card's closed-container sentence (far transfer) only if the
  content review asks for it; that is then covered by the new digest.

## 4. AMENDMENT: explicit alpha evidence record (AI-reviewed, corrections applied)
**Review:** claude-opus-5-5, read-only, ACCEPT WITH CORRECTIONS (4 blocking, 5 non-blocking). All are applied below;
this is a design correction before implementation, not a correction cycle.

**Problem.** The core state machine classes unhinted practice attempts as `independent`
(`backend/modules/tutoring/state_machine.py`). The current alpha summary reads `evidence_class` for its `assisted`
flags. The founder requires that a misleading core label never becomes authoritative learning evidence.

**Design (service layer only; `backend/modules/**` untouched).**
- **Record.** After every graded answer, the service appends one immutable `AttemptEvidence` to the in-memory
  `_Session`. It is never persisted and is used only to build the summary:
  ```
  AttemptEvidence(position, phase, item_id, item_version, correct: bool,
                  hints_used: int, answer_revealed: bool,
                  prior_teaching: bool,                       # always True: the explanation stage precedes item 1
                  prior_feedback_seen: bool,                  # any corrective feedback shown earlier in this run
                  prior_feedback_reveals_item_answer: bool,   # earlier feedback states or eliminates THIS item's answer
                  answered_before_in_this_browser_session: bool,
                  source_available_at_submit: bool,
                  novelty: 'new_situation' | 'taught_situation',
                  support: 'hint' | 'after_explanation' | 'fresh_unassisted')
  ```
- **Where each field comes from** (built inside `_advance` from `result.emitted_event` and `result.grade_decision`,
  returned with `core` and stored in the same `replace()`):
  - `hints_used`, `answer_revealed`, `correct`: this submit's core event and grade decision.
    - `answer_revealed` is **always False in the alpha**: the core sets it only through `reveal_worked_answer`, which the
      alpha never sends. The service asserts `event.answer_revealed is False`.
    - "No answer-revealing feedback for that item" holds by the flow: feedback is shown only after the single submit, and
      each item is answered once per run.
  - `novelty`: `new_situation` iff the item phase is `transfer`; otherwise `taught_situation`.
  - `prior_feedback_seen`: by position. True at position 1 or later, **including the transfer**, because item 1's
    feedback teaches conservation for melting. This preserves that exposure in the record.
  - `prior_feedback_reveals_item_answer`: True at position 1 or later, except for phase `transfer`, where it is False.
    - For the transfer this is a **content claim**, backed by the §6 sequence test and the content review.
    - Deriving it from position is a conservative over-approximation for every other item. Only a `transfer` item, which
      the registry allows at index 1 only, can carry False at position 1 or later.
  - `answered_before_in_this_browser_session`: when `start()` replaces an existing session, it carries over an in-memory
    frozenset of the `(item_id, version)` pairs already answered. The field is True if this item is in that set.
    - This is not persisted, so it is not saved progress.
    - **Interface rule (found by the browser-checks agent):** "ابدأ من جديد" on the summary and "ارجع لقائمة الدروس"
      return to the intro or picker **locally** and keep the cookie; they no longer call the server `reset`. The next
      `start` replaces the live session, which carries the set forward. Otherwise a learner restarting melting in the
      interface would get `fresh_unassisted` again after seeing the transfer answer.
    - The `reset` endpoint is unchanged and still deletes the session.
    - **Side effect (accepted, recorded):** a page reload after either button shows the previous step or summary again,
      because the in-memory session lives until the next `start` or its 30-minute expiry. Nothing is saved.
    - **Residual gap:** after an explicit API `reset`, a session expiry (30 minutes), a new tab or another browser, the
      server cannot know.
  - `source_available_at_submit`: `_source_allowed(core)` read before the submit. It is False on the transfer.
  - `prior_teaching`: True.
- **The rule** is a pure function
  `support(novelty, hints_used, answer_revealed, prior_feedback_reveals_item_answer, answered_before)`:
  1. `hint` if `hints_used > 0`.
  2. Otherwise `fresh_unassisted` iff all of these hold:
     - `novelty == 'new_situation'`;
     - `answer_revealed` is false;
     - `prior_feedback_reveals_item_answer` is false;
     - `answered_before` is false.
  3. Otherwise `after_explanation`.
  - `fresh_unassisted` is the same whether the answer is right or wrong.
- **Alpha hint count.** `_Session.pending_hints` is incremented only when `apply('request_hint')` succeeds in
  `_advance`, and is reset at `start_practice` and after each submit.
- **Authority:**
  - The summary rows, their `assisted` flags (`hints_used > 0`) and the `support` map are derived **only** from
    `AttemptEvidence`.
  - The core `evidence_class` is **not read** for anything the learner sees.
  - The ledger projection call stays as an **integrity count check only**.
- **Consistency guard** (summary fails closed with 503):
  - `pending_hints` differs from `event.hints_used` at submit;
  - the record's `item_id` or `item_version` differs from the event's;
  - `answer_revealed` is True;
  - a `fresh_unassisted` record has `source_available_at_submit` True;
  - `len(evidence) != len(events)`, or the projection's `applied_event_count` differs;
  - the item total is not in `(2, 3, 4)` (`service.py`'s total check changes from `(2, 3)`);
  - a core class is `exposed` or `ambiguous`.
  - **Registry:** a lesson's items must have distinct `(id, version)`, so `exposed` cannot arise from reuse. This fails at
    load time.
- **Stated limitation (record in the evidence README):**
  - The core `project_objective_mastery` still counts unhinted transfer, prediction and reason attempts as
    `independent`, and derives a transient status from them (e.g. `developing`, `independent_count`, `review_due_at`).
  - That is an in-memory integrity check only. It is never shown, persisted or treated as evidence, and must not be
    reused outside this alpha.
  - A test asserts that the summary JSON has exactly the specified keys and contains no `status`, `independent`,
    `evidence_class` or `review_due`.
- **Lifecycle:**
  - Replay of an applied command appends nothing.
  - Lesson switching and the interface's restart or back buttons replace the session and its records, but keep the
    answered-items set.
  - Stale revisions and the action cap are unchanged.
- **HTTP (additive):**
  - `summary` keeps its row objects `{correct, assisted}`.
  - `assisted = hints_used > 0` equals the core `assisted` on every reachable path.
  - It adds the `transfer` row (melting) and `support: {<row>: category}`, with `support` keys in row order.
  - Key order: fractions `first, practice, note, support`; melting `first, transfer, practice, reason, note, support`.
- **What it does not do:** no new endpoint, no persistence, no scoring, and nothing exposes the records beyond these
  summary fields.

## 5. Ownership (disjoint)
| Owner | Files |
|---|---|
| root | this contract, records, `lessons/types.py`, integration, receipts, the reviewers' sequence capture |
| content | `lessons/__init__.py`, `lessons/melting.py`, `tests/teaching_alpha/test_lessons.py` |
| backend | `teaching_alpha/service.py`, `tests/teaching_alpha/test_content_api.py` (`test_api.py` only if an assertion is inaccurate; see §7) |
| frontend | `web/src/teaching_alpha/*` |
| browser checks | `tools/browser/alpha-smoke.mjs` |
| reviewers | read-only; separate content and code reviewers |

Not touched: `backend/modules/**`, `views.py`, `fractions.py`, `tools/run_postgres_smoke.py`. Agents make no git writes
and start no servers.

## 6. Required tests
- **Registry:**
  - the shapes `(guided, practice)`, `(guided, practice, reason)` and `(guided, transfer, practice, reason)` are
    accepted;
  - a transfer item is choice kind, has 0 hints and must be second;
  - negatives for each rule.
- **Core drive:** melting v3 runs through the core with 4 events.
- **Sequence test (founder condition): earlier responses neither reveal nor eliminate the transfer answer.**
  - The test enumerates every learner-visible string before the transfer submission, from actual service views:
    - picker, intro, explanation stage and card;
    - item 1 question, both hints, all three feedback lines;
    - the transfer question.
  - It asserts that none contains the transfer cue words, any phrase from a reviewed list stating conservation for a
    non-melting change, or the correct option's text or key phrase.
  - It asserts that none states or implies an ordering of masses (more or less) for rusting.
  - The content reviewer separately reads the full captured sequence for elimination by meaning.
- **`support()`:** an exhaustive table over every input combination.
- **No other item is fresh:** across all lessons, no item at position 1 or later other than the transfer is ever
  `fresh_unassisted`.
- **Restart:** restarting the same lesson makes the transfer `after_explanation` on the second run.
- **Transfer specifics:** a hint request on the transfer gets 409; a wrong transfer answer is still `fresh_unassisted`.
- **Guard mutations:** evidence shorter or longer than the events; a mismatched `item_id`; `pending_hints` disagreeing
  with the event. Also, a monkeypatched `pending_review` grade gives 503 with no record stored.
- **Projection fields absent:** none of the projection fields appear in the response.
- **Frontend:** the validator rejects an unknown `support` value, misordered keys, a support map missing a row, an
  `assisted` flag that contradicts its support value, and a `transfer` row without a `reason` row.
  - The client cannot tell which lesson a summary belongs to, so "a transfer row for fractions" is enforced as "a transfer
    row without a reason row" (code correction cycle 1).
  - It is tested in the browser smoke through tampered responses, because there is no frontend unit-test framework.
- **AttemptEvidence:**
  - one record per graded answer;
  - none on a replay;
  - reset on lesson switch;
  - the consistency guard fails closed when a record disagrees with its core event, or when counts mismatch (both
    mutation-checked);
  - the summary never reads `evidence_class` (a test monkeypatches the core class to a misleading value and shows the
    summary is unchanged).
- **HTTP:**
  - melting with and without a hint on item 1, transfer right and wrong;
  - fractions with and without a hint;
  - the card is hidden on the transfer;
  - no leaks for the transfer;
  - `has_next` is correct for 4 items;
  - mismatched answer fields, replay, stale revision and action cap on the transfer.
- **Updated assertions:** fractions and melting exact-shape assertions are updated to the new keys, order and labels,
  and every change is listed in the evidence README. None is deleted to make a test pass.
- **Browser:**
  - the 4-step melting walk;
  - support label text on every summary row for both lessons;
  - the transfer question at 360, 390, 768 and 1440 px (stacked on phones);
  - fresh phone screenshots inspected.

## 7. Transparency about changed assertions
The founder authorized updating tests that would otherwise preserve inaccurate assertions. Any edit to an existing
assertion (including in `test_api.py` or the original 34 browser labels) is listed with its reason in
`development/evidence/transfer-question-2026-12-08/README.md`.

## 8. Checks that apply
- `make test-alpha` and the full backend `pytest -k 'not postgres_integration'`;
- `tsc` and the default web build unchanged;
- `make alpha-build`, then `tools/browser/alpha-smoke.mjs` against `make alpha-serve`;
- `validate_project`, `check_foundation`, `model_economics` and the tools suite;
- CI (Foundation, Dependency readiness, Local skeleton) followed to completion. The KEV pin expires 2026-12-14T13:56Z.

## 9. Review gates
1. **§4 amendment review** (AI, read-only), before any §4 code.
2. **Content review** (AI, fresh agent, not the author):
   - science and the assumptions in §3;
   - the full learner-visible sequence for reveal or elimination;
   - wording honesty against §1 and §2.
3. **Code review** (AI, a separate agent from the content reviewer).

All reviews are recorded as AI only. Educator and native-speaker review stay outstanding.

## 10. Correction cycles used
- **Content 1 of 2:** the content review, round 1.
- **Code 1 of 2:** the code review findings F1–F5 and F8. F6 is recorded and F7 was resolved by the content cycle.
- **Recorded for the founder, not changed:** the fractions intro says «لوحدك». That is fractions learner text, outside
  AUTH-058's authorization.
- **Recorded, not fixed:** a fast double click on "ابدأ من جديد" can skip the intro (harmless).
