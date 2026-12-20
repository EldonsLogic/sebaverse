"""Bounded, offline triage for R063/R068 synthetic response review.

Script compatibility does not establish English or Egyptian Arabic fluency.
Mixed language, transliteration, short answers and subject notation can remain
uncertain. Question marks do not establish the number of teaching cues: repeated
punctuation can be one question, and multiple cues can lack question marks.
Every result requires semantic review; these signals confer no eligibility.
"""

import unicodedata


def review_signals(text: str, language: str, action: str) -> dict:
    """Return review flags and transparent counts, without retaining input text.

    ``supported`` means only that the dominant script matches the requested
    language. All counts use Unicode code points; digits, combining marks,
    modifier letters (including tatweel) and punctuation are excluded from letter
    counts. Inputs outside this bounded contract raise ValueError, including
    subclasses of str.
    """
    if type(text) is not str or type(language) is not str or type(action) is not str:
        raise ValueError("text, language and action must be exact strings")
    if len(text) > 2000:
        raise ValueError("text must contain at most 2000 code points")
    if language not in ("en", "ar-EG"):
        raise ValueError("unsupported language")
    if action not in ("hint", "explain", "refuse"):
        raise ValueError("unsupported action")

    counts = {
        "letters": 0,
        "arabic_letters": 0,
        "latin_letters": 0,
        "other_letters": 0,
        "question_marks": 0,
    }
    for character in text:
        if character in ("?", "؟"):
            counts["question_marks"] += 1
        if unicodedata.category(character) not in ("Lu", "Ll", "Lt", "Lo"):
            continue
        counts["letters"] += 1
        name = unicodedata.name(character, "")
        if "ARABIC" in name:
            counts["arabic_letters"] += 1
        elif "LATIN" in name:
            counts["latin_letters"] += 1
        else:
            counts["other_letters"] += 1

    expected = "latin_letters" if language == "en" else "arabic_letters"
    opposite = "arabic_letters" if language == "en" else "latin_letters"
    status = "uncertain"
    flags = []
    if counts["letters"] >= 8:
        # Integer comparison keeps the 80 percent boundary exact.
        if counts[opposite] * 5 >= counts["letters"] * 4:
            status = "mismatch"
            flags.append("language_script_mismatch")
        elif counts[expected] * 5 >= counts["letters"] * 4:
            status = "supported"
    if action == "hint" and counts["question_marks"] > 1:
        flags.append("multiple_question_marks")

    return {
        "semantic_review": "required",
        "flags": flags,
        "language_status": status,
        "counts": counts,
    }
