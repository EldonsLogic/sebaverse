"""Melting lesson for the local teaching alpha (AUTH-056): original authored science content."""

from hashlib import sha256

from .types import Lesson, LessonItem, Review, Reviewer, frozen


LESSON_ID = 'melting-mass'
VERSION = 1
EDITION_ID = 'edition.alpha-melting'
OBJECTIVE_ID = 'objective.alpha-melting'
LESSON_TITLE = 'التلج لما يسيح'
SOURCE_TITLE = 'بطاقة الشرح الأصلية'
SOURCE_TEXT = (
    'في التغيّر الفيزيائي المادة بتفضل هي هي، حتى لو شكلها أو حالتها اتغيّرت. وفي التغيّر الكيميائي بتتكوّن مادة جديدة. '
    'لما التلج يسيح (ده اسمه انصهار) بيتحوّل من حالة صلبة لحالة سائلة، والسائل ده مية، يعني نفس المادة اللي التلج معمول منها، ولو برّدناه تاني هيرجع تلج. '
    'ولو التلج ساح في وعاء مقفول، الكتلة بتفضل زي ما هي، لأن مفيش مادة دخلت الوعاء ولا خرجت منه. '
    'في المثال: ١٠٠ جرام تلج لما يسيحوا كلهم في وعاء مقفول بيدّونا ١٠٠ جرام مية.'
)
QUERY = 'التلج يسيح تغير فيزيائي الكتلة وعاء مقفول'
HINTS = (
    'بص على المادة قبل وبعد: التلج كان معمول من إيه؟ والسائل اللي في الكوباية معمول من إيه؟',
    'لو حطّينا السائل ده في الفريزر، هيرجع زي ما كان؟ فكّر التغيير ده عمل مادة جديدة ولا لأ.',
)
SUMMARY_NOTE = 'ده ملخّص المحاولتين في التجربة. المحاولات دي ما تقيسش الإتقان ولا بتتحفظ بعد انتهاء الجلسة.'

_REVIEW_REF = 'review.auth-056-melting-ai'
_AUDIENCE = {'type': 'shared_fixture', 'tenant_id': None, 'learner_id': None}
_MATERIAL_ID = 'material.alpha-melting'
_RIGHTS_ID = 'rights.alpha-melting'
_PROFILE_ID = 'profile.alpha-melting'
_COLLECTION_ID = 'collection.alpha-melting'
_FAMILY_ID = 'family.alpha-melting'
_ANCHOR = 'melting-rule'


def _ref(record_id):
    return {'id': record_id, 'version': VERSION}


def _record(kind, record_id, **fields):
    return {
        'kind': kind, **_ref(record_id), 'status': 'approved',
        'reviewer_ref': _REVIEW_REF, 'audience': _AUDIENCE, **fields,
    }


def _item(phase, prompt, labels, grader_id, config):
    rubric_id = f'rubric.alpha-melting-{phase}'
    item = _record(
        'item', f'item.alpha-melting-{phase}', edition=_ref(EDITION_ID), objectives=[_ref(OBJECTIVE_ID)],
        family_id=_FAMILY_ID, prompt=prompt,
        options=[{'id': f'choice.{name}', 'text': label} for name, label in zip('abc', labels)],
        rubric=_ref(rubric_id), source={**_ref(_MATERIAL_ID), 'anchor': _ANCHOR},
    )
    rubric = _record('rubric', rubric_id, grader_id=grader_id, visibility='assessment_only', config=config)
    return item, rubric


ITEMS = {
    'guided': _item('guided', 'حطّينا مكعب تلج في كوباية، وساح وبقى مية. التلج وهو بيسيح ده تغيّر فيزيائي ولا كيميائي؟',
                    ('تغيّر فيزيائي', 'تغيّر كيميائي', 'ولا ده ولا ده، التلج بيختفي'),
                    'choice.v1', {'correct_option': 'choice.a'}),
    'practice': _item('practice', '٥٠ جرام تلج ساحوا كلهم في وعاء مقفول. كتلة المية كام جرام؟', (),
                      'numeric.v1', {'expected': '50', 'tolerance': '0', 'unit': None}),
}

FEEDBACK = {
    'guided': {
        'a': 'التلج والمية نفس المادة، اللي اتغيّر هو الحالة بس، من صلب لسائل. مفيش مادة جديدة اتكوّنت، '
             'فده تغيّر فيزيائي.',
        'b': 'في التغيّر الكيميائي بتتكوّن مادة جديدة. هنا السائل لسه مية، وده باين كمان إننا لو جمّدناها هترجع '
             'تلج تاني. مفيش مادة جديدة، فده تغيّر فيزيائي.',
        'c': 'التلج ما اختفاش، اتحوّل لمية سايلة في نفس الكوباية. نفس المادة لسه موجودة بحالة تانية، '
             'وده تغيّر فيزيائي.',
    },
    'practice': {
        'correct': 'مظبوط. التلج بقى مية من غير ما مادة تدخل الوعاء المقفول أو تخرج منه، فالكتلة فضلت ٥٠ جرام.',
        'incorrect': 'لما التلج يسيح في وعاء مقفول، مفيش مادة بتدخل ولا بتخرج، فالكتلة ما بتزيدش ولا بتقلّ. '
                     'المية ممكن تبان أقل من التلج في الحجم، بس الكتلة ما اتغيّرتش. '
                     'كتلة المية بتساوي كتلة التلج اللي في السؤال بالظبط.',
        'unparseable': 'ما قدرناش نقرا الرقم ده. اكتب الكتلة بالأرقام بس، عربي أو إنجليزي، '
                       'من غير حروف ولا وحدات ولا فاصلة أو مسافة بين الأرقام.',
    },
}

