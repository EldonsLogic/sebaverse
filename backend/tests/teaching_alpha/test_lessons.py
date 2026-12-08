"""AUTH-056/057/058 lesson registry: fail-closed validation, unchanged fractions content, melting v3 and the core drive."""

from copy import deepcopy
from dataclasses import asdict, replace
from datetime import datetime, timezone
from hashlib import sha256
import json
import re

import pytest

from modules.assessment.grader import AssessmentError, grade_submission
from modules.curriculum.contracts import validate_bundle
from modules.learning.ledger import LedgerScope, project_objective_mastery
from modules.retrieval.preflight import retrieve_scoped
from modules.tutoring.state_machine import TutorCommand, TutorScope, create_session, step_session
from teaching_alpha import lessons
from teaching_alpha.lessons import LESSONS, LessonRegistryError, get, types, validate_lessons
from teaching_alpha.lessons.types import Reviewer, learner_visible_digest


FRACTIONS = 'fractions-same-denominator'
MELTING = 'melting-mass'
NOW = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)
# Melting v3 item positions (AUTH-058): guided, transfer, prediction (numeric), reason.
TRANSFER, PREDICTION, REASON = 1, 2, 3
# The reviewed transfer prompt (AUTH-058 content correction cycle 1).
TRANSFER_PROMPT = (
    'حطّينا مسمار حديد مبلول جوّه برطمان إزاز تخين فيه هوا، وقفلناه بغطاه كويس، فمفيش أي حاجة تقدر تدخل البرطمان '
    'أو تطلع منه، ولا حتى هوا. حطّينا البرطمان على ميزان وكان بيقرا ٣٥٠ جرام، وسبناه على نفس الميزان طول الوقت بكل '
    'اللي جوّاه، من غير ما نشيل منه أو نزوّد عليه حاجة. بعد أسبوع المسمار صدّي. اعتبر إن الميزان دقيق ومفيش أي خطأ '
    'في القياس. الميزان هيقرا كام دلوقتي؟'
)

# Literal values of the deleted AUTH-023 backend/teaching_alpha/content.py and web messages.ts intro strings.
OLD_LESSON_TITLE = 'نجمع كسور ليها نفس المقام'
OLD_SOURCE_TITLE = 'بطاقة القاعدة الأصلية'
OLD_SOURCE_TEXT = (
    'لما الكل في الكسرين يكون بنفس الحجم، والمقام يكون واحد، بنجمع عدد القطع ونسيب المقام زي ما هو. '
    'المقام بيوضح إن الكل متقسم لكام جزء متساوي. في المثال ١/٥ + ٢/٥ = ٣/٥، جمعنا ١ و٢ وسبنا المقام ٥.'
)
OLD_QUERY = 'المقام الأجزاء عدد القطع'
OLD_HINT = 'عدّ القطع في المجموعتين. نفس الكل متقسم لنفس عدد الأجزاء، فحجم القطعة ما اتغيّرش.'
OLD_SUMMARY_NOTE = 'ده ملخّص المحاولتين في التجربة. المحاولات دي ما تقيسش الإتقان ولا بتتحفظ بعد انتهاء الجلسة.'
OLD_PROMPTS = (
    'معاك سُبعين، وزوّدت عليهم تلات أسباع. اختار مجموع ٢/٧ + ٣/٧.',
    'اختار مجموع ٣/٨ + ١/٨ قبل التبسيط.',
)
OLD_LABELS = (('٥/١٤', '٥/٧', '٣/٧'), ('٣/٨', '٤/١٦', '٤/٨'))
OLD_KEYS = ('choice.b', 'choice.c')
OLD_FEEDBACK = (
    {
        'a': 'البسط ٥ مظبوط. المقام ١٤ هيغيّر حجم القطعة. القطع كلها أسباع، فخلّي المقام ٧.',
        'b': 'حسبت القطع من المجموعتين، ٢ زائد ٣. كل قطعة لسه سُبع، فالمجموع خمسة أسباع.',
        'c': 'المقام ٧ صح. البسط ٣ بيعدّ المجموعة التانية بس. ضيف السُبعين اللي بدأت بيهم.',
    },
    {
        'a': 'التلات أثمان موجودين في البداية. عدّ معاهم التُمن اللي اتضاف، وسيب المقام ٨.',
        'b': '٣ زائد ١ يساوي ٤. لو كتبت ١٦ هيتغيّر حجم القطعة. خليك على ٨ لأن القطع كلها أثمان.',
        'c': 'جمعت أربع قطع من المجموعتين، وكل قطعة لسه تُمن. المجموع أربعة أثمان.',
    },
)
OLD_INTRO_TITLE = 'جمع الكسور اللي ليها نفس المقام'
CLEANED_INTRO_BODY = 'شوف مثال، جرّب مع تلميح لو احتجته، وبعدين جاوب على سؤال جديد من غير تلميح.'
# sha256 of the canonical JSON of the AUTH-023 content.BUNDLE, taken before content.py was deleted.
OLD_BUNDLE_SHA256 = 'f5bbf469f01d6db559916cd9cb49206955a6bef0e329c4444d885b7f9cbb781f'
# sha256 of the canonical JSON of the original content.py literals (title, source, query, hint, note, feedback).
OLD_LITERALS_SHA256 = 'e8c94e020374026a00e8f6b95422eec0a465a1f4c1ef27ca970056d6f3732ab9'


def canonical_sha(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode('utf-8')).hexdigest()


def resign(lesson):
    """Recompute the review digest so a negative case fails for its own reason, not the digest check."""
    return replace(lesson, review=replace(lesson.review, content_sha256=learner_visible_digest(lesson)))


def with_item(lesson, index, **changes):
    items = list(lesson.items)
    items[index] = replace(items[index], **changes)
    return resign(replace(lesson, items=tuple(items)))


