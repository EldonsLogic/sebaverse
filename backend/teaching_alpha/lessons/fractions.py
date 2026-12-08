"""Fractions lesson for the local teaching alpha: the AUTH-023 fixture, moved unchanged under AUTH-056."""

from hashlib import sha256

from .types import Lesson, LessonItem, Review, Reviewer, frozen


LESSON_ID = 'fractions-same-denominator'
VERSION = 1
EDITION_ID = 'edition.alpha-fractions'
OBJECTIVE_ID = 'objective.alpha-fractions'
LESSON_TITLE = 'نجمع كسور ليها نفس المقام'
SOURCE_TITLE = 'بطاقة القاعدة الأصلية'
SOURCE_TEXT = (
    'لما الكل في الكسرين يكون بنفس الحجم، والمقام يكون واحد، بنجمع عدد القطع ونسيب المقام زي ما هو. '
    'المقام بيوضح إن الكل متقسم لكام جزء متساوي. في المثال ١/٥ + ٢/٥ = ٣/٥، جمعنا ١ و٢ وسبنا المقام ٥.'
)
QUERY = 'المقام الأجزاء عدد القطع'
HINT = 'عدّ القطع في المجموعتين. نفس الكل متقسم لنفس عدد الأجزاء، فحجم القطعة ما اتغيّرش.'
SUMMARY_NOTE = 'ده ملخّص المحاولتين في التجربة. المحاولات دي ما تقيسش الإتقان ولا بتتحفظ بعد انتهاء الجلسة.'

_REVIEW_REF = 'review.auth-023-local-fixture'
_AUDIENCE = {'type': 'shared_fixture', 'tenant_id': None, 'learner_id': None}
_MATERIAL_ID = 'material.alpha-fractions'
_RIGHTS_ID = 'rights.alpha-fractions'
_PROFILE_ID = 'profile.alpha-fractions'
_COLLECTION_ID = 'collection.alpha-fractions'
_ANCHOR = 'fraction-rule'


def _ref(record_id):
    return {'id': record_id, 'version': VERSION}


def _record(kind, record_id, **fields):
    return {
        'kind': kind, **_ref(record_id), 'status': 'approved',
        'reviewer_ref': _REVIEW_REF, 'audience': _AUDIENCE, **fields,
    }


def _item(phase, prompt, labels, key):
    rubric_id = f'rubric.alpha-{phase}'
    item = _record(
        'item', f'item.alpha-{phase}', edition=_ref(EDITION_ID), objectives=[_ref(OBJECTIVE_ID)],
        family_id='family.alpha-equal-denominators', prompt=prompt,
        options=[{'id': f'choice.{name}', 'text': label} for name, label in zip('abc', labels)],
        rubric=_ref(rubric_id), source={**_ref(_MATERIAL_ID), 'anchor': _ANCHOR},
    )
    rubric = _record('rubric', rubric_id, grader_id='choice.v1', visibility='assessment_only',
                     config={'correct_option': f'choice.{key}'})
    return item, rubric


ITEMS = {
    'guided': _item('guided', 'معاك سُبعين، وزوّدت عليهم تلات أسباع. اختار مجموع ٢/٧ + ٣/٧.',
                    ('٥/١٤', '٥/٧', '٣/٧'), 'b'),
    'practice': _item('practice', 'اختار مجموع ٣/٨ + ١/٨ قبل التبسيط.',
                      ('٣/٨', '٤/١٦', '٤/٨'), 'c'),
}

FEEDBACK = {
    'guided': {
        'a': 'البسط ٥ مظبوط. المقام ١٤ هيغيّر حجم القطعة. القطع كلها أسباع، فخلّي المقام ٧.',
        'b': 'حسبت القطع من المجموعتين، ٢ زائد ٣. كل قطعة لسه سُبع، فالمجموع خمسة أسباع.',
        'c': 'المقام ٧ صح. البسط ٣ بيعدّ المجموعة التانية بس. ضيف السُبعين اللي بدأت بيهم.',
    },
    'practice': {
        'a': 'التلات أثمان موجودين في البداية. عدّ معاهم التُمن اللي اتضاف، وسيب المقام ٨.',
        'b': '٣ زائد ١ يساوي ٤. لو كتبت ١٦ هيتغيّر حجم القطعة. خليك على ٨ لأن القطع كلها أثمان.',
        'c': 'جمعت أربع قطع من المجموعتين، وكل قطعة لسه تُمن. المجموع أربعة أثمان.',
    },
}

