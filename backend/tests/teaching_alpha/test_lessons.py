"""AUTH-056/057 lesson registry: fail-closed validation, unchanged fractions content, melting v2 and the core drive."""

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
OLD_INTRO_BODY = 'شوف مثال، جرّب مع تلميح لو احتجته، وبعدين جاوب على سؤال جديد لوحدك.'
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
        # A reason item must be a choice, so any other kind is a shape error before the grader check.
        code = 'invalid_items' if entry.phase == 'reason' else 'kind_grader_mismatch'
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
        item = [r for r in bundle['records'] if r['kind'] == 'item'][1]
        item['options'] = [{'id': 'choice.a', 'text': '50'}]
    assert_rejected(with_bundle(melting, numeric_with_option), 'invalid_options')

    def renamed_option(bundle):
        item = [r for r in bundle['records'] if r['kind'] == 'item'][0]
        item['options'][2]['id'] = 'choice.d'
    assert_rejected(with_bundle(melting, renamed_option), 'invalid_options')

    guided = dict(melting.items[0].feedback)
    del guided['c']
    assert_rejected(with_item(melting, 0, feedback=types.frozen(guided)), 'feedback_incomplete')
    numeric = dict(melting.items[1].feedback)
    del numeric['unparseable']
    assert_rejected(with_item(melting, 1, feedback=types.frozen(numeric)), 'feedback_incomplete')
    assert_rejected(with_item(melting, 1, feedback=types.frozen({**melting.items[1].feedback, 'correct': ' '})),
                    'feedback_incomplete')
    assert_rejected(with_item(melting, 1, input_label=None), 'invalid_input_label')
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


def test_registry_accepts_two_or_three_items():
    melting = LESSONS[MELTING]
    assert [entry.phase for entry in melting.items] == ['guided', 'practice', 'reason']
    assert [entry.phase for entry in LESSONS[FRACTIONS].items] == ['guided', 'practice']
    validate_lessons({MELTING: melting})
    validate_lessons({MELTING: resign(replace(melting, items=melting.items[:2]))})


def test_registry_rejects_bad_reason_items():
    melting = LESSONS[MELTING]
    guided, practice, reason = melting.items
    assert_rejected(with_item(melting, 2, hints=('فكّر في الحجم.',)), 'hint_count')
    # A numeric item in the reason position, fully valid otherwise, is still refused.
    assert_rejected(resign(replace(melting, items=(guided, practice, replace(practice, phase='reason')))),
                    'invalid_items')
    assert_rejected(resign(replace(melting, items=(guided, practice, reason, reason))), 'invalid_items')
    assert_rejected(resign(replace(melting, items=(guided, reason, practice))), 'invalid_items')
    assert_rejected(resign(replace(melting, items=(guided, practice, practice))), 'invalid_items')
    assert_rejected(resign(replace(melting, items=(reason,))), 'invalid_items')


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
    assert (lesson.intro_title, lesson.intro_body) == (OLD_INTRO_TITLE, OLD_INTRO_BODY)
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
    assert review.reviewers == (Reviewer(
        name='launcher_review (gpt-6.2-sol agent; AI)', kind='ai',
        scope='Source, HTTP, security and browser review of the AUTH-023 alpha; arithmetic checked by the root agent, '
              'not this reviewer',
        date='2026-11-30', receipt='development/evidence/connected-alpha-review-2026-11-29.md'),)


def test_melting_content_shape():
    lesson = LESSONS[MELTING]
    assert (lesson.version, lesson.subject, lesson.art) == (2, 'علوم', None)
    guided, practice, reason = lesson.items
    assert guided.answer_kind == 'choice' and len(guided.hints) == 2
    assert [o['id'] for o in guided.item['options']] == ['choice.a', 'choice.b', 'choice.c']
    assert guided.rubric['config'] == {'correct_option': 'choice.a'}
    assert practice.phase == 'practice' and practice.answer_kind == 'numeric' and practice.hints == ()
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
    assert len({entry.item['id'] for entry in lesson.items}) == 3
    assert reason.item['id'] == 'item.alpha-melting-reason' and practice.item['id'] == 'item.alpha-melting-practice'
    assert {r['version'] for r in lesson.bundle['records']} == {2}
    profile, edition = record(lesson.bundle, 'profile'), record(lesson.bundle, 'edition')
    assert profile['graders'] == ['choice.v1', 'numeric.v1'] and profile['subject_tags'] == ['science']
    assert edition['curriculum_key']['subject'] == 'science'
    rights = record(lesson.bundle, 'rights')
    assert rights['source_ref'] == 'urn:sebaverse:authored-fixture:alpha-melting:2'
    assert rights['acquisition_date'] == '2026-12-07' and 'AUTH-057' in rights['restrictions']
    assert {r['reviewer_ref'] for r in lesson.bundle['records']} == {'review.auth-057-melting-ai'}
    assert {r['status'] for r in lesson.bundle['records']} == {'approved'}
    fractions_ids = {r['id'] for r in LESSONS[FRACTIONS].bundle['records']}
    assert not fractions_ids & {r['id'] for r in lesson.bundle['records']}
    # Hints guide reasoning and never name the answer.
    for hint in guided.hints:
        assert 'فيزيائي' not in hint and 'كيميائي' not in hint
    # Feedback for a wrong number does not offer another number.
    assert not any(ch.isdigit() for ch in practice.feedback['incorrect'])
    assert 'التلاتة' in lesson.summary_note and 'ما تقيسش الإتقان' in lesson.summary_note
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
    guided, practice, _ = lesson.items
    before_submit = [
        lesson.subject, lesson.title, lesson.summary, lesson.intro_title, lesson.intro_body, lesson.source_title,
        lesson.explanation_title, *(r['content'] for r in lesson.bundle['records'] if r['kind'] == 'material'),
        guided.title, guided.item['prompt'], *(o['text'] for o in guided.item['options']), *guided.hints,
        *guided.feedback.values(), practice.title, practice.item['prompt'], practice.input_label,
    ]
    assert all(type(text) is str and text for text in before_submit)
    assert [text for text in before_submit if mentions_fifty(text)] == []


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
    (FRACTIONS, ('choice.c',)), (MELTING, ('٥٠', 'choice.b')),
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
    reason = LESSONS[MELTING].items[2]
    assert grade_submission(reason.item, reason.rubric, answer).outcome == outcome


# --- Numeric grading (read from the grader; never changed here) -----------------------------------------------

def _melting_numeric():
    practice = LESSONS[MELTING].items[1]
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