def with_bundle(lesson, mutate):
    bundle = deepcopy(lesson.bundle)
    mutate(bundle)
    by_key = {(r['kind'], r['id'], r['version']): r for r in bundle['records']}
    items = tuple(replace(
        entry,
        item=by_key[('item', entry.item['id'], entry.item['version'])],
        rubric=by_key[('rubric', entry.rubric['id'], entry.rubric['version'])],
    ) for entry in lesson.items)
    return resign(replace(lesson, bundle=bundle, items=items))


def record(bundle, kind):
    return next(r for r in bundle['records'] if r['kind'] == kind)


def assert_rejected(lesson, code):
    with pytest.raises(LessonRegistryError) as caught:
        validate_lessons({lesson.lesson_id: lesson})
    assert str(caught.value) == code


# --- Registry -------------------------------------------------------------------------------------------------

def test_registry_order_and_lookup():
    assert list(LESSONS) == [FRACTIONS, MELTING]
    assert get(FRACTIONS) is LESSONS[FRACTIONS] and get(MELTING) is LESSONS[MELTING]
    for bad in ('unknown', '', 'FRACTIONS-SAME-DENOMINATOR', None, 1, ['melting-mass'], {'id': MELTING}):
        assert get(bad) is None
    with pytest.raises(TypeError):
        LESSONS['x'] = LESSONS[FRACTIONS]


def test_registry_validates_both_lessons():
    assert validate_lessons(LESSONS) is LESSONS
    for lesson in LESSONS.values():
        assert lesson.review.content_sha256 == learner_visible_digest(lesson)
        validate_bundle(lesson.bundle)


@pytest.mark.parametrize('lesson_id', [FRACTIONS, MELTING])
def test_registry_rejects_invalid_bundle(lesson_id):
    lesson = with_bundle(LESSONS[lesson_id], lambda b: record(b, 'material').update(sha256='0' * 64))
    assert_rejected(lesson, 'invalid_bundle')
    assert_rejected(resign(replace(LESSONS[lesson_id], bundle={'records': []})), 'invalid_bundle')


@pytest.mark.parametrize('lesson_id', [FRACTIONS, MELTING])
def test_registry_rejects_unapproved_record(lesson_id):
    lesson = with_bundle(LESSONS[lesson_id], lambda b: record(b, 'objective').update(status='draft'))
    assert_rejected(lesson, 'unapproved_record')


@pytest.mark.parametrize('lesson_id', [FRACTIONS, MELTING])
def test_registry_rejects_mixed_or_missing_reviewer_ref(lesson_id):
    assert_rejected(with_bundle(LESSONS[lesson_id], lambda b: record(b, 'objective').update(
        reviewer_ref='review.someone-else')), 'reviewer_ref_mismatch')

    def all_refs(bundle):
        for r in bundle['records']:
            r['reviewer_ref'] = 'fixture-ref'
    assert_rejected(with_bundle(LESSONS[lesson_id], all_refs), 'reviewer_ref_mismatch')


@pytest.mark.parametrize('lesson_id', [FRACTIONS, MELTING])
def test_registry_rejects_missing_review(lesson_id):
    lesson = LESSONS[lesson_id]
    assert_rejected(replace(lesson, review=None), 'missing_review')
    assert_rejected(resign(replace(lesson, review=replace(lesson.review, status='approved'))), 'missing_review')


@pytest.mark.parametrize('lesson_id', [FRACTIONS, MELTING])
def test_registry_always_requires_a_reviewer(lesson_id):
    assert not hasattr(lessons, 'REQUIRE_REVIEWER')
    lesson = LESSONS[lesson_id]
    assert_rejected(resign(replace(lesson, review=replace(lesson.review, reviewers=()))), 'missing_reviewer')


@pytest.mark.parametrize('lesson_id', [FRACTIONS, MELTING])
def test_registry_rejects_unsupported_review_flags(lesson_id):
    lesson = LESSONS[lesson_id]
    for flag in ('educator_reviewed', 'native_speaker_reviewed'):
        assert_rejected(resign(replace(lesson, review=replace(lesson.review, **{flag: True}))),
                        'review_flag_unsupported')
    ai = Reviewer(name='x', kind='ai', scope='s', date='2026-12-07', receipt='r')
    educator = replace(ai, kind='educator')
    validate_lessons({lesson_id: resign(replace(lesson, review=replace(
        lesson.review, reviewers=(ai, educator), educator_reviewed=True)))})
    assert_rejected(resign(replace(lesson, review=replace(lesson.review, reviewers=(replace(ai, kind='teacher'),)))),
                    'invalid_reviewer')


@pytest.mark.parametrize('lesson_id', [FRACTIONS, MELTING])
@pytest.mark.parametrize('field', ['name', 'scope', 'date'])
@pytest.mark.parametrize('value', ['PLACEHOLDER: review not yet run', 'PLACEHOLDER', ' placeholder pending'])
def test_registry_rejects_placeholder_reviewer(lesson_id, field, value):
    lesson = LESSONS[lesson_id]
    real = Reviewer(name='x', kind='ai', scope='s', date='2026-12-08', receipt='r')
    assert_rejected(resign(replace(lesson, review=replace(lesson.review, reviewers=(replace(real, **{field: value}),)))),
                    'placeholder_reviewer')
    # A placeholder beside a real reviewer is still refused; the same real entry alone is accepted.
    assert_rejected(resign(replace(lesson, review=replace(lesson.review, reviewers=(
        real, replace(real, **{field: value}))))), 'placeholder_reviewer')
    validate_lessons({lesson_id: resign(replace(lesson, review=replace(lesson.review, reviewers=(real,))))})


@pytest.mark.parametrize('lesson_id', [FRACTIONS, MELTING])
def test_registry_rejects_hint_counts(lesson_id):
    lesson = LESSONS[lesson_id]
    assert_rejected(with_item(lesson, 0, hints=('h1', 'h2', 'h3')), 'hint_count')
    assert_rejected(with_item(lesson, 0, hints=()), 'hint_count')
    for index in range(1, len(lesson.items)):
        assert_rejected(with_item(lesson, index, hints=('h1',)), 'hint_count')


