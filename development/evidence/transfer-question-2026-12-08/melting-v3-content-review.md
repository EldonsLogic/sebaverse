# Melting v3 content review receipt (AUTH-058)

**Reviewer:** claude-opus-5-5, a fresh read-only agent that did not author the content. This is an **AI review only**;
there is no educator or native-speaker review.

**Scope:**
- the rusting transfer question: its science and the founder's stated assumptions;
- the complete learner-visible sequence before the transfer submission, judged for reveal or elimination by meaning,
  using the live capture `transfer-sequence-responses.json` (from `transfer-sequence-probe.py`);
- honesty of the support labels, stage label, intro, summary note and picker copy against the founder's definition;
- Egyptian Arabic quality;
- feedback quality.

## Round 1 (8 December 2026): CHANGES REQUIRED (1 blocking, 7 non-blocking)
1. **Science (non-blocking).**
   - The answer «٣٥٠ جرام بالظبط» is correct under the stated model, and all three founder assumptions are stated in the
     prompt (same scale with all contents; nothing in or out, not even air; no measurement error).
   - The edge cases raise no problem: the oxygen limit, water taken up by hydrated rust, the rigid jar, buoyancy and the
     pressure drop.
   - Wording fixes: «أتقل من الحديد اللي اتكوّن منه»; feedback c should call the rusting, not the rust, a chemical change.
2. **Blocking: the prompt gave away option a's misconception.**
   - Nothing earlier in the sequence states or eliminates the rusting answer. Item 1, its hints and all three feedback
     lines discuss physical versus chemical change and never mention mass. The card pairs conservation with melting,
     which is ordinary teaching of the idea.
   - But the prompt's sentence saying the oxygen came from the air already inside pre-answered distractor a's reasoning,
     so the item could be solved by matching the card's words (QUALITY-BAR §3).
   - Fix: remove that sentence. Say instead that the jar has air in it and that nothing, not even air, can enter or
     leave.
3. **Labels (non-blocking).**
   - All three labels, the stage label, the picker copy and the intro meet the founder's definition: none says
     "unexposed" or claims proof.
   - Refinements:
     - **(a)** the note should say «في موقف مختلف عن الشرح» rather than «مش مألوف», so it stays true on a restarted run;
     - **(b)** the fractions intro says «لوحدك». That is fractions learner text, outside the AUTH-058 authorization
       (fractions labels and picker copy only), so it is **recorded for the founder, not changed**.
4. **Egyptian Arabic (non-blocking):**
   - use «صدّي», not «صدّى»;
   - add «الصدا (الصدأ)» at first mention;
   - «احسب كتلة» instead of «عدّ»;
   - the practice row title «السؤال الجديد» sits confusingly beside «سؤال الموقف الجديد». The practice row title is
     frontend copy, so it was fixed in code correction cycle 1 as «سؤال التوقّع» for melting.
5. **Feedback (non-blocking):**
   - a and b name the misconception and the step to apply; b's list should include the water;
   - c confirms the answer concisely;
   - none lectures beyond the item.

**Applied** as content correction cycle 1 of 2: every item above except 3(b), which is recorded only. The new content
digest is `e47fb29a40b203e8207fd67e6c1fe8aaf931c4aecd0623ed5fb8539ebd2de5be`.

## Round 2 (8 December 2026): VERIFIED WITH NOTES
The same reviewer re-read `melting.py`, `messages.ts`, the row-label code and a fresh live capture taken from the
restarted server on the corrected build.
1. **The blocking finding is resolved.** The oxygen-source sentence is gone, and all three founder assumptions are still
   stated. The learner now has to work out for themselves why the heavier rust does not raise the reading.
2. **The science wording is resolved.** The placement of «وكوّن الصدا (الصدأ)» in feedback c is confirmed as correct and
   natural.
3. **Reveal or elimination:** nothing in the picker, explanation, item 1, its hints or any item-1 feedback says anything
   about mass in rusting. The card's sentence is ordinary teaching, and the prompt no longer pre-empts a distractor.
4. **Wording:** honest. The live summary shows the transfer as `fresh_unassisted` and the rest as `after_explanation`.
   The note is true on a restart.
5. **Feedback:** resolved.
6. **Note:** while the prediction is being answered, its stage label is still «سؤال جديد». For melting, «سؤال التوقّع»
   would be clearer. It is not dishonest as it stands. Recorded, not changed.
7. **Note:** the fractions intro «لوحدك» stays recorded for the founder.

The registry checks the content digest `e47fb29a40b203e8207fd67e6c1fe8aaf931c4aecd0623ed5fb8539ebd2de5be` against the
learner-visible text each time it loads, and the suite passes, so it matches.
