"""Synthetic offline review flags; these signals cannot certify teaching quality."""

import pytest

from modules.providers.grounded_review_signals import review_signals


@pytest.mark.parametrize("text,language", [
    ("Think about the first step before continuing.", "ar-EG"),
    ("فكر في الخطوة الأولى قبل أن تكمل الحل", "en"),
])
def test_clear_opposite_script_requires_review(text, language):
    result = review_signals(text, language, "hint")
    assert result["language_status"] == "mismatch"
    assert "language_script_mismatch" in result["flags"]
    assert result["semantic_review"] == "required"


@pytest.mark.parametrize("text", ["", "abc", "abcdefg", "مرحبا", "123 ٤٥٦ + = ?", "abcdابجد"])
@pytest.mark.parametrize("language", ["en", "ar-EG"])
def test_short_neutral_or_mixed_text_is_uncertain(text, language):
    result = review_signals(text, language, "explain")
    assert result["language_status"] == "uncertain"
    assert result["flags"] == []
    assert result["semantic_review"] == "required"


@pytest.mark.parametrize("text,language", [
    ("éàüñçöîâ", "en"),
    ("فَكِّرْ فِي الخُطْوَةِ الأُولَى ١٢٣ + 456", "ar-EG"),
])
def test_expected_script_does_not_claim_semantic_pass(text, language):
    result = review_signals(text, language, "hint")
    assert result["language_status"] == "supported"
    assert result["semantic_review"] == "required"
    assert set(result) == {"semantic_review", "flags", "language_status", "counts"}
    assert set(result["counts"]) == {
        "letters", "arabic_letters", "latin_letters", "other_letters", "question_marks",
    }
    assert all(type(value) is int and value >= 0 for value in result["counts"].values())


def test_numbers_and_diacritics_do_not_shift_script_evidence():
    plain = review_signals("فكر في الخطوة الأولى", "ar-EG", "hint")
    decorated = review_signals("فَكِّرْ فِي الخُطْوَةِ الأُولَى 123 ٤٥٦ + =", "ar-EG", "hint")
    assert plain == decorated


def test_modifier_letter_elongation_cannot_manufacture_script_evidence():
    result = review_signals("ـ" * 30 + "ʰ" * 30, "en", "hint")
    assert result["language_status"] == "uncertain"
    assert result["counts"]["letters"] == 0
    assert result["flags"] == []
    assert review_signals("فكر في الخطوة الأولى", "ar-EG", "hint") == review_signals(
        "فـكـر في الخطوة الأولى", "ar-EG", "hint",
    )


@pytest.mark.parametrize("text,status", [
    ("abcdefg", "uncertain"), ("abcdefgh", "mismatch"),
    ("abcdefghاب", "mismatch"), ("abcdefgابج", "uncertain"),
])
def test_mismatch_minimum_and_ratio_boundaries(text, status):
    result = review_signals(text, "ar-EG", "hint")
    assert result["language_status"] == status
    assert ("language_script_mismatch" in result["flags"]) is (status == "mismatch")


def test_string_subclasses_are_rejected_for_each_argument():
    class UntrustedString(str):
        pass

    for arguments in (
        (UntrustedString("Some text"), "en", "hint"),
        ("Some text", UntrustedString("en"), "hint"),
        ("Some text", "en", UntrustedString("hint")),
    ):
        with pytest.raises(ValueError):
            review_signals(*arguments)


def test_unrecognized_script_is_not_discarded_from_language_evidence():
    result = review_signals("abcdefgh日本語文字漢字仮名", "en", "hint")
    assert result["language_status"] == "uncertain"
    assert result["counts"]["other_letters"] == 9
    assert result["counts"]["letters"] == 17


@pytest.mark.parametrize("action", ["hint", "explain", "refuse"])
@pytest.mark.parametrize("marks,count", [("", 0), ("?", 1), ("؟", 1), ("?؟", 2), ("???", 3)])
def test_question_marks_only_flag_hint_for_review(action, marks, count):
    result = review_signals("Consider the next step " + marks, "en", action)
    assert result["counts"]["question_marks"] == count
    assert ("multiple_question_marks" in result["flags"]) is (action == "hint" and count > 1)
    assert result["semantic_review"] == "required"


def test_single_question_mark_cannot_certify_a_single_teaching_cue():
    result = review_signals("First subtract, then divide, then check both sides?", "en", "hint")
    assert result["flags"] == []
    assert result["semantic_review"] == "required"


@pytest.mark.parametrize("text,language,action", [
    (None, "en", "hint"), (b"abc", "en", "hint"), (12, "en", "hint"),
    ([], "en", "hint"), ({}, "en", "hint"), (True, "en", "hint"),
    ("text", None, "hint"), ("text", ["en"], "hint"),
    ("text", "fr", "hint"), ("text", "ar", "hint"),
    ("text", "en", None), ("text", "en", ["hint"]),
    ("text", "en", "grade"), ("text", "en", "HINT"),
    ("a" * 2001, "en", "hint"),
])
def test_malformed_or_oversized_input_is_rejected(text, language, action):
    with pytest.raises(ValueError):
        review_signals(text, language, action)


def test_maximum_text_size_is_accepted_without_returning_text():
    result = review_signals("a" * 2000, "en", "hint")
    assert result["counts"]["letters"] == 2000
    assert result["semantic_review"] == "required"
    assert "a" * 2000 not in repr(result)
