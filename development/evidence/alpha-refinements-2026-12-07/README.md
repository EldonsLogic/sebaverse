# AUTH-057 local teaching alpha refinements: evidence

Branch `codex/alpha-refinements-2026-12-07`, from the preserved AUTH-056 checkpoint `15c93391`, which is unchanged.
Contract: [../../alpha-refinements-contract.md](../../alpha-refinements-contract.md). This is a local demonstration and
**not** an F3 or F4 pass.

## What changed since `15c93391`
1. **Melting v2: prediction and reason** (founder chose three steps).
   - **Item 2 (independent).** A sealed jar weighs 180 g empty and 230 g with ice. The learner predicts the water's mass
     after the ice melts; the expected answer, 50, is never shown before submitting. `50` and `٥٠` are graded on the
     server by the existing `numeric.v1`.
   - **Item 3 (independent).** The learner chooses the reason: the closed jar let no matter in or out, and the water is
     the same substance.
   - The summary adds a reason row for melting only. Feedback carries `has_next`, so the button reads "next question" or
     "show summary".
   - Fractions keeps its 2 items. The only change to its responses is `has_next` (raised by the frontend agent; recorded
     in the contract).
2. **Choice layout.**
   - Below 768 px, every choice list is one column, with targets at least 44 px high.
   - The checked state uses a 2 px border plus a tint, so it does not rely on colour alone.
   - The reason step's sentence-length choices stay one column at every width. This was code correction cycle 1, after
     the 768 px screenshot showed them squeezed.
3. `backend/modules/**`, `views.py`, `test_api.py` (the 15 AUTH-023 tests) and `fractions.py` are unchanged. No new
   dependency.

## Reviews (all AI; educator and native-speaker review still outstanding)
| Review | Reviewer | Result |
|---|---|---|
| Melting v2 content | claude-opus-5-5, fresh read-only agent (not the author) | R1 ACCEPT WITH CORRECTIONS (S1: reason feedback implied that "same substance" conserves mass; S2: option b copied the card's wording), applied; R2 VERIFIED WITH NOTES. Receipt [melting-v2-content-review.md](melting-v2-content-review.md). Content cycle 1 of 2 |
| Code `15c93391..4852fc39` | claude-opus-5-5, separate read-only run | ACCEPT WITH CORRECTIONS, 0 blocking. S1: untested ledger-count and item-cursor guards, so two tests were added and mutation-checked (both fail with the targeted guard clause removed). N1: dead `PHASES` removed. N2: named reason-key constant in the smoke suite. N6: the give-away detector also catches خمسون and "fifty". N3–N5 recorded in the contract. Code cycle 2 of 2 |

| Re-check of corrections `4852fc39..2b5cc54d` | claude-opus-5-5, read-only, mutation checks run on an archive copy | VERIFIED WITH NOTES. Notes, not applied because both code cycles are used: (1) the `len(events) != total` part of the summary guard is untested defence in depth (only the `applied_event_count` part is mutation-covered); (2) smoke pass B hard-codes the wrong reason `a`, and a comment still says "reason b" (a key change would fail loudly) |

Author and reviewers are the same model family in separate runs. AI review does not substitute for educator or
native-speaker review.

## Results on the final tree
- `make test-alpha`: **155 passed**.
- Full backend: **2167 passed, 56 skipped, 1 deselected**.
- `tsc` clean. The default web build is unchanged (`index-0bonSWwT.js`, `index-CWMHM6Yy.css`).
- Alpha build: `index-P30VjR26.js` (240.65 kB, 75.42 kB gzip) and `index-C5coblj_.css` (10.74 kB, 2.63 kB gzip).
- **Browser smoke, pass, 134 checks**, against `make alpha-serve` on that build. `report.json` sha256
  `a1b39d41c0be7bd02018b2d4eeb7c02df2144af4f6f0d26ddfc4aed6e3c940a9`. The report holds labels and outcomes, not learner
  text or the bundle name.
  - The first 34 fractions labels are unchanged in name and order, and none of their assertions changed.
  - Added: melting reason labels, plus layout and checked-state checks at 360, 390, 768 and 1440 px.
- `validate_project`, `check_foundation` and `model_economics` exit 0. The tools suite ran 713 tests, OK.
- **Manual walk, final build, browser pane, melting:**
  - intro (three attempts);
  - explanation "التلج بيسيح ويفضل نفس المادة";
  - item 1 with a hint;
  - item 2: `٢٣٠` graded as needing revision, with the "subtract the jar" feedback;
  - item 3: option b correct;
  - summary rows: first question correct with a hint, prediction needs revision without a hint, reason correct without a
    hint; the no-mastery note; no overflow.
- **Screenshots inspected:**
  - reason choices at 390, 768 and 1440 px (stacked at every width);
  - fractions choices at 360 px;
  - the melting summary with three rows at 360 px.
- **Smoke rerun:** the suite was rerun against the server restarted on the committed code `2b5cc54d`: pass, 134 checks,
  same `report.json` hash. The 134-check run before the commit used a server started before the final test-only and
  dead-constant edits.
- **Accessibility checks that ran:** keyboard picker and answers, focus on the stage heading, the skip link, labelled
  controls, Arabic `lang` and `dir`, no overflow, 44 px targets, and a checked state that does not rely on colour alone.
  **Not run:** screen reader, automated contrast or axe scan.

## Limitations
- **What actually checks conservation.** A learner can reach 50 on item 2 by subtracting the jar alone, without thinking
  about conservation, so the prediction step does not by itself show conservation. Only the reason step (item 3) checks
  it, and it tests recognising the explained reason, not producing it.
- **Reason step answerable by elimination:** item 1 feedback rules out option c, and item 2 feedback (correct or
  incorrect) contradicts option a. See [reason-exposure-check.md](reason-exposure-check.md).
- No educator or native-speaker review; the content is not educator-approved.
- Melting feedback a does not address option a's phrase "الفرق صغير مش باين" (a note left for the educator review).
- The picker body copy is now plural ("أسئلة"), which is also shown for fractions, a lesson with one independent
  question. It was reviewed only in code review.
- On desktop, fractions also gets the thicker checked border.
- The browser suite no longer distinguishes unparseable from incorrect numeric feedback text; only the backend tests do.
- Sessions live in memory only, for 30 minutes; there is no saving, accounts or AI calls. The KEV pin keeps the skeleton
  check green until 2026-12-14T13:56Z. The scanner is unqualified and the ClamAV enquiry is held. PR 40 is unmerged.