_DIGEST = sha256(SOURCE_TEXT.encode('utf-8')).hexdigest()
BUNDLE = {
    'schema_version': '1.0', 'fixture_only': True,
    'records': [
        _record('profile', _PROFILE_ID, subject_tags=['science'], instruction_locales=['ar-EG'],
                target_language=None, representations=['text'], graders=['choice.v1', 'numeric.v1'],
                strategies=['worked-example', 'guided-step', 'independent-practice'],
                evidence_policy='evidence.proposed-v1', retrieval_policy='retrieval.scoped-v1', allowed_tools=['none']),
        _record('rights', _RIGHTS_ID, source_ref='urn:sebaverse:authored-fixture:alpha-melting:1',
                owner_ref='project.authored-fixtures', artifact_sha256=_DIGEST, acquisition_date='2026-12-07',
                permission_basis='Original project-authored fixture for the local teaching alpha under U37.',
                permissions={'process': True, 'display': True, 'derivatives': True, 'redistribute': False, 'train': False},
                expires_at='2028-12-07T00:00:00Z', territory=['synthetic-loopback-only'],
                restrictions='Scope is the AUTH-056 local demonstration. No official curriculum or real learner data.'),
        _record('material', _MATERIAL_ID, rights=_ref(_RIGHTS_ID), content=SOURCE_TEXT, sha256=_DIGEST,
                media_type='text/plain', anchors=[_ANCHOR]),
        _record('collection', _COLLECTION_ID, materials=[_ref(_MATERIAL_ID)]),
        _record('edition', EDITION_ID, profile=_ref(_PROFILE_ID), collection=_ref(_COLLECTION_ID),
                specification_id=None, supersedes=None,
                curriculum_key={**dict.fromkeys(('country', 'system', 'authority', 'qualification', 'specification',
                                                 'academic_year', 'grade', 'term')),
                                'subject': 'science', 'language': 'ar-EG'}),
        _record('objective', OBJECTIVE_ID, edition=_ref(EDITION_ID),
                description='نعرف إن التلج لما يسيح ده تغيّر فيزيائي، وإن الكتلة بتفضل ثابتة في وعاء مقفول.',
                source={**_ref(_MATERIAL_ID), 'anchor': _ANCHOR}),
        *ITEMS['guided'], *ITEMS['practice'],
    ],
}

LESSON = Lesson(
    lesson_id=LESSON_ID,
    version=VERSION,
    subject='علوم',
    title=LESSON_TITLE,
    summary='نشوف التلج وهو بيسيح، ونعرف إيه اللي بيتغيّر وإيه اللي بيفضل زي ما هو.',
    intro_title='التلج لما يسيح',
    intro_body='اقرا الشرح، جرّب سؤال مع تلميحات لو احتجتها، وبعدين جاوب على سؤال جديد لوحدك.',
    art=None,
    review=Review(
        status='demonstration-reviewed',
        reviewers=(
            Reviewer(name='claude-opus-5-5 (fresh read-only review agent; AI)', kind='ai',
                     scope='Science correctness, item design and hints, feedback, rubric and Egyptian-Arabic wording '
                           '(AI language check only; not a native-speaker or educator review)',
                     date='2026-12-07',
                     receipt='development/evidence/content-driven-alpha-2026-12-07/melting-content-review.md'),
        ),
        educator_reviewed=False,
        native_speaker_reviewed=False,
        content_sha256='953695085e3a7f596f42bd0fbd83417325d56c1b98defa19b9fc229d6a456eeb',
    ),
    edition_id=EDITION_ID,
    objective_id=OBJECTIVE_ID,
    objective_version=VERSION,
    query=QUERY,
    source_title=SOURCE_TITLE,
    explanation_title='التلج بيسيح ويفضل مية',
    items=(
        LessonItem(phase='guided', title='نفكّر خطوة خطوة', item=ITEMS['guided'][0], rubric=ITEMS['guided'][1],
                   answer_kind='choice', hints=HINTS, feedback=frozen(FEEDBACK['guided'])),
        LessonItem(phase='practice', title='سؤال جديد من غير تلميح', item=ITEMS['practice'][0],
                   rubric=ITEMS['practice'][1], answer_kind='numeric', hints=(),
                   feedback=frozen(FEEDBACK['practice']), input_label='الكتلة بالجرام (رقم بس)'),
    ),
    summary_note=SUMMARY_NOTE,
    bundle=BUNDLE,
)