_DIGEST = sha256(SOURCE_TEXT.encode('utf-8')).hexdigest()
BUNDLE = {
    'schema_version': '1.0', 'fixture_only': True,
    'records': [
        _record('profile', _PROFILE_ID, subject_tags=['quantitative'], instruction_locales=['ar-EG'],
                target_language=None, representations=['text', 'equation'], graders=['choice.v1'],
                strategies=['worked-example', 'guided-step', 'independent-practice'],
                evidence_policy='evidence.proposed-v1', retrieval_policy='retrieval.scoped-v1', allowed_tools=['none']),
        _record('rights', _RIGHTS_ID, source_ref='urn:sebaverse:authored-fixture:alpha-fractions:1',
                owner_ref='project.authored-fixtures', artifact_sha256=_DIGEST, acquisition_date='2026-11-29',
                permission_basis='Original project-authored fixture for the local teaching alpha under U37.',
                permissions={'process': True, 'display': True, 'derivatives': True, 'redistribute': False, 'train': False},
                expires_at='2028-11-29T00:00:00Z', territory=['synthetic-loopback-only'],
                restrictions='Scope is the AUTH-023 local demonstration. No official curriculum or real learner data.'),
        _record('material', _MATERIAL_ID, rights=_ref(_RIGHTS_ID), content=SOURCE_TEXT, sha256=_DIGEST,
                media_type='text/plain', anchors=[_ANCHOR]),
        _record('collection', _COLLECTION_ID, materials=[_ref(_MATERIAL_ID)]),
        _record('edition', EDITION_ID, profile=_ref(_PROFILE_ID), collection=_ref(_COLLECTION_ID),
                specification_id=None, supersedes=None,
                curriculum_key={**dict.fromkeys(('country', 'system', 'authority', 'qualification', 'specification',
                                                 'academic_year', 'grade', 'term')),
                                'subject': 'quantitative', 'language': 'ar-EG'}),
        _record('objective', OBJECTIVE_ID, edition=_ref(EDITION_ID), description='جمع كسور ليها نفس المقام.',
                source={**_ref(_MATERIAL_ID), 'anchor': _ANCHOR}),
        *ITEMS['guided'], *ITEMS['practice'],
    ],
}

LESSON = Lesson(
    lesson_id=LESSON_ID,
    version=VERSION,
    subject='رياضيات',
    title=LESSON_TITLE,
    summary='نجمع كسرين ليهم نفس المقام، ونفهم ليه المقام بيفضل زي ما هو.',
    intro_title='جمع الكسور اللي ليها نفس المقام',
    intro_body='شوف مثال، جرّب مع تلميح لو احتجته، وبعدين جاوب على سؤال جديد من غير تلميح.',
    art='fractions',
    review=Review(
        status='demonstration-reviewed',
        reviewers=(
            Reviewer(
                name='launcher_review (gpt-6.2-sol agent; AI)', kind='ai',
                scope='Source, HTTP, security and browser review of the AUTH-023 alpha; '
                      'arithmetic checked by the root agent, not this reviewer',
                date='2026-11-30', receipt='development/evidence/connected-alpha-review-2026-11-29.md',
            ),
            Reviewer(
                name='antigravity (independent AI review; follow-up)', kind='ai',
                scope='Fractions intro_body wording cleanup (remove لوحدك)',
                date='2026-12-08', receipt='development/evidence/alpha-cleanup-2026-12-08/README.md',
            ),
        ),
        educator_reviewed=False,
        native_speaker_reviewed=False,
        content_sha256='c4d704aa75501ae16e2d5b5adb6bfbb3ab75d8857d799745ab49d78c8222fa7d',
    ),
    edition_id=EDITION_ID,
    objective_id=OBJECTIVE_ID,
    objective_version=VERSION,
    query=QUERY,
    source_title=SOURCE_TITLE,
    explanation_title='نعدّ القطع ونخلّي حجمها زي ما هو',
    items=(
        LessonItem(phase='guided', title='نجمع خطوة خطوة', item=ITEMS['guided'][0], rubric=ITEMS['guided'][1],
                   answer_kind='choice', hints=(HINT,), feedback=frozen(FEEDBACK['guided'])),
        LessonItem(phase='practice', title='سؤال جديد من غير تلميح', item=ITEMS['practice'][0],
                   rubric=ITEMS['practice'][1], answer_kind='choice', hints=(), feedback=frozen(FEEDBACK['practice'])),
    ),
    summary_note=SUMMARY_NOTE,
    bundle=BUNDLE,
)