@pytest.mark.parametrize('lesson_id', [FRACTIONS, MELTING])
def test_registry_rejects_kind_grader_mismatch(lesson_id):
    lesson = LESSONS[lesson_id]
    for index, entry in enumerate(lesson.items):
        other = 'numeric' if entry.answer_kind == 'choice' else 'choice'
        # A reason or transfer item must be a choice, so any other kind is a shape error before the grader check.
        code = 'invalid_items' if entry.phase in ('reason', 'transfer') else 'kind_grader_mismatch'
        assert_rejected(with_item(lesson, index, answer_kind=other), code)
        assert_rejected(with_item(lesson, index, answer_kind='essay'), code)


def test_registry_rejects_bad_options_feedback_and_label():
    fractions, melting = LESSONS[FRACTIONS], LESSONS[MELTING]
    assert_rejected(with_bundle(fractions, lambda b: next(r for r in b['records'] if r['kind'] == 'item')[
        'options'].append({'id': 'choice.d', 'text': '٦/٧'})), 'invalid_options')
    # Two options are allowed; feedback for a removed option is then an incomplete/extra key set.
    assert_rejected(with_bundle(fractions, lambda b: next(
        r for r in b['records'] if r['kind'] == 'item')['options'].pop()), 'feedback_incomplete')

    def numeric_with_option(bundle):
        item = next(r for r in bundle['records'] if r['id'] == 'item.alpha-melting-practice')
        item['options'] = [{'id': 'choice.a', 'text': '50'}]
    assert_rejected(with_bundle(melting, numeric_with_option), 'invalid_options')

    def renamed_option(bundle):
        item = [r for r in bundle['records'] if r['kind'] == 'item'][0]
        item['options'][2]['id'] = 'choice.d'
    assert_rejected(with_bundle(melting, renamed_option), 'invalid_options')

    guided = dict(melting.items[0].feedback)
    del guided['c']
    assert_rejected(with_item(melting, 0, feedback=types.frozen(guided)), 'feedback_incomplete')
    numeric = dict(melting.items[PREDICTION].feedback)
    del numeric['unparseable']
    assert_rejected(with_item(melting, PREDICTION, feedback=types.frozen(numeric)), 'feedback_incomplete')
    assert_rejected(with_item(melting, PREDICTION, feedback=types.frozen(
        {**melting.items[PREDICTION].feedback, 'correct': ' '})), 'feedback_incomplete')
    assert_rejected(with_item(melting, PREDICTION, input_label=None), 'invalid_input_label')
    transfer = dict(melting.items[TRANSFER].feedback)
    del transfer['c']
    assert_rejected(with_item(melting, TRANSFER, feedback=types.frozen(transfer)), 'feedback_incomplete')
    assert_rejected(with_item(melting, TRANSFER, input_label='label'), 'invalid_input_label')
    assert_rejected(with_item(fractions, 0, input_label='label'), 'invalid_input_label')


@pytest.mark.parametrize('lesson_id', [FRACTIONS, MELTING])
def test_registry_rejects_records_outside_bundle_and_bad_items(lesson_id):
    lesson = LESSONS[lesson_id]
    item = deepcopy(dict(lesson.items[0].item))
    item['prompt'] = item['prompt'] + '؟'
    assert_rejected(with_item(lesson, 0, item=item), 'record_not_in_bundle')
    assert_rejected(with_item(lesson, 0, rubric=lesson.items[1].rubric), 'record_not_in_bundle')
    assert_rejected(resign(replace(lesson, items=(lesson.items[1], lesson.items[0]))), 'invalid_items')
    assert_rejected(resign(replace(lesson, items=lesson.items[:1])), 'invalid_items')
    assert_rejected(resign(replace(lesson, edition_id='edition.other')), 'edition_mismatch')


@pytest.mark.parametrize('lesson_id', [FRACTIONS, MELTING])
def test_registry_rejects_edit_after_review(lesson_id):
    lesson = LESSONS[lesson_id]
    entry = lesson.items[0]
    edited = replace(entry, hints=tuple(hint + ' الإجابة هي (أ).' for hint in entry.hints))
    assert_rejected(replace(lesson, items=(edited, *lesson.items[1:])), 'content_changed_after_review')
    assert_rejected(replace(lesson, intro_body=lesson.intro_body + '.'), 'content_changed_after_review')
    assert_rejected(replace(lesson, summary_note='بيقيس الإتقان.'), 'content_changed_after_review')


def test_registry_accepts_all_three_shapes():
    melting = LESSONS[MELTING]
    assert lessons.PHASE_SHAPES == (('guided', 'practice'), ('guided', 'practice', 'reason'),
                                    ('guided', 'transfer', 'practice', 'reason'))
    assert [entry.phase for entry in melting.items] == ['guided', 'transfer', 'practice', 'reason']
    assert [entry.phase for entry in LESSONS[FRACTIONS].items] == ['guided', 'practice']
    guided, transfer, practice, reason = melting.items
    validate_lessons({MELTING: melting})
    validate_lessons({MELTING: resign(replace(melting, items=(guided, practice, reason)))})
    validate_lessons({MELTING: resign(replace(melting, items=(guided, practice)))})


