"""Melting lesson for the local teaching alpha (AUTH-056, v2 under AUTH-057): original authored science content."""

from hashlib import sha256

from .types import Lesson, LessonItem, Review, Reviewer, frozen


LESSON_ID = 'melting-mass'
VERSION = 2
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
SUMMARY_NOTE = 'ده ملخّص المحاولات التلاتة في التجربة. المحاولات دي ما تقيسش الإتقان ولا بتتحفظ بعد انتهاء الجلسة.'

_REVIEW_REF = 'review.auth-057-melting-ai'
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
    # Prediction: needs conservation and a subtraction; the prompt never states the expected number.
    'practice': _item('practice', 'عندنا برطمان فاضي بغطاه، كتلته ١٨٠ جرام. حطّينا فيه تلج وقفلناه كويس، '
                                  'فبقت كتلة البرطمان والتلج مع بعض ٢٣٠ جرام. سبنا البرطمان مقفول لحد ما التلج كله ساح. '
                                  'توقّع: كتلة المية اللي جوّه البرطمان هتبقى كام جرام؟', (),
                      'numeric.v1', {'expected': '50', 'tolerance': '0', 'unit': None}),
    'reason': _item('reason', 'أنهي تفسير صح لكتلة المية اللي في البرطمان المقفول بعد ما التلج ساح؟',
                    ('المية بتاخد حجم أقل من التلج، فكتلتها في الحقيقة أقل شوية والفرق صغير مش باين.',
                     'الغطا منع أي مادة إنها تدخل البرطمان أو تطلع منه، والمية دي هي التلج نفسه بعد ما ساح.',
                     'التلج وهو بيسيح بيتحوّل لمادة جديدة، والغطا منعها تخرج فكتلتها فضلت زي كتلة التلج.'),
                    'choice.v1', {'correct_option': 'choice.b'}),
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
        'correct': 'مظبوط. طرحت كتلة البرطمان من الكتلة الكلية فطلعت كتلة التلج، وكتلة المية طلعت زيها بالظبط. '
                   'السؤال الجاي هيسألك ليه.',
        'incorrect': 'غالبًا فيه خطوة فاتتك. الكتلة الكلية فيها كتلة البرطمان كمان، فلازم تطرحها عشان يفضل التلج '
                     'لوحده. ولو خلّيت المية أخف من التلج، راجع ده: كتلة المية هنا بتساوي كتلة التلج.',
        'unparseable': 'ما قدرناش نقرا الرقم ده. اكتب الكتلة بالأرقام بس، عربي أو إنجليزي، '
                       'من غير حروف ولا وحدات ولا فاصلة أو مسافة بين الأرقام.',
    },
    'reason': {
        'a': 'الحجم والكتلة حاجتين مختلفتين. المية فعلًا بتاخد حجم أقل من التلج، بس الكتلة بتعتمد على كمية المادة، '
             'وكمية المادة ما اتغيّرتش لأن البرطمان مقفول. فكتلة المية زي كتلة التلج بالظبط.',
        'b': 'مظبوط. البرطمان مقفول فمفيش مادة دخلت ولا خرجت، فالكتلة اللي جوّاه ما اتغيّرتش. والمية دي هي التلج '
             'نفسه بعد ما ساح، نفس المادة بحالة تانية، عشان كده كتلتها هي كتلة التلج.',
        'c': 'نص التفسير صح: البرطمان المقفول بيحافظ على الكتلة (وده صح حتى لو فيه تغيّر كيميائي). بس الانصهار ما بيكوّنش مادة جديدة، المية هي نفس '
             'المادة، ولو برّدناها هترجع تلج. التفسير الكامل: مفيش مادة دخلت ولا خرجت، ونفس المادة غيّرت حالتها بس.',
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
        _record('rights', _RIGHTS_ID, source_ref='urn:sebaverse:authored-fixture:alpha-melting:2',
                owner_ref='project.authored-fixtures', artifact_sha256=_DIGEST, acquisition_date='2026-12-07',
                permission_basis='Original project-authored fixture for the local teaching alpha under U37.',
                permissions={'process': True, 'display': True, 'derivatives': True, 'redistribute': False, 'train': False},
                expires_at='2028-12-07T00:00:00Z', territory=['synthetic-loopback-only'],
                restrictions='Scope is the AUTH-056 local demonstration, revised to v2 under AUTH-057. No official curriculum or real learner data.'),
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
        *ITEMS['guided'], *ITEMS['practice'], *ITEMS['reason'],
    ],
}

LESSON = Lesson(
    lesson_id=LESSON_ID,
    version=VERSION,
    subject='علوم',
    title=LESSON_TITLE,
    summary='نشوف التلج وهو بيسيح، ونعرف إيه اللي بيتغيّر وإيه اللي بيفضل زي ما هو.',
    intro_title='التلج لما يسيح',
    intro_body='اقرا الشرح، جرّب سؤال مع تلميحات لو احتجتها، وبعدين توقّع رقم لوحدك، وفي الآخر اختار التفسير '
               'اللي يوضّح توقّعك. هي تلات محاولات للتجربة بس.',
    art=None,
    review=Review(
        status='demonstration-reviewed',
        reviewers=(
            Reviewer(name='claude-opus-5-5 (fresh read-only review agent; AI)', kind='ai',
                     scope='Melting v2: science correctness, prediction and reason items, give-away check, feedback, '
                           'Egyptian-Arabic wording (AI language check only; not a native-speaker or educator review)',
                     date='2026-12-07',
                     receipt='development/evidence/alpha-refinements-2026-12-07/melting-v2-content-review.md'),
        ),
        educator_reviewed=False,
        native_speaker_reviewed=False,
        content_sha256='1f7fe8ff58e888d99f3aba6abbda8a3b1fbc2aa1a2445d851a3e61a6d0f40cd3',
    ),
    edition_id=EDITION_ID,
    objective_id=OBJECTIVE_ID,
    objective_version=VERSION,
    query=QUERY,
    source_title=SOURCE_TITLE,
    explanation_title='التلج بيسيح ويفضل نفس المادة',
    items=(
        LessonItem(phase='guided', title='نفكّر خطوة خطوة', item=ITEMS['guided'][0], rubric=ITEMS['guided'][1],
                   answer_kind='choice', hints=HINTS, feedback=frozen(FEEDBACK['guided'])),
        LessonItem(phase='practice', title='توقّع من غير تلميح', item=ITEMS['practice'][0],
                   rubric=ITEMS['practice'][1], answer_kind='numeric', hints=(),
                   feedback=frozen(FEEDBACK['practice']), input_label='الكتلة بالجرام (رقم بس)'),
        LessonItem(phase='reason', title='ليه حصل كده؟', item=ITEMS['reason'][0], rubric=ITEMS['reason'][1],
                   answer_kind='choice', hints=(), feedback=frozen(FEEDBACK['reason'])),
    ),
    summary_note=SUMMARY_NOTE,
    bundle=BUNDLE,
)
