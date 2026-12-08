# Melting v2 content review (AUTH-057)

**What was reviewed:** `backend/teaching_alpha/lessons/melting.py` v2: item 1 guided choice, item 2 independent numeric
prediction, item 3 independent reason choice.

**Reviewer:** claude-opus-5-5, a fresh read-only review agent that did not author the content. This is an **AI review
only**. It is **not** an educator review and **not** a native Egyptian-Arabic speaker review; both remain outstanding.
The author was a separate content agent (also claude-opus-5-5), so the independence is limited to different agent runs of
the same model family.

## Round 1: ACCEPT WITH CORRECTIONS (0 blocking)
1. **Science.** All learner-visible text is correct at the intended level.
   - **Nit:** the water vapour in the jar and condensation outside a cold jar are idealised away; this is negligible at
     whole-gram resolution.
2. **Should-fix S1.** Reason feedback b said both reasons are needed for mass to be conserved, but a closed container
   alone conserves mass, chemical changes included. **Applied:** the reviewer's wording.
3. **Should-fix S2.** Option b copied the source card's and item 1 feedback's exact phrasing, so it could be matched on
   surface wording. **Applied:**
   - option b (and option c) reworded;
   - option a and the stem reworded so that option a no longer disputes a stem assertion (a cue);
   - item 3 recorded as recognition of the explained reason (see limitations).
4. **No give-away: confirmed.** `50`, `٥٠` and خمسين are absent from every learner-visible string before item 2 is
   submitted. This is enforced by `test_melting_prediction_is_not_given_away`. The closed container is explicit in items 2
   and 3.
5. **Nits.**
   - Feedback c qualifier: **applied**.
   - Explanation title, now "التلج بيسيح ويفضل نفس المادة": **applied**.
   - Item 1 prompt wording: **not applied**; the reviewed v1 wording is kept.
6. **Feedback quality and honesty.** Feedback is specific and next-step, with no personal labels. The intro and summary
   note describe three attempts and make no mastery claim.

These corrections were content correction cycle 1 of 2.

## Limitations recorded
- **Item 2 conservation bridge.** A learner who never considers conservation will very likely still subtract and get the
  right answer. A correct item 2 mostly shows the subtraction and near transfer from the card's example, not that the
  learner rejected "mass shrinks". Item 3's option a partly compensates.
  - A future variant could ask for the jar-plus-water mass (an unchanged total), given separate jar and ice masses.
- **Item 3 is recognition.** It tests recognising the reason that was explained, not producing it. The source card is
  hidden during items 2 and 3, so it relies on recall.

## Round 2: VERIFIED WITH NOTES
- Every applied change was checked line by line: S1 and S2 are fixed, and the new stem, option a, feedback c and the
  explanation title are correct and contain no give-away. The reviewer entry correctly names the AI reviewer.
- Notes, not applied: option b is longest by 3 characters, which is not a meaningful cue. Feedback a could also address
  the phrase "الفرق صغير مش باين"; this is left for the educator review to keep the verified text stable. One source line
  is longer than usual.
- Learner-visible digest: `1f7fe8ff58e888d99f3aba6abbda8a3b1fbc2aa1a2445d851a3e61a6d0f40cd3`. `make test-alpha`: 151 passed.
- Educator review and native Egyptian-Arabic speaker review are still open.
