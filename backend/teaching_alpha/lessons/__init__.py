"""Allowlisted lesson registry for the content-driven local teaching alpha (AUTH-056).

`validate_lessons` runs at import and raises `LessonRegistryError`, so the alpha cannot start with a lesson that is
invalid, unapproved, mislabelled or edited after review. It grades, publishes and authorizes nothing.
"""

from collections.abc import Mapping
import re
from types import MappingProxyType

from rest_framework.exceptions import ValidationError

from modules.curriculum.contracts import key as record_key, validate_bundle

from . import fractions, melting
from .types import (
    ANSWER_KINDS, CHOICE_IDS, MAX_GUIDED_HINTS, NUMERIC_FEEDBACK_KEYS, Lesson, LessonItem, Review, Reviewer,
    learner_visible_digest,
)



REVIEW_STATUS = 'demonstration-reviewed'
# AUTH-057: a lesson is (guided, practice) or (guided, practice, reason). A reason item is a choice with no hints.
# AUTH-058: or (guided, transfer, practice, reason). A transfer item is a choice with no hints, always second, so it
# comes right after item 1 and before any feedback that states the idea it applies.
PHASE_SHAPES = (('guided', 'practice'), ('guided', 'practice', 'reason'), ('guided', 'transfer', 'practice', 'reason'))
TRANSFER_POSITION = 1
CHOICE_ONLY_PHASES = ('transfer', 'reason')
NO_HINT_PHASES = ('transfer', 'practice', 'reason')
REVIEWER_KINDS = ('ai', 'educator', 'native_speaker')
GRADER_FOR_KIND = {'choice': 'choice.v1', 'numeric': 'numeric.v1'}
_LESSON_ID = re.compile(r'[a-z0-9-]{1,48}')
_REVIEW_REF = re.compile(r'review\.[a-z0-9._-]+')


class LessonRegistryError(ValueError):
    """Fixed reason code; the alpha must not start."""


def _fail(code):
    raise LessonRegistryError(code)


def _text(value):
    return type(value) is str and bool(value.strip())


def _check_review(lesson):
    review = lesson.review
    if type(review) is not Review or review.status != REVIEW_STATUS or type(review.reviewers) is not tuple:
        _fail('missing_review')
    for reviewer in review.reviewers:
        if type(reviewer) is not Reviewer or reviewer.kind not in REVIEWER_KINDS or not all(
            _text(getattr(reviewer, name)) for name in ('name', 'scope', 'date', 'receipt')
        ):
            _fail('invalid_reviewer')
        # AUTH-058 code review finding 1: an unfilled placeholder reviewer entry is not a review.
        if any(getattr(reviewer, name).lstrip().upper().startswith('PLACEHOLDER') for name in ('name', 'scope', 'date')):
            _fail('placeholder_reviewer')
    if not review.reviewers:
        _fail('missing_reviewer')
    kinds = {reviewer.kind for reviewer in review.reviewers}
    if type(review.educator_reviewed) is not bool or type(review.native_speaker_reviewed) is not bool:
        _fail('review_flag_unsupported')
    if review.educator_reviewed and 'educator' not in kinds:
        _fail('review_flag_unsupported')
    if review.native_speaker_reviewed and 'native_speaker' not in kinds:
        _fail('review_flag_unsupported')


def _check_records(lesson):
    try:
        rows = validate_bundle(lesson.bundle)
    except (ValidationError, ValueError, TypeError, KeyError, AttributeError):
        _fail('invalid_bundle')
    refs = {record.get('reviewer_ref') for record in rows.values()}
    if any(record.get('status') != 'approved' for record in rows.values()):
        _fail('unapproved_record')
    if len(refs) != 1 or not all(type(ref) is str and _REVIEW_REF.fullmatch(ref) for ref in refs):
        _fail('reviewer_ref_mismatch')
    edition = rows.get(('edition', lesson.edition_id, lesson.version))
    objective = rows.get(('objective', lesson.objective_id, lesson.objective_version))
    if edition is None or objective is None or objective['edition'] != {'id': lesson.edition_id, 'version': lesson.version}:
        _fail('edition_mismatch')
    return rows


