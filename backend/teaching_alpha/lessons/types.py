"""Shared lesson interface for the content-driven local teaching alpha (AUTH-056).

Root-owned contract. Lesson modules build `Lesson` values; the service reads them. Nothing here grades,
publishes or authorizes: grading stays in `modules.assessment.grader`, transitions in the tutoring state machine.
"""

from dataclasses import dataclass
from hashlib import sha256
import json
from types import MappingProxyType
from typing import Mapping


ANSWER_KINDS = ('choice', 'numeric')
CHOICE_IDS = ('a', 'b', 'c')
NUMERIC_FEEDBACK_KEYS = ('correct', 'incorrect', 'unparseable')
MAX_GUIDED_HINTS = 2
NUMERIC_MAX_CHARS = 16


@dataclass(frozen=True, slots=True)
class Reviewer:
    """One review actually performed on this lesson version."""

    name: str          # who reviewed: an agent/model identity or a named person
    kind: str          # 'ai' | 'educator' | 'native_speaker'
    scope: str         # what the review covered
    date: str          # ISO date
    receipt: str       # repository path of the review record


@dataclass(frozen=True, slots=True)
class Review:
    """Demonstration-review status shown to learners. Never implies educator approval without evidence."""

    status: str                       # 'demonstration-reviewed'
    reviewers: tuple[Reviewer, ...]
    educator_reviewed: bool           # True only with an 'educator' Reviewer entry
    native_speaker_reviewed: bool     # True only with a 'native_speaker' Reviewer entry
    content_sha256: str               # learner_visible_digest() of the reviewed lesson; recomputed at load


@dataclass(frozen=True, slots=True)
class LessonItem:
    phase: str                        # 'guided' (item 1), 'transfer' (AUTH-058, second only), 'practice' or 'reason'
    title: str                        # question heading
    item: Mapping                     # curriculum-v1 item record
    rubric: Mapping                   # curriculum-v1 rubric record (never sent to the client)
    answer_kind: str                  # 'choice' (choice.v1) or 'numeric' (numeric.v1)
    hints: tuple[str, ...]            # guided: 1..MAX_GUIDED_HINTS; transfer, practice and reason: ()
    feedback: Mapping[str, str]       # choice: keys CHOICE_IDS used by options; numeric: NUMERIC_FEEDBACK_KEYS
    input_label: str | None = None    # numeric only: visible label of the number field


@dataclass(frozen=True, slots=True)
class Lesson:
    lesson_id: str                    # [a-z0-9-]{1,48}, stable public id
    version: int
    subject: str                      # display label, e.g. 'رياضيات'
    title: str
    summary: str                      # one-line picker description
    intro_title: str                  # intro screen heading after the lesson is picked
    intro_body: str                   # intro screen body
    art: str | None                   # 'fractions' or None (neutral layout)
    review: Review
    edition_id: str
    objective_id: str
    objective_version: int
    query: str                        # retrieval query that grounds the explanation in the source
    source_title: str
    explanation_title: str
    items: tuple[LessonItem, ...]     # (guided, practice), (guided, practice, reason) (AUTH-057) or (guided, transfer, practice, reason) (AUTH-058)
    summary_note: str                 # honest note: no mastery claim, not saved
    bundle: Mapping                   # curriculum-v1 bundle containing every record above


def frozen(mapping):
    return MappingProxyType(dict(mapping))


def learner_visible_digest(lesson):
    """SHA-256 over every learner-visible string, so a post-review edit cannot keep a stale review label."""
    source_text = [record.get('content') for record in lesson.bundle['records'] if record.get('kind') == 'material']
    visible = {
        'lesson_id': lesson.lesson_id, 'version': lesson.version, 'subject': lesson.subject, 'title': lesson.title,
        'art': lesson.art,
        'summary': lesson.summary, 'intro_title': lesson.intro_title, 'intro_body': lesson.intro_body,
        'source_title': lesson.source_title, 'explanation_title': lesson.explanation_title,
        'source_text': source_text, 'summary_note': lesson.summary_note,
        'items': [{
            'phase': entry.phase, 'title': entry.title, 'prompt': entry.item.get('prompt'),
            'options': [option.get('text') for option in entry.item.get('options', [])],
            'hints': list(entry.hints), 'feedback': dict(sorted(entry.feedback.items())),
            'input_label': entry.input_label, 'rubric_config': dict(sorted(entry.rubric.get('config', {}).items())),
        } for entry in lesson.items],
    }
    return sha256(json.dumps(visible, ensure_ascii=False, sort_keys=True).encode('utf-8')).hexdigest()
