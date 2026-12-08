# AUTH-058 transfer question and support labels: evidence

Branch `codex/transfer-question-2026-12-08`. Contract: [../../transfer-question-contract.md](../../transfer-question-contract.md).
Proposal: [../transfer-question-proposal-2026-12-08.md](../transfer-question-proposal-2026-12-08.md). Local demonstration
only; **not** an F3 or F4 pass. The AUTH-057 checkpoint `56e25c392a1b8184cdc737ba6ad6096be63eef9a` is unchanged.

## What was built
- **Melting v3.** The order is: item 1 (guided choice, 2 hints) → a new **transfer** question → prediction (50) →
  reason.
  - The transfer: a wet iron nail rusts inside a sealed, thick glass jar containing air, which stays on the same scale
    (٣٥٠ جرام). The learner chooses more / less / exactly ٣٥٠ (correct: `c`).
  - The prompt states the founder's assumptions:
    - the jar and everything in it stay on the same scale;
    - nothing, not even air, enters or leaves;
    - the scale is treated as accurate.
  - It does **not** say where the oxygen comes from. Content review round 1 found that sentence pre-answered a
    distractor.
- **Registry rules:**
  - three shapes are allowed: `(guided, practice)`, `(guided, practice, reason)` and `(guided, transfer, practice,
    reason)`;
  - a transfer must be second, choice kind, with 0 hints;
  - `(id, version)` pairs must be distinct;
  - placeholder reviewer entries are refused.
- **Explicit alpha evidence record** (contract §4):
  - One in-memory `AttemptEvidence` is stored per graded answer. It records:
    - hint use;
    - answer reveal (always False in the alpha);
    - prior teaching;
    - prior feedback seen;
    - whether earlier feedback reveals this item's answer;
    - item novelty;
    - whether the item was answered earlier in this browser session;
    - card availability at submit.
  - `support()` maps each record to `hint`, `after_explanation` or `fresh_unassisted`.
  - The summary is built **only** from these records. The core `evidence_class` is used only by the fail-closed guards
    and the ledger count, never for learner output.
  - The guards recompute every record against its core event and refuse (503) on any mismatch.
- **Learner wording:**

  | Category | Label |
  |---|---|
  | `hint` | «بتلميح» |
  | `after_explanation` | «من غير تلميح، بعد شرح أو تصحيح لنفس الفكرة» |
  | `fresh_unassisted` | «موقف جديد بعد الشرح، من غير تلميح» |

  - The transfer row is titled «سؤال الموقف الجديد», and melting's prediction row «سؤال التوقّع».
  - Picker: «كل درس فيه شرح، وبعده سؤال تقدر تاخد فيه تلميح، وبعده أسئلة تانية.»
  - The melting note says every question came after the explanation, and that one answer is not a measure of learning
    and nothing is saved.
- **HTTP:** additive.
  - `summary.support` is added, plus the melting `transfer` row.
  - Key order: fractions `first, practice, note, support`; melting `first, transfer, practice, reason, note, support`.
  - `assisted = hints_used > 0`, the same values as before on every reachable path.
- **Interface:** "ابدأ من جديد" and "ارجع لقائمة الدروس" go back locally and keep the cookie. The next start then
  carries forward the answered-items set, so a restarted melting run labels the transfer `after_explanation`.

## Reviews (all AI; no educator or native-speaker review)
| Review | Reviewer | Result |
|---|---|---|
| §4 amendment (design) | claude-opus-5-5, read-only | ACCEPT WITH CORRECTIONS (4 blocking, 5 non-blocking). All were applied to the contract before any §4 code, as a design correction, not a correction cycle |
| Content (melting v3) | claude-opus-5-5, fresh read-only agent | Round 1 CHANGES REQUIRED (1 blocking). Applied as content cycle 1 of 2. Round 2: see [melting-v3-content-review.md](melting-v3-content-review.md) |
| Code | claude-opus-5-5, separate read-only agent | ACCEPT WITH CORRECTIONS (2 blocking, 6 non-blocking). F1–F5 and F8 applied as code cycle 1 of 2; F6 recorded; F7 resolved by the content cycle. Re-check: see WORK-LOG/handoff |

The content and code reviewers were separate agents. Every reviewer is from the same model family as the authors; that
independence limit is recorded.

## Founder conditions and how they are met
1. **Definition of `fresh_unassisted`:** a new application, without hints, with no answer-revealing feedback for that
   item. Prior teaching is acknowledged in the label, the note and the record (`prior_teaching`, `prior_feedback_seen`).
   It is never described as unexposed or as proof.
