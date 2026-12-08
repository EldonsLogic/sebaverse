# Does anything shown before the reason step reveal its answer? (founder request after AUTH-057)

Records only; no code was changed. Checkpoint `56e25c392a1b8184cdc737ba6ad6096be63eef9a` is unchanged.

**Method.**
- Read-only HTTP probe [reason-exposure-probe.py](reason-exposure-probe.py) against the running local alpha
  (`127.0.0.1:5175`, alpha build `index-P30VjR26.js`, code `2b5cc54d`). It used fresh synthetic in-memory sessions.
- Raw learner-visible responses: [reason-exposure-responses.json](reason-exposure-responses.json), sha256
  `348877f924385c87237259593fd95e4012e9bb9d4a1b78f223490cefa8136f02`. It contains no cookies or tokens.
- In the raw file the labels `intro` and `explanation` are shifted by one: `intro` holds the explanation stage, and
  `explanation` holds item 1's question.
- Paths captured:
  - item 1 with both hints, plus feedback for every option;
  - item 2 feedback for correct (`50`), incorrect (`230`) and unparseable (`5 0`) answers;
  - item 3 and its correct feedback;
  - the summary.

**The reason step** (item 3, `source_available: false`, no hints). Correct option: b.
- a: "المية بتاخد حجم أقل من التلج، فكتلتها في الحقيقة أقل شوية والفرق صغير مش باين."
- b: "الغطا منع أي مادة إنها تدخل البرطمان أو تطلع منه، والمية دي هي التلج نفسه بعد ما ساح."
- c: "التلج وهو بيسيح بيتحوّل لمادة جديدة، والغطا منعها تخرج فكتلتها فضلت زي كتلة التلج."

## What the learner sees before item 3, quoted from the responses

| Source | When visible | Exact wording relevant to item 3 | Classification |
|---|---|---|---|
| Explanation card (stage text and "source card") | Explanation, item 1 and its feedback; **not** during items 2 and 3 or item 3's feedback (`source_available: false`). Available again only at the summary, after grading | "…والسائل ده مية، يعني نفس المادة اللي التلج معمول منها…" and "ولو التلج ساح في وعاء مقفول، الكتلة بتفضل زي ما هي، لأن مفيش مادة دخلت الوعاء ولا خرجت منه." | **Ordinary teaching exposure.** It states the principle that option b applies, in different words. It is not visible while item 3 is answered, so the learner must recall it. It is the lesson being taught, not a leak. |
| Item 1 hint 1 | Item 1, only if requested | "بص على المادة قبل وبعد: التلج كان معمول من إيه؟ والسائل اللي في الكوباية معمول من إيه؟" | Ordinary scaffolding for item 1; it asks a question rather than stating the answer. |
| Item 1 hint 2 | Item 1, only if requested | "…فكّر التغيير ده عمل مادة جديدة ولا لأ." | Ordinary scaffolding; it asks a question. |
| Item 1 feedback a | After item 1, if a | "التلج والمية نفس المادة… مفيش مادة جديدة اتكوّنت، فده تغيّر فيزيائي." | **Direct statement that removes distractor c** ("بيتحوّل لمادة جديدة"). Every path gets one of a, b or c. |
| Item 1 feedback b | After item 1, if b | "…هنا السائل لسه مية… مفيش مادة جديدة، فده تغيّر فيزيائي." | Same: removes distractor c. |
| Item 1 feedback c | After item 1, if c | "…نفس المادة لسه موجودة بحالة تانية، وده تغيّر فيزيائي." | Same: removes distractor c. |
| Item 2 feedback, correct | After item 2, if correct | "…وكتلة المية طلعت زيها بالظبط. السؤال الجاي هيسألك ليه." | **States exact equality, which contradicts distractor a** ("أقل شوية"). It also announces the "why" question. It does not state option b's reason. |
| Item 2 feedback, incorrect | After item 2, if incorrect | "…ولو خلّيت المية أخف من التلج، راجع ده: كتلة المية هنا بتساوي كتلة التلج." | **Directly rebuts distractor a's misconception** (water lighter). It does not state option b's reason. |
| Item 2 feedback, unparseable | After item 2, if unparseable | "ما قدرناش نقرا الرقم ده…" | Nothing relevant. |
| Item 3 stem | Item 3 | "أنهي تفسير صح لكتلة المية اللي في البرطمان المقفول بعد ما التلج ساح؟" | Neutral. It names the closed jar, which the founder required. |

## Finding
- **No learner-visible response states the correct option or its specific wording before item 3.** Hints and the card
  are ordinary teaching exposure, and the card is hidden during item 3.
- **Prior feedback does directly rule out both distractors:**
  - every item 1 feedback says no new substance forms, which eliminates c;
  - item 2 feedback for correct and for incorrect answers says the water's mass equals the ice's mass exactly, which
    contradicts a.
- A learner who answered item 2 with a number (right or wrong) can therefore reach b by elimination, using statements
  the lesson just gave them, without reasoning about the closed container. Only the unparseable path skips the item 2
  statement; it still eliminates c.

## Interpretation of the reason result
- A correct reason answer shows the learner **accepted and recognised the explanation they were given, and did not
  pick a contradicted option**. It is **not** independent evidence that they can explain conservation of mass.
- The summary's "من غير تلميح" (without a hint) label for item 3 is literally true, since no hint was used. In this
  lesson's evidence model, "independent" means unhinted; it does not mean the learner had not been told the facts
  that eliminate the distractors.
- **A wrong reason answer is more informative.** Choosing a or c after being told the opposite suggests the
  misconception persists.
- Together with the known item 2 limitation (50 can be reached by subtraction alone), the melting lesson's three
  results should be read as demonstration signals, not as a conservation-of-mass assessment.
- **Possible future content changes** (proposals only; none is authorized): soften item 1 and item 2 feedback so they
  do not assert the facts the distractors deny, or reorder so the reason is asked before the prediction's feedback.