def _check_item(entry, phase, rows, lesson):
    if type(entry) is not LessonItem or entry.phase != phase or not _text(entry.title):
        _fail('invalid_items')
    item, rubric = entry.item, entry.rubric
    if not isinstance(item, dict) or not isinstance(rubric, dict):
        _fail('record_not_in_bundle')
    for record in (item, rubric):
        try:
            identity = record_key(record)
        except (KeyError, TypeError):
            _fail('record_not_in_bundle')
        if rows.get(identity) != record:
            _fail('record_not_in_bundle')
    if item['kind'] != 'item' or rubric['kind'] != 'rubric' or item['rubric'] != {
        'id': rubric['id'], 'version': rubric['version']
    }:
        _fail('record_not_in_bundle')
    if item['edition'] != {'id': lesson.edition_id, 'version': lesson.version} or {
        'id': lesson.objective_id, 'version': lesson.objective_version
    } not in item['objectives']:
        _fail('edition_mismatch')
    if type(entry.hints) is not tuple or not all(_text(hint) for hint in entry.hints):
        _fail('hint_count')
    if phase == 'guided' and not 1 <= len(entry.hints) <= MAX_GUIDED_HINTS:
        _fail('hint_count')
    if phase in NO_HINT_PHASES and entry.hints:
        _fail('hint_count')
    if phase in CHOICE_ONLY_PHASES and entry.answer_kind != 'choice':
        _fail('invalid_items')
    if entry.answer_kind not in ANSWER_KINDS or rubric['grader_id'] != GRADER_FOR_KIND[entry.answer_kind]:
        _fail('kind_grader_mismatch')
    feedback = entry.feedback
    if not isinstance(feedback, Mapping) or not all(_text(text) for text in feedback.values()):
        _fail('feedback_incomplete')
    if entry.answer_kind == 'choice':
        option_ids = [option['id'] for option in item['options']]
        if not 2 <= len(option_ids) <= len(CHOICE_IDS) or option_ids != [
            f'choice.{name}' for name in CHOICE_IDS[:len(option_ids)]
        ]:
            _fail('invalid_options')
        if set(feedback) != {option_id.removeprefix('choice.') for option_id in option_ids}:
            _fail('feedback_incomplete')
        if entry.input_label is not None:
            _fail('invalid_input_label')
    else:
        if item['options'] != []:
            _fail('invalid_options')
        if set(feedback) != set(NUMERIC_FEEDBACK_KEYS):
            _fail('feedback_incomplete')
        if not _text(entry.input_label):
            _fail('invalid_input_label')


def _check_lesson(lesson_id, lesson):
    if type(lesson) is not Lesson or type(lesson_id) is not str or lesson.lesson_id != lesson_id:
        _fail('invalid_lesson')
    if not _LESSON_ID.fullmatch(lesson_id) or type(lesson.version) is not int or lesson.version < 1:
        _fail('invalid_lesson')
    if not all(_text(getattr(lesson, name)) for name in (
        'subject', 'title', 'summary', 'intro_title', 'intro_body', 'query', 'source_title', 'explanation_title',
        'summary_note',
    )) or lesson.art not in ('fractions', None):
        _fail('invalid_lesson')
    _check_review(lesson)
    rows = _check_records(lesson)
    if type(lesson.items) is not tuple or len(lesson.items) not in {len(shape) for shape in PHASE_SHAPES}:
        _fail('invalid_items')
    phases = next(shape for shape in PHASE_SHAPES if len(shape) == len(lesson.items))
    if 'transfer' in phases and phases.index('transfer') != TRANSFER_POSITION:
        _fail('invalid_items')
    for entry, phase in zip(lesson.items, phases):
        _check_item(entry, phase, rows, lesson)
    # AUTH-058 contract review: two positions must never be the same item record.
    if len({(entry.item['id'], entry.item['version']) for entry in lesson.items}) != len(lesson.items):
        _fail('duplicate_item')
    if lesson.review.content_sha256 != learner_visible_digest(lesson):
        _fail('content_changed_after_review')



def _check_distinct_review_refs(lessons):
    """Two lessons must not share one review reference (AUTH-056 review finding 4)."""
    seen = set()
    for lesson in lessons.values():
        refs = {record.get('reviewer_ref') for record in lesson.bundle['records']}
        if refs & seen:
            _fail('reviewer_ref_shared')
        seen |= refs


def validate_lessons(lessons):
    """Fail closed unless every lesson in the registry is complete, approved and unchanged since review."""
    if not isinstance(lessons, Mapping) or not lessons:
        _fail('invalid_registry')
    for lesson_id, lesson in lessons.items():
        _check_lesson(lesson_id, lesson)
    _check_distinct_review_refs(lessons)
    return lessons


LESSONS = MappingProxyType({lesson.lesson_id: lesson for lesson in (fractions.LESSON, melting.LESSON)})
validate_lessons(LESSONS)


def get(lesson_id):
    """Return an allowlisted lesson, or None. Never builds a bundle from input."""
    if type(lesson_id) is not str:
        return None
    return LESSONS.get(lesson_id)