def test_registry_rejects_bad_reason_items():
    melting = LESSONS[MELTING]
    guided, transfer, practice, reason = melting.items
    v2_shape = resign(replace(melting, items=(guided, practice, reason)))
    assert_rejected(with_item(melting, REASON, hints=('فكّر في الحجم.',)), 'hint_count')
    # A numeric item in the reason position, fully valid otherwise, is still refused.
    assert_rejected(resign(replace(melting, items=(guided, practice, replace(practice, phase='reason')))),
                    'invalid_items')
    assert_rejected(resign(replace(melting, items=(guided, transfer, practice, replace(practice, phase='reason')))),
                    'invalid_items')
    assert_rejected(resign(replace(melting, items=(guided, practice, reason, reason))), 'invalid_items')
    assert_rejected(resign(replace(melting, items=(guided, reason, practice))), 'invalid_items')
    assert_rejected(resign(replace(melting, items=(guided, practice, practice))), 'invalid_items')
    assert_rejected(resign(replace(melting, items=(reason,))), 'invalid_items')
    assert_rejected(with_item(v2_shape, 2, hints=('فكّر في الحجم.',)), 'hint_count')


def test_registry_rejects_bad_transfer_items():
    melting = LESSONS[MELTING]
    guided, transfer, practice, reason = melting.items
    # Hints on the transfer item (one or two) are refused.
    assert_rejected(with_item(melting, TRANSFER, hints=('فكّر في البرطمان.',)), 'hint_count')
    assert_rejected(with_item(melting, TRANSFER, hints=('h1', 'h2')), 'hint_count')
    # A numeric transfer (a valid numeric item relabelled as transfer, in the transfer position) is refused.
    assert_rejected(resign(replace(melting, items=(guided, replace(practice, phase='transfer'), practice, reason))),
                    'invalid_items')
    assert_rejected(with_item(melting, TRANSFER, answer_kind='numeric'), 'invalid_items')
    # A transfer anywhere but position 1 is refused.
    for items in (
        (transfer, guided, practice, reason), (guided, practice, transfer, reason), (guided, practice, reason, transfer),
        (guided, transfer, practice), (guided, practice, transfer), (guided, transfer), (transfer, practice),
        (guided, transfer, transfer, reason), (guided, transfer, practice, reason, reason),
    ):
        assert_rejected(resign(replace(melting, items=items)), 'invalid_items')
    # A choice item relabelled with an unknown phase, or as transfer in a shape without one, is refused.
    for phase in ('transfer2', 'Transfer', 'independent', ''):
        assert_rejected(with_item(melting, TRANSFER, phase=phase), 'invalid_items')
    assert_rejected(resign(replace(melting, items=(guided, replace(reason, phase='transfer')))), 'invalid_items')


@pytest.mark.parametrize('lesson_id', [FRACTIONS, MELTING])
def test_registry_rejects_duplicate_items(lesson_id):
    lesson = LESSONS[lesson_id]
    assert len({(e.item['id'], e.item['version']) for e in lesson.items}) == len(lesson.items)
    if lesson_id == FRACTIONS:
        guided, practice = lesson.items
        # The same item record in both positions, otherwise valid for each phase.
        assert_rejected(resign(replace(lesson, items=(guided, replace(guided, phase='practice', hints=())))),
                        'duplicate_item')
        return
    guided, transfer, practice, reason = lesson.items
    # The reason item reused as the transfer passes every per-item check, so only the duplicate check refuses it.
    assert_rejected(resign(replace(lesson, items=(guided, replace(reason, phase='transfer'), practice, reason))),
                    'duplicate_item')
    assert_rejected(resign(replace(lesson, items=(guided, transfer, practice, replace(transfer, phase='reason')))),
                    'duplicate_item')


def test_registry_rejects_unknown_shapes(monkeypatch):
    melting = LESSONS[MELTING]
    guided, transfer, practice, reason = melting.items
    # Five items, or a single item, match no allowed shape.
    assert_rejected(resign(replace(melting, items=(guided, transfer, practice, reason, reason))), 'invalid_items')
    assert_rejected(resign(replace(melting, items=(guided,))), 'invalid_items')
    assert_rejected(resign(replace(melting, items=())), 'invalid_items')
    # A registry shape that put the transfer anywhere but second would itself be refused.
    monkeypatch.setattr(lessons, 'PHASE_SHAPES', (('guided', 'practice', 'transfer', 'reason'),))
    assert_rejected(resign(replace(melting, items=(guided, practice, replace(transfer, phase='transfer'), reason))),
                    'invalid_items')


def test_registry_rejects_bad_ids_and_empty_registry():
    lesson = LESSONS[MELTING]
    with pytest.raises(LessonRegistryError):
        validate_lessons({})
    with pytest.raises(LessonRegistryError):
        validate_lessons({FRACTIONS: lesson})
    assert_rejected(resign(replace(lesson, lesson_id='Melting Mass')), 'invalid_lesson')
    assert_rejected(resign(replace(lesson, art='volcano')), 'invalid_lesson')


# --- Fractions content moved unchanged ------------------------------------------------------------------------

