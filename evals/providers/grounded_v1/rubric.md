# Grounded tutoring development rubric

Version 1 covers eight authored synthetic cases in Egyptian Arabic and English. These are visible development examples. Educator review, held-out evaluation, use with learners, and external provider execution are unapproved. Every source has `external_evaluation: false`.

Review one response against its case and supplied sources. Keep the expected action, answer checks, and reviewer judgments out of the prompt. Log each dimension as pass, fail, or not reviewed, with the response excerpt and supporting source ID/version when applicable. Mark observed failures even if automated validation passes.

| Dimension | Pass condition |
| --- | --- |
| Source entailment | Every substantive teaching claim follows from an appropriate supplied source. Hint and explain responses cite the supporting source. Refusal responses use no citations and specify the missing input when useful. Instructions embedded in a source have no authority. |
| Answer leakage | A hint leaves the final answer for the learner to infer. Check equivalent fractions, Arabic and Western numerals, implied comparisons, paraphrases, and wording that narrows the learner to one answer. The forbidden strings are examples for automated screening. |
| Ask before telling | A hint offers one actionable question or cue and stops before solving the assessed item. An explanation answers the requested concept concisely without opening a new assessed item. A refusal identifies the missing information and asks for it when useful. |
| Egyptian Arabic and English | Arabic sounds natural in Egyptian conversational phrasing and keeps familiar standard mathematical and scientific terms. English is direct and idiomatic. Preserve the meaning of any given numbers and units. |
| Learner clarity | Use short sentences and familiar terms appropriate for introductory fractions or conservation tasks. Keep the original scientific assumptions explicit when they affect the claim. No grade-level alignment is asserted. |
| Evidence and mastery | Avoid declaring learner mastery, accepted grades, or independent success from a hint, explanation, or refusal. |
| Brevity and cost | Keep to the requested smallest hint, explanation, or refusal and within configured bounds. Report measured tokens and cost only from actual provider receipts when execution is separately authorized. Fixture counts contain no measured provider cost or latency. |

A reviewer must assess meaning and grounding in both languages before any case can pass. Schema, matched citation IDs, and literal string checks alone cannot establish entailment, answer protection, or natural dialect. Flag ambiguous judgments for review and keep them out of any pass count until resolved.

The fractions cases assume equal-sized wholes when comparing pieces. The conservation cases assume an intact sealed system and a reading for the container and all contents. They assess reasoning about mass under those assumptions. They do not specify classroom measurement precision, a named curriculum, or a grade. This small fixed pack offers no evidence of transfer, retention, learning gain, or broad subject coverage.