2. **Learner wording:** the labels above. The `fresh_unassisted` label itself says «بعد الشرح».
3. **Summary versus the core "independent" class:** resolved by the explicit evidence record. The remaining core
   projection is a stated limitation (below).
4. **Rusting assumptions:** stated in the prompt and reviewed.
5. **Earlier responses neither reveal nor eliminate the transfer answer:**
   - a registry-level sequence test (`test_transfer_is_not_given_away_by_earlier_strings`, with explicit commented
     phrase lists);
   - the live capture of the complete learner-visible sequence ([transfer-sequence-responses.json](transfer-sequence-responses.json),
     from [transfer-sequence-probe.py](transfer-sequence-probe.py)), read by the content reviewer for elimination by
     meaning.

## Changed existing assertions (contract §7); none deleted
- **`test_lessons.py`:**
  - phases → the 4-shape;
  - melting content shape: version 3, 4 items, source_ref `:3`, review ref auth-058, note «الأربعة»;
  - grader-kind mismatch code now applies to transfer as well as reason;
  - item lookups moved from index to id or phase (`PREDICTION`, `REASON`) because index 1 is now the transfer;
  - the core-drive answers gain the transfer;
  - the `_FIFTY` list also covers the transfer text and feedback.
- **`test_content_api.py`:**
  - the `check_view` mirror allows phase `transfer` and adds `support` to the summary keys;
  - the two-cookies test: fractions and melting summaries gain `support`; melting gains the transfer row and step;
  - full-walk table: gains the `supports` column, a fourth melting answer and one new case;
  - fractions summary keys gain `support`;
  - "three items" became "four items": phases, kinds, transfer walk and summary;
  - `has_next` melting answers `[T,T,F]` became `[T,T,T,F]`;
  - the item-cursor slice is now `items[:M_REASON]`;
  - index shifts for the practice and reason items.
- **`test_api.py`:** unchanged.
- **`alpha-smoke.mjs`:**
  - summary key lists gain `support` (and `transfer` for melting);
  - row labels moved from `includes(...)` to exact `[data-alpha-support]` matches. The old `includes` would pass
    falsely, because «من غير تلميح» is inside both new labels;
  - the stacked-layout rule now covers `transfer`;
  - message text renumbered;
  - pass B and C wrong-reason options are now derived, not hard-coded (fixes AUTH-057 note 2);
  - every melting walk gains the transfer step;
  - after "ابدأ من جديد" or "ارجع لقائمة الدروس", the old `state` refused (403/410) assertions became "session kept,
    state equals that run's summary", because these buttons no longer reset;
  - the melting practice row title is «سؤال التوقّع».

## Tested snapshot and results
Recorded in WORK-LOG and the handoff with the final commit SHA. At the corrected tree:
- `make test-alpha`: 248;
- backend: 2260 passed, 56 skipped;
- alpha build: `index-Dw3ZDY6r.js` / `index-DNezNBmr.css`;
- browser smoke: 160/160.

## Limitations
- **AI reviews only.** There is no educator or native-speaker review, and the content is not educator-approved.
- **The core projection.** `project_objective_mastery` still counts unhinted transfer, prediction and reason attempts as
  `independent`, and derives a transient status from them. It is an in-memory integrity check only: never shown,
  persisted or used as evidence, and it must not be reused outside this alpha. A test asserts that none of its fields
  appear in responses.
- **`fresh_unassisted` is one answer.** It is not proof of understanding. It records a new situation without a hint,
  after teaching.
- **Residual gap.** The answered-items set is lost after an explicit API reset, the 30-minute session expiry, a new tab
  or another browser. The transfer is then labelled `fresh_unassisted` again. The smoke pins this gap visibly.
- **Reload after "start again" or "back"** shows the previous step or summary until the next start.
- **Card wording.** The card still states conservation only for melting, so the transfer is far transfer from a
  physical change to a chemical one. Item 1 teaches that rusting is a chemical change; it never mentions mass.
- **The prediction can be answered by subtraction alone,** and the reason item is guided practice (AUTH-057 ruling).
  Both are labelled `after_explanation`.
- **Fractions intro.** It still says «لوحدك». Changing it is outside this authorization, so it is a founder decision.
- **Double click.** A fast double click on "ابدأ من جديد" can skip the intro (harmless).
- **Other limits:** sessions are in memory only; no accounts, AI calls or saved progress. The KEV pin expires
  2026-12-14T13:56Z. The scanner is unqualified and the ClamAV enquiry held. PR 40 is unmerged.