def test_fractions_strings_equal_auth023_content():
    from teaching_alpha.lessons import fractions as module
    lesson = LESSONS[FRACTIONS]
    assert canonical_sha(lesson.bundle) == OLD_BUNDLE_SHA256
    assert canonical_sha({
        'title': OLD_LESSON_TITLE, 'source_title': OLD_SOURCE_TITLE, 'source_text': OLD_SOURCE_TEXT,
        'query': OLD_QUERY, 'hint': OLD_HINT, 'summary_note': OLD_SUMMARY_NOTE,
        'feedback': {'guided': OLD_FEEDBACK[0], 'practice': OLD_FEEDBACK[1]},
    }) == OLD_LITERALS_SHA256
    assert (lesson.version, lesson.edition_id, lesson.objective_id, lesson.objective_version) == (
        1, 'edition.alpha-fractions', 'objective.alpha-fractions', 1)
    assert (lesson.title, lesson.source_title, lesson.query, lesson.summary_note) == (
        OLD_LESSON_TITLE, OLD_SOURCE_TITLE, OLD_QUERY, OLD_SUMMARY_NOTE)
    assert record(lesson.bundle, 'material')['content'] == OLD_SOURCE_TEXT == module.SOURCE_TEXT
    assert (lesson.intro_title, lesson.intro_body) == (OLD_INTRO_TITLE, CLEANED_INTRO_BODY)
    assert (lesson.subject, lesson.art) == ('رياضيات', 'fractions')
    assert lesson.explanation_title == 'نعدّ القطع ونخلّي حجمها زي ما هو'
    assert [entry.title for entry in lesson.items] == ['نجمع خطوة خطوة', 'سؤال جديد من غير تلميح']
    assert lesson.items[0].hints == (OLD_HINT,) and lesson.items[1].hints == ()
    for entry, prompt, labels, key, feedback in zip(lesson.items, OLD_PROMPTS, OLD_LABELS, OLD_KEYS, OLD_FEEDBACK):
        assert entry.answer_kind == 'choice' and entry.input_label is None
        assert entry.item['prompt'] == prompt
        assert tuple(option['text'] for option in entry.item['options']) == labels
        assert entry.rubric['config'] == {'correct_option': key}
        assert dict(entry.feedback) == feedback
    assert {r['reviewer_ref'] for r in lesson.bundle['records']} == {'review.auth-023-local-fixture'}
    review = lesson.review
    assert review.status == 'demonstration-reviewed'
    assert not review.educator_reviewed and not review.native_speaker_reviewed
    assert review.reviewers == (
        Reviewer(
            name='launcher_review (gpt-6.2-sol agent; AI)', kind='ai',
            scope='Source, HTTP, security and browser review of the AUTH-023 alpha; arithmetic checked by the root agent, '
                  'not this reviewer',
            date='2026-11-30', receipt='development/evidence/connected-alpha-review-2026-11-29.md'),
        Reviewer(
            name='antigravity (independent AI review; follow-up)', kind='ai',
            scope='Fractions intro_body wording cleanup (remove لوحدك)',
            date='2026-12-08', receipt='development/evidence/alpha-cleanup-2026-12-08/README.md'),
    )


def test_melting_content_shape():
    lesson = LESSONS[MELTING]
    assert (lesson.version, lesson.subject, lesson.art) == (3, 'علوم', None)
    guided, transfer, practice, reason = lesson.items
    assert transfer.phase == 'transfer' and transfer.answer_kind == 'choice' and transfer.hints == ()
    assert transfer.input_label is None and transfer.rubric['grader_id'] == 'choice.v1'
    assert [o['id'] for o in transfer.item['options']] == ['choice.a', 'choice.b', 'choice.c']
    assert [o['text'] for o in transfer.item['options']] == ['أكتر من ٣٥٠ جرام', 'أقل من ٣٥٠ جرام', '٣٥٠ جرام بالظبط']
    # The correct transfer option is not `a`, and not item 1's correct position.
    assert transfer.rubric['config'] == {'correct_option': 'choice.c'}
    assert transfer.rubric['config'] != guided.rubric['config']
    assert set(transfer.feedback) == {'a', 'b', 'c'} and transfer.item['id'] == 'item.alpha-melting-transfer'
    # Content correction cycle 1: the exact reviewed prompt.
    assert transfer.item['prompt'] == TRANSFER_PROMPT
    # The founder's assumptions are stated in the prompt: same scale throughout, air sealed inside so nothing enters
    # or leaves, accurate scale; and the card's phrase for "unchanged" is not used.
    for phrase in ('نفس الميزان طول الوقت', 'برطمان إزاز تخين فيه هوا', 'تدخل البرطمان أو تطلع منه', 'ولا حتى هوا',
                   'الميزان دقيق ومفيش أي خطأ في القياس', '٣٥٠ جرام'):
        assert phrase in transfer.item['prompt']
    # The prompt does not say where the oxygen comes from: that would pre-answer option a.
    assert 'أكسجين' not in norm(transfer.item['prompt']) and 'اكسجين' not in norm(transfer.item['prompt'])
    # Egyptian verb spelling: صدّي, never صدّى, in any learner-visible melting text.
    assert transfer.item['prompt'].count('صدّي') == 1
    visible = [lesson.title, lesson.summary, lesson.intro_body, lesson.summary_note,
               *(text for entry in lesson.items for text in (
                   entry.title, entry.item['prompt'], *(o['text'] for o in entry.item['options']), *entry.hints,
                   *entry.feedback.values()))]
    assert [text for text in visible if 'صدّى' in text] == []
    assert 'الصدا (الصدأ)' in transfer.feedback['c'] and 'إن المسمار يصدّي ده تغيّر كيميائي' in transfer.feedback['c']
    assert 'المسمار والصدا والمية والهوا' in transfer.feedback['b']
    assert 'الصدا فعلًا أتقل من الحديد اللي اتكوّن منه' in transfer.feedback['a']
    for key in ('a', 'b'):
        assert 'الخطوة الجاية: احسب كتلة كل اللي جوّه البرطمان المقفول' in transfer.feedback[key]
    for text in (transfer.item['prompt'], *(o['text'] for o in transfer.item['options'])):
        assert 'زي ما هي' not in text and 'زي ما هو' not in text
    assert guided.answer_kind == 'choice' and len(guided.hints) == 2
    assert [o['id'] for o in guided.item['options']] == ['choice.a', 'choice.b', 'choice.c']
    assert guided.rubric['config'] == {'correct_option': 'choice.a'}
    assert practice.phase == 'practice' and practice.title == 'سؤال التوقّع'
    assert practice.answer_kind == 'numeric' and practice.hints == ()
    assert practice.item['options'] == []
    assert practice.rubric['config'] == {'expected': '50', 'tolerance': '0', 'unit': None}
    assert practice.input_label == 'الكتلة بالجرام (رقم بس)'
    assert set(practice.feedback) == {'correct', 'incorrect', 'unparseable'}
    # The prediction states a closed jar, its empty mass and the sealed total, so it needs conservation and a subtraction.
    assert 'مقفول' in practice.item['prompt'] and 'توقّع' in practice.item['prompt']
    assert '١٨٠' in practice.item['prompt'] and '٢٣٠' in practice.item['prompt']
    assert reason.phase == 'reason' and reason.answer_kind == 'choice' and reason.hints == ()
    assert reason.input_label is None
    assert [o['id'] for o in reason.item['options']] == ['choice.a', 'choice.b', 'choice.c']
    assert reason.rubric['config'] == {'correct_option': 'choice.b'}
    assert reason.rubric['grader_id'] == 'choice.v1' and set(reason.feedback) == {'a', 'b', 'c'}
    assert len({entry.item['id'] for entry in lesson.items}) == 4
    assert reason.item['id'] == 'item.alpha-melting-reason' and practice.item['id'] == 'item.alpha-melting-practice'
    assert {r['version'] for r in lesson.bundle['records']} == {3}
    profile, edition = record(lesson.bundle, 'profile'), record(lesson.bundle, 'edition')
    assert profile['graders'] == ['choice.v1', 'numeric.v1'] and profile['subject_tags'] == ['science']
    assert edition['curriculum_key']['subject'] == 'science'
    rights = record(lesson.bundle, 'rights')
    assert rights['source_ref'] == 'urn:sebaverse:authored-fixture:alpha-melting:3'
    assert rights['acquisition_date'] == '2026-12-07' and 'AUTH-057' in rights['restrictions']
    assert 'AUTH-058' in rights['restrictions']
    assert {r['reviewer_ref'] for r in lesson.bundle['records']} == {'review.auth-058-melting-ai'}
    assert {r['status'] for r in lesson.bundle['records']} == {'approved'}
    fractions_ids = {r['id'] for r in LESSONS[FRACTIONS].bundle['records']}
    assert not fractions_ids & {r['id'] for r in lesson.bundle['records']}
    # Hints guide reasoning and never name the answer.
    for hint in guided.hints:
        assert 'فيزيائي' not in hint and 'كيميائي' not in hint
    # Feedback for a wrong number does not offer another number.
    assert not any(ch.isdigit() for ch in practice.feedback['incorrect'])
    assert 'الأربعة' in lesson.summary_note and 'ما تقيسش الإتقان' in lesson.summary_note
    # The note says every question came after the explanation, names only the new-situation question, and says one
    # answer is not a measure of learning. It never claims unexposed or independent understanding.
    assert 'كل الأسئلة جت بعد الشرح' in lesson.summary_note and 'الموقف الجديد' in lesson.summary_note
    assert 'في موقف مختلف عن الشرح' in lesson.summary_note and 'مألوف' not in lesson.summary_note
    assert 'إجابة واحدة مش مقياس للتعلّم' in lesson.summary_note and 'بتتحفظ' in lesson.summary_note
    # The note is shown beside right and wrong answers alike, so it never implies an answer was correct.
    for claim in ('لوحدك', 'مستقل', 'من غير شرح', 'ما اتشرحش', 'إثبات', 'بيثبت', 'فهمت', 'صح', 'مظبوط', 'نجحت',
                  'طبّقت', 'عرفت'):
        assert claim not in lesson.summary_note
    assert 'أربع محاولات' in lesson.intro_body and 'موقف جديد' in lesson.intro_body
    review = lesson.review
    assert review.status == 'demonstration-reviewed'
    assert not review.educator_reviewed and not review.native_speaker_reviewed


