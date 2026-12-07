# AI content review: "التلج لما يسيح" (melting-mass, version 1), AUTH-056

**Reviewer:** claude-opus-5-5, a fresh read-only review agent; AI. This is not an educator review and not a native-speaker
review.
**Date:** 7 December 2026.
**Scope:** every learner-visible string, the bundle records and both rubrics in `backend/teaching_alpha/lessons/melting.py`,
compared with `fractions.py`, the contract and `numeric.v1` parsing in `backend/modules/assessment/grader.py`.

## Round 1: CHANGES REQUIRED
1. **Blocking.** The source card stated "ده تغيّر فيزيائي" about melting, and it stays visible during item 1, so the item
   could be answered by copying. Fix: the card teaches the rule (whether a new substance forms) and the facts about ice,
   and the learner applies them. **Applied verbatim.**
2. **Should-fix.** Feedback b presented reversibility as the proof. It now gives reversibility as a supporting sign only.
   **Applied.**
3. **Should-fix.** "حاجة" changed to "مادة", because heat does enter the container. Changed in the card and in both
   practice feedback lines. **Applied.**
4. **Nit.** Added the volume misconception to the incorrect feedback. **Applied.**
5. Item 2 feedback and label: no change needed.
6. Item 1 hints and options: acceptable. Hint 2 nearly decides the answer but does not state it.
7. **Nit.** `intro_body` and objective wording. **Applied.**
8. **Should-fix.** The review label had no reviewer listed. The reviewer entry has been added (see below).
9. Science correct: change of state, same substance, mass conserved in a closed container.
10. The backend service was not yet rewired at review time (out of content scope).

These corrections were content correction cycle 1 of 2.

## Round 2: VERIFIED
- Item 1 now needs a one-step application of the rule.
- Strings are consistent.
- No new issues.
- The reviewer recomputed the learner-visible digest: `953695085e3a7f596f42bd0fbd83417325d56c1b98defa19b9fc229d6a456eeb`.

## Still open
- Native Egyptian-Arabic speaker review: none.
- Educator review: none.

The lesson carries `educator_reviewed=False` and `native_speaker_reviewed=False`.

## Addendum (root, after the code review): digest formula changed, no learner text changed
- Code review finding 8 added the lesson's `art` field to `learner_visible_digest`. Melting has `art=None`; no learner-visible
  text was changed.
- Stored digests after the change: melting `7ccf7ec6d5a598f80ed431a08197515f0c185f83a892337968881eae278e226f`
  (the round-2 value above was computed with the earlier formula), fractions `110d1acda600480a9d8351e94a978691b69d4428db94f2e5e34c6f0058abe46d`.
- This addendum is a root record, not a new review.