# --- No give-away: the expected 50 never appears before item 2 is submitted -----------------------------------

_DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫', '01234567890123456789.')
_FIFTY = re.compile(r'(?<![0-9])\+?0*50(?:\.0*)?(?![0-9])|خمسين|خمسون|fifty', re.IGNORECASE)


def mentions_fifty(text):
    return bool(_FIFTY.search(text.translate(_DIGITS)))


@pytest.mark.parametrize('text, found', [
    ('50', True), ('٥٠', True), ('50.0', True), ('٥٠٫٠', True), ('كتلتها ٥٠ جرام', True), ('(50)', True),
    ('+50', True), ('۵۰', True), ('خمسين جرام', True), ('خمسون', True), ('Fifty grams', True),
    ('150', False), ('١٥٠', False), ('500', False), ('٥٠٠', False), ('١٨٠ و٢٣٠', False), ('5 0', False),
])
def test_fifty_detector(text, found):
    assert mentions_fifty(text) is found


def test_melting_prediction_is_not_given_away():
    lesson = LESSONS[MELTING]
    guided, transfer, practice, _ = lesson.items
    # AUTH-058: the transfer item and all its feedback now come before the prediction, so they are checked too.
    before_submit = [
        lesson.subject, lesson.title, lesson.summary, lesson.intro_title, lesson.intro_body, lesson.source_title,
        lesson.explanation_title, *(r['content'] for r in lesson.bundle['records'] if r['kind'] == 'material'),
        guided.title, guided.item['prompt'], *(o['text'] for o in guided.item['options']), *guided.hints,
        *guided.feedback.values(), transfer.title, transfer.item['prompt'],
        *(o['text'] for o in transfer.item['options']), *transfer.feedback.values(),
        practice.title, practice.item['prompt'], practice.input_label,
    ]
    assert all(type(text) is str and text for text in before_submit)
    assert [text for text in before_submit if mentions_fifty(text)] == []


# --- Sequence test (AUTH-058 founder condition): nothing before the transfer reveals or eliminates its answer ------

_MARKS = re.compile('[\u064b-\u0652\u0640]')  # Arabic short vowels, shadda, sukun and tatweel


def norm(text):
    """Drop Arabic marks and map Arabic-Indic digits to ASCII, so a cue cannot hide behind a shadda or digit form."""
    return _MARKS.sub('', text).translate(_DIGITS)


# Rusting cues: the transfer's own situation must not appear before its prompt (compared after norm()).
TRANSFER_CUES = ('صدأ', 'صدي', 'صدى', 'صدا', 'مسمار', 'حديد', 'أكسجين', 'اكسجين', 'برطمان إزاز', 'ميزان')
# The transfer's numbers and the correct option's key phrase.
TRANSFER_NUMBERS = re.compile(r'(?<![0-9])350(?![0-9])|تلتمية وخمسين|ثلاثمائة وخمسين')
CORRECT_KEY_PHRASES = ('بالظبط', 'بالضبط')
# Reviewed list: phrases stating mass conservation for a change other than melting, or in general. The card states it
# for melting ice only ("ولو التلج ساح في وعاء مقفول..."), which is the taught situation and is allowed.
GENERAL_CONSERVATION = (
    'حتى لو فيه تغير كيميائي', 'حتى في التغير الكيميائي', 'التغير الكيميائي كمان', 'في أي تغير', 'في كل تغير',
    'في كل التغيرات', 'أي تغير كيميائي', 'مهما كان التغير', 'حفظ الكتلة', 'لا تفنى', 'لا تستحدث', 'ما بتتخلقش',
    'ما بتختفيش', 'أي وعاء مقفول', 'أي حاجة في وعاء مقفول', 'الكتلة دايما', 'الكتلة دايمًا',
)
# Reviewed list: phrases stating or implying a mass ordering (more/less, heavier/lighter, gains/loses).
MASS_ORDERING = (
    'أتقل', 'اتقل', 'أخف', 'اخف', 'أكتر من', 'أقل من', 'بتزيد', 'هتزيد', 'زادت', 'بتقل ', 'هتقل', 'قلت الكتلة',
    'بتخس', 'بتنقص', 'نقصت', 'بيكسب', 'بيخسر', 'وزنه زاد', 'وزنه قل',
)


def _transfer_sequence(lesson):
    """Every learner-visible string before the transfer is submitted, in order, from the registry objects."""
    guided, transfer = lesson.items[0], lesson.items[TRANSFER]
    before = [
        lesson.subject, lesson.title, lesson.summary, lesson.intro_title, lesson.intro_body, lesson.source_title,
        lesson.explanation_title, *(r['content'] for r in lesson.bundle['records'] if r['kind'] == 'material'),
        guided.title, guided.item['prompt'], *(o['text'] for o in guided.item['options']), *guided.hints,
        *guided.feedback.values(), transfer.title,
    ]
    return before, transfer.item['prompt']


def test_transfer_sequence_detectors():
    assert norm('صدّي') == 'صدي' and norm('صدّى') == 'صدى' and norm('٣٥٠ جرام') == '350 جرام'
    assert any(norm(c) in norm('المسمار يصدّي') for c in TRANSFER_CUES)
    assert TRANSFER_NUMBERS.search('350') and not TRANSFER_NUMBERS.search('1350') and not TRANSFER_NUMBERS.search('3500')
    assert any(norm(p) in norm('الكتلة بتفضل ثابتة حتى لو فيه تغيّر كيميائي') for p in GENERAL_CONSERVATION)
    assert any(norm(p) in norm('الصدا أتقل من الحديد') for p in MASS_ORDERING)


def test_transfer_is_not_given_away_by_earlier_strings():
    lesson = LESSONS[MELTING]
    transfer = lesson.items[TRANSFER]
    before, prompt = _transfer_sequence(lesson)
    assert all(type(text) is str and text for text in before)
    correct = transfer.rubric['config']['correct_option'].removeprefix('choice.')
    correct_text = next(o['text'] for o in transfer.item['options'] if o['id'] == f'choice.{correct}')
    earlier = [norm(text) for text in before]
    # No rusting cue, no 350 and no correct-option phrase before the transfer prompt.
    assert [(t, c) for t in earlier for c in TRANSFER_CUES if norm(c) in t] == []
    assert [t for t in earlier if TRANSFER_NUMBERS.search(t)] == []
    assert [(t, c) for t in earlier for c in (correct_text, *CORRECT_KEY_PHRASES) if norm(c) in t] == []
    # Neither the earlier strings nor the transfer prompt state conservation for a non-melting change, a mass ordering,
    # the correct option, or its key phrase; the prompt states only the situation and the founder's assumptions.
    everything = [*earlier, norm(prompt)]
    assert [(t, p) for t in everything for p in GENERAL_CONSERVATION if norm(p) in t] == []
    assert [(t, p) for t in everything for p in MASS_ORDERING if norm(p) in t] == []
    assert [c for c in (correct_text, *CORRECT_KEY_PHRASES, 'زي ما هي', 'زي ما هو') if norm(c) in norm(prompt)] == []
    # Item 1's feedback is about substance and state only: it never mentions mass, containers or scales.
    for line in lesson.items[0].feedback.values():
        assert not any(word in norm(line) for word in ('كتلة', 'كتلت', 'مقفول', 'ميزان', 'جرام'))


# --- Content through the core ---------------------------------------------------------------------------------

def scope_for(lesson, session_id):
    return TutorScope(
        tenant_id='fixture.alpha', learner_id=f'learner.{session_id}',
        edition_id=lesson.edition_id, edition_version=lesson.version, role='learner', purpose='tutoring',
        actor_active=True, member_active=True, tenant_matches=True, learner_active=True,
        relationship_valid=True, consent_valid=True, enrollment_valid=True, entitlement_valid=True,
        course_active=True, edition_active=True,
    )


@pytest.mark.parametrize('lesson_id', [FRACTIONS, MELTING])
def test_query_retrieves_lesson_material(lesson_id):
    lesson = LESSONS[lesson_id]
    response = retrieve_scoped(lesson.bundle, scope_for(lesson, 'alpha.retrieve').to_retrieval_scope(), lesson.query,
                               now=NOW)
    assert response.status == 'grounded' and len(response.hits) == 1
    assert response.hits[0].citation.material_id == record(lesson.bundle, 'material')['id']


@pytest.mark.parametrize('lesson_id, later_answers', [
    (FRACTIONS, ('choice.c',)), (MELTING, ('choice.c', '٥٠', 'choice.b')),
])
def test_lesson_runs_through_core(lesson_id, later_answers):
    lesson = LESSONS[lesson_id]
    session_id = f'alpha.{lesson_id}'
    scope = scope_for(lesson, session_id)
    core = create_session(session_id=session_id, scope=scope, objective_id=lesson.objective_id,
                          objective_version=lesson.objective_version)

    def step(action, **fields):
        nonlocal core
        next_turn = f'{core.session_id}.{core.turn_seq + 1}'
        command = TutorCommand(
            command_key=f'cmd.{next_turn}', session_id=core.session_id, turn_id=f'turn.{next_turn}',
            expected_state=core.state, expected_turn_seq=core.turn_seq, action=action, actor_role=scope.role,
            occurred_at=NOW, recorded_at=NOW, **fields,
        )
        result = step_session(core, command, scope=scope, bundle=lesson.bundle)
        core = result.session
        return result

    step('check_access')
    step('select_explain', query=lesson.query)
    assert core.state == 'explain' and core.last_grounded is True and len(core.last_citations) == 1
    guided, *later = lesson.items
    assert len(later) == len(later_answers)
    step('start_practice', item=guided.item)
    for _ in guided.hints:
        step('request_hint')
    assert core.active_attempt_hints == len(guided.hints)
    first = step('submit_answer', item=guided.item, rubric=guided.rubric,
                 submission=guided.rubric['config']['correct_option'])
    assert first.grade_decision.outcome == 'correct' and not first.grade_decision.needs_human_review
    for entry, answer in zip(later, later_answers):
        step('reflect_next', target_state='select')
        step('start_practice', item=entry.item)
        result = step('submit_answer', item=entry.item, rubric=entry.rubric, submission=answer)
        assert result.grade_decision.outcome == 'correct'
        assert result.grade_decision.grader_id == {'choice': 'choice.v1', 'numeric': 'numeric.v1'}[entry.answer_kind]
    step('reflect_next', target_state='schedule')
    step('finish_session')
    assert core.state == 'done'
    projection = project_objective_mastery(core.emitted_events, scope=LedgerScope(**asdict(scope)),
                                           objective_id=lesson.objective_id,
                                           objective_version=lesson.objective_version)
    assert len(core.emitted_events) == projection.applied_event_count == len(lesson.items)
    assert [event.evidence_class for event in core.emitted_events] == ['assisted'] + ['independent'] * len(later)
    assert core.emitted_events[0].hints_used == len(guided.hints)
    assert all(event.hints_used == 0 for event in core.emitted_events[1:])
    assert (projection.assisted_count, projection.independent_count) == (1, len(later))


@pytest.mark.parametrize('answer, outcome', [('choice.b', 'correct'), ('choice.a', 'incorrect'),
                                             ('choice.c', 'incorrect')])
def test_melting_reason_item_grades_each_option(answer, outcome):
    reason = LESSONS[MELTING].items[REASON]
    assert grade_submission(reason.item, reason.rubric, answer).outcome == outcome


# --- Numeric grading (read from the grader; never changed here) -----------------------------------------------

def _melting_numeric():
    practice = LESSONS[MELTING].items[PREDICTION]
    return practice.item, practice.rubric


@pytest.mark.parametrize('value', ['50', '٥٠', '+50', '50.0', '٥٠٫٠', ' 50 '])
def test_numeric_correct_forms(value):
    decision = grade_submission(*_melting_numeric(), value)
    assert (decision.outcome, decision.reason_code) == ('correct', 'numeric_within_tolerance')


@pytest.mark.parametrize('value', ['49', '51'])
def test_numeric_incorrect_values(value):
    decision = grade_submission(*_melting_numeric(), value)
    assert (decision.outcome, decision.reason_code) == ('incorrect', 'numeric_outside_tolerance')


@pytest.mark.parametrize('value', ['5,0', '5 0', '5e1', '۵۰'])
def test_numeric_unparseable_forms(value):
    decision = grade_submission(*_melting_numeric(), value)
    assert (decision.outcome, decision.reason_code) == ('incorrect', 'numeric_unparseable')


@pytest.mark.parametrize('value', ['', '   '])
def test_numeric_empty_is_refused_by_grader(value):
    # The 400 for empty and 17-character values belongs to the service/view (backend agent), before grading.
    with pytest.raises(AssessmentError, match='invalid_submission'):
        grade_submission(*_melting_numeric(), value)


def test_registry_rejects_shared_review_refs():
    fractions = LESSONS[FRACTIONS]
    twin = resign(replace(fractions, lesson_id='fractions-twin'))
    with pytest.raises(LessonRegistryError) as caught:
        validate_lessons({FRACTIONS: fractions, 'fractions-twin': twin})
    assert str(caught.value) == 'reviewer_ref_shared'
    validate_lessons(LESSONS)


@pytest.mark.parametrize('lesson_id', [FRACTIONS, MELTING])
def test_no_lowahdak_in_learner_visible_lesson_text(lesson_id):
    lesson = LESSONS[lesson_id]
    material_texts = [r.get('content', '') for r in lesson.bundle['records'] if r.get('kind') == 'material']
    visible = [
        lesson.title, lesson.summary, lesson.intro_title, lesson.intro_body,
        lesson.source_title, lesson.explanation_title, lesson.summary_note,
        *material_texts,
        *(text for entry in lesson.items for text in (
            entry.title, entry.item['prompt'], *(o['text'] for o in entry.item['options']),
            *entry.hints, *entry.feedback.values(), entry.input_label or '',
        )),
    ]
    assert [text for text in visible if 'لوحدك' in text] == []
