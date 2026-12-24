"""AUTH-056/057/058 HTTP tests: lesson picker, lesson-scoped sessions, numeric answers, hint limits, the melting
transfer and reason steps, the alpha evidence record and support labels, and no leaks."""

from dataclasses import replace
from itertools import count
import json

from django.test import Client, override_settings
import pytest

from modules.assessment.grader import GradeDecision
from modules.tutoring import state_machine
from teaching_alpha import lessons, service


HOST = '127.0.0.1:5175'
ORIGIN = f'http://{HOST}'
FRACTIONS = 'fractions-same-denominator'
MELTING = 'melting-mass'
MAX_REPLY_BYTES = 16_384
_ids = count()


def phase_index(lesson_id, phase):
    """Item index by phase, so the tests follow the registry's item order (AUTH-058 melting v3)."""
    return [entry.phase for entry in lessons.get(lesson_id).items].index(phase)


M_TRANSFER = phase_index(MELTING, 'transfer')
M_PRACTICE = phase_index(MELTING, 'practice')
M_REASON = phase_index(MELTING, 'reason')
ROW_FOR_PHASE = {'guided': 'first', 'transfer': 'transfer', 'practice': 'practice', 'reason': 'reason'}
SUPPORT_VALUES = ('hint', 'tutor_question', 'hint_and_tutor', 'after_explanation', 'fresh_unassisted')


def summary_rows(lesson_id):
    return [ROW_FOR_PHASE[entry.phase] for entry in lessons.get(lesson_id).items]


@pytest.fixture(autouse=True)
def settings_override():
    with override_settings(
        ROOT_URLCONF='teaching_alpha.urls',
        MIDDLEWARE=['teaching_alpha.views.AlphaBoundary', 'django.middleware.csrf.CsrfViewMiddleware'],
        CSRF_FAILURE_VIEW='teaching_alpha.views.csrf_denied',
        CSRF_COOKIE_NAME='alpha_csrf',
        CSRF_COOKIE_AGE=None,
        CSRF_COOKIE_HTTPONLY=True,
        CSRF_COOKIE_SAMESITE='Strict',
        CSRF_COOKIE_PATH='/api/alpha',
        CSRF_TRUSTED_ORIGINS=[],
        ALLOWED_HOSTS=['127.0.0.1'],
        DEBUG=False,
        DATA_UPLOAD_MAX_MEMORY_SIZE=4096,
    ):
        service._sessions.clear()
        yield
        service._sessions.clear()


# --- mirror of web/src/teaching_alpha/api.ts validators (feedback adds answer_kind and has_next) ---

VIEW_KEYS = {'stage', 'revision', 'lesson', 'lesson_title', 'title', 'body', 'source_available', 'question',
             'feedback', 'summary', 'tutor_reply', 'help'}
QUESTION_KEYS = {'phase', 'prompt', 'answer_kind', 'choices', 'input', 'hint_allowed', 'hint_limit', 'hints',
                 'hint_used'}
FEEDBACK_KEYS = {'correct', 'text', 'chosen_label', 'answer_kind', 'has_next'}
LESSON_KEYS = {'id', 'title', 'subject', 'summary', 'intro_title', 'intro_body', 'art', 'review'}
REVIEW_KEYS = {'status', 'ai_reviewed', 'educator_reviewed', 'native_speaker_reviewed'}


def _text(value, limit=2000):
    return type(value) is str and 0 < len(value) <= limit


def check_view(view):
    assert set(view) == VIEW_KEYS
    assert type(view['revision']) is int and 0 <= view['revision'] <= service.MAX_REVISION
    assert set(view['lesson']) == {'id', 'title', 'subject', 'art'}
    assert _text(view['lesson_title'], 120) and _text(view['title'], 120)
    assert view['body'] is None or _text(view['body'])
    assert type(view['source_available']) is bool
    assert view['tutor_reply'] is None or set(view['tutor_reply']) == {'kind', 'responder_mode', 'text', 'citations'}
    stage, question, feedback, summary = view['stage'], view['question'], view['feedback'], view['summary']
    help_state = view['help']
    assert set(help_state) == {'mode', 'remaining_hints', 'suggestions'}
    assert type(help_state['remaining_hints']) is int and 0 <= help_state['remaining_hints'] <= 3
    assert type(help_state['suggestions']) is list
    assert all(_text(question_text, 300) for question_text in help_state['suggestions'])
    assert len(set(help_state['suggestions'])) == len(help_state['suggestions'])
    if help_state['mode'] == 'unavailable':
        assert help_state['remaining_hints'] == 0 and help_state['suggestions'] == []
    elif stage == 'explanation':
        assert help_state['mode'] == 'explanation' and help_state['remaining_hints'] == 0
        assert len(help_state['suggestions']) == 2
    else:
        assert stage == 'question' and question['phase'] == 'guided'
        remaining = question['hint_limit'] - len(question['hints'])
        assert help_state['remaining_hints'] == remaining and help_state['suggestions'] == []
        assert help_state['mode'] == ('hint' if remaining else 'exhausted')
    if stage == 'explanation':
        assert question is None and feedback is None and summary is None
    elif stage == 'question':
        assert feedback is None and summary is None and set(question) == QUESTION_KEYS
        assert question['phase'] in ('guided', 'transfer', 'practice', 'reason')
        assert question['phase'] == 'guided' or not view['source_available']
        assert _text(question['prompt']) and type(question['hint_allowed']) is bool
        assert type(question['hint_used']) is bool and 0 <= question['hint_limit'] <= 8
        assert all(_text(hint) for hint in question['hints']) and len(question['hints']) <= question['hint_limit']
        if question['answer_kind'] == 'choice':
            assert question['input'] is None and 2 <= len(question['choices']) <= 3
            assert all(set(choice) == {'id', 'label'} and choice['id'] in 'abc' and _text(choice['label'], 120)
                       for choice in question['choices'])
        else:
            assert question['answer_kind'] == 'numeric' and question['choices'] is None
            assert set(question['input']) == {'label', 'max_length'} and _text(question['input']['label'], 200)
            assert question['input']['max_length'] == 16
    elif stage == 'feedback':
        assert question is None and summary is None and set(feedback) == FEEDBACK_KEYS
        assert type(feedback['correct']) is bool and _text(feedback['text']) and _text(feedback['chosen_label'], 120)
        assert feedback['answer_kind'] in ('choice', 'numeric') and type(feedback['has_next']) is bool
    else:
        assert stage == 'summary' and question is None and feedback is None
        rows = summary_rows(view['lesson']['id'])
        assert list(summary) == [*rows, 'note', 'support'] and _text(summary['note'])
        for row in rows:
            assert set(summary[row]) == {'correct', 'assisted'}
            assert all(type(flag) is bool for flag in summary[row].values())
        assert list(summary['support']) == rows and all(value in SUPPORT_VALUES for value in summary['support'].values())


# --- client helpers ---

class Learner:
    def __init__(self):
        self.client = Client(enforce_csrf_checks=True, HTTP_HOST=HOST)
        response = self.client.get('/api/alpha/bootstrap')
        assert response.status_code == 200
        self.token = response.json()['csrf_token']
        self.view = None
        self.bodies = []

    def post(self, path, body):
        response = self.client.post('/api/alpha/' + path, body, content_type='application/json',
                                    HTTP_ORIGIN=ORIGIN, HTTP_X_CSRFTOKEN=self.token)
        self._record(response)
        return response

    def get(self, path):
        response = self.client.get('/api/alpha/' + path)
        self._record(response)
        return response

    def _record(self, response):
        assert response['Content-Type'] == 'application/json'
        assert len(response.content) <= MAX_REPLY_BYTES
        self.bodies.append(json.dumps(response.json(), ensure_ascii=False))

    def start(self, lesson_id):
        response = self.post('start', {'lesson_id': lesson_id})
        assert response.status_code == 200, response.content
        self.view = response.json()
        check_view(self.view)
        return self.view

    def command(self, action, revision=None, command_id=None, **fields):
        return {'revision': self.view['revision'] if revision is None else revision,
                'command_id': command_id or f'cmd-{next(_ids)}', 'action': action, **fields}

    def act(self, action, **fields):
        body = self.command(action, **fields)
        response = self.post('action', body)
        assert response.status_code == 200, response.content
        self.view = response.json()
        check_view(self.view)
        return body

    def state(self):
        response = self.get('state')
        assert response.status_code == 200
        return response.json()


def error(response, status, code):
    assert response.status_code == status, response.content
    assert response.json() == {'error': code}
    assert response['Cache-Control'] == 'no-store'


def correct_choice(lesson_id, index):
    return lessons.get(lesson_id).items[index].rubric['config']['correct_option'].removeprefix('choice.')


def wrong_choice(lesson_id, index):
    return next(choice for choice in 'abc' if choice != correct_choice(lesson_id, index))


def melting_transfer(learner):
    """Start melting and move to the transfer item with an unhinted correct guided answer."""
    learner.start(MELTING)
    learner.act('continue')
    learner.act('answer', choice=correct_choice(MELTING, 0))
    learner.act('continue')
    assert learner.view['question']['phase'] == 'transfer'
    return learner


def melting_numeric(learner):
    """Move on to the numeric prediction item after a correct transfer answer."""
    melting_transfer(learner)
    learner.act('answer', choice=correct_choice(MELTING, M_TRANSFER))
    learner.act('continue')
    assert learner.view['question']['answer_kind'] == 'numeric'
    assert learner.view['question']['phase'] == 'practice'
    return learner


def melting_reason(learner):
    """Move on to the melting reason item after a correct prediction."""
    melting_numeric(learner)
    learner.act('answer', value='50')
    learner.act('continue')
    question = learner.view['question']
    assert question['answer_kind'] == 'choice' and question['phase'] == 'reason'
    return learner


def finish_after_feedback(learner):
    """From melting prediction feedback, answer the reason item correctly and reach the summary."""
    learner.act('continue')
    assert learner.view['question']['phase'] == 'reason'
    learner.act('answer', choice=correct_choice(MELTING, M_REASON))
    learner.act('continue')
    assert learner.view['stage'] == 'summary'


# --- /lessons ---

def test_lessons_lists_public_fields_only():
    learner = Learner()
    response = learner.get('lessons')
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {'lessons'}
    assert [entry['id'] for entry in body['lessons']] == [FRACTIONS, MELTING]
    for entry in body['lessons']:
        lesson = lessons.get(entry['id'])
        assert set(entry) == LESSON_KEYS and set(entry['review']) == REVIEW_KEYS
        assert entry == {
            'id': lesson.lesson_id, 'title': lesson.title, 'subject': lesson.subject, 'summary': lesson.summary,
            'intro_title': lesson.intro_title, 'intro_body': lesson.intro_body, 'art': lesson.art,
            'review': {'status': lesson.review.status,
                       'ai_reviewed': any(reviewer.kind == 'ai' for reviewer in lesson.review.reviewers),
                       'educator_reviewed': lesson.review.educator_reviewed,
                       'native_speaker_reviewed': lesson.review.native_speaker_reviewed},
        }
        text = learner.bodies[-1]
        for entry_item in lesson.items:
            assert entry_item.item['prompt'] not in text
            assert not any(hint in text for hint in entry_item.hints)
            assert not any(feedback in text for feedback in entry_item.feedback.values())
    assert body['lessons'][0]['review']['ai_reviewed'] is True
    for marker in ('rubric', 'correct_option', 'expected', 'tolerance', 'options', 'choices', 'hint', 'feedback'):
        assert marker not in learner.bodies[-1]
    error(learner.post('lessons', {}), 405, 'invalid_method')
    assert not service._sessions


# --- start ---

@pytest.mark.parametrize('body', [
    {}, {'lesson_id': 'unknown-lesson'}, {'lesson_id': 7}, {'lesson_id': None}, {'lesson_id': [FRACTIONS]},
    {'lesson_id': FRACTIONS, 'extra': 1}, {'lesson': FRACTIONS}, {'lesson_id': FRACTIONS.upper()},
    {'lesson_id': f' {FRACTIONS}'},
])
def test_start_requires_exactly_a_registered_lesson_id(body):
    learner = Learner()
    error(learner.post('start', body), 400, 'invalid_request')
    assert not service._sessions


def test_start_view_comes_from_the_chosen_lesson():
    for lesson_id in (FRACTIONS, MELTING):
        lesson = lessons.get(lesson_id)
        view = Learner().start(lesson_id)
        assert view['lesson'] == {'id': lesson_id, 'title': lesson.title, 'subject': lesson.subject, 'art': lesson.art}
        assert view['lesson_title'] == lesson.title and view['title'] == lesson.explanation_title
        assert view['stage'] == 'explanation' and view['body'] == next(record['content'] for record in lesson.bundle['records'] if record['kind'] == 'material')


# --- numeric answers end to end ---

@pytest.mark.parametrize(('value', 'correct', 'key'), [
    ('50', True, 'correct'), ('٥٠', True, 'correct'), ('+50', True, 'correct'), ('50.0', True, 'correct'),
    ('٥٠٫٠', True, 'correct'), (' 50 ', True, 'correct'),
    ('49', False, 'incorrect'), ('51', False, 'incorrect'),
    ('5,0', False, 'unparseable'), ('5 0', False, 'unparseable'), ('5e1', False, 'unparseable'),
    ('۵۰', False, 'unparseable'),
])
def test_numeric_normalization_through_http(value, correct, key):
    learner = melting_numeric(Learner())
    entry = lessons.get(MELTING).items[M_PRACTICE]
    learner.act('answer', value=value)
    assert learner.view['stage'] == 'feedback'
    assert learner.view['feedback'] == {'correct': correct, 'text': entry.feedback[key],
                                        'chosen_label': value.strip(), 'answer_kind': 'numeric', 'has_next': True}
    finish_after_feedback(learner)
    assert learner.view['summary']['practice'] == {'correct': correct, 'assisted': False}
    assert learner.view['summary']['reason'] == {'correct': True, 'assisted': False}


@pytest.mark.parametrize('value', ['', ' ', '\t\n', '1' * 17, '٥' * 17, '\ud800'])
def test_numeric_empty_long_or_surrogate_value_is_refused_without_change(value):
    learner = melting_numeric(Learner())
    before = learner.state()
    error(learner.post('action', learner.command('answer', value=value)), 400, 'invalid_request')
    assert learner.state() == before


@pytest.mark.parametrize(('value', 'correct', 'label'), [('50\t', True, '50'), ('\n50', True, '50'),
                                                       ('5\x000', False, '5\x000')])
def test_control_characters_go_to_the_grader(value, correct, label):
    learner = melting_numeric(Learner())
    learner.act('answer', value=value)
    assert (learner.view['feedback']['correct'], learner.view['feedback']['chosen_label']) == (correct, label)


def test_sixteen_character_value_is_graded():
    learner = melting_numeric(Learner())
    learner.act('answer', value='0' * 14 + '50')
    assert learner.view['feedback']['correct'] is True and learner.view['feedback']['chosen_label'] == '0' * 14 + '50'


# --- malformed answers ---

@pytest.mark.parametrize('fields', [
    {'choice': 'a', 'value': '50'}, {}, {'value': 50}, {'value': None}, {'value': ['50']}, {'choice': 'd'},
    {'choice': 'A'}, {'choice': 1}, {'choice': 'a', 'extra': 1}, {'value': '50', 'grade': 'correct'},
])
def test_malformed_answers_are_refused_by_the_view(fields):
    for prepare in (lambda learner: (learner.start(MELTING), learner.act('continue')), melting_transfer,
                    melting_numeric, melting_reason):
        learner = Learner()
        prepare(learner)
        before = learner.state()
        body = {**learner.command('answer'), **fields}
        error(learner.post('action', body), 400, 'invalid_request')
        assert learner.state() == before


@pytest.mark.parametrize('action', ['continue', 'hint'])
def test_answer_fields_on_other_actions_are_refused(action):
    learner = Learner()
    learner.start(MELTING)
    learner.act('continue')
    for fields in ({'choice': 'a'}, {'value': '50'}):
        error(learner.post('action', learner.command(action, **fields)), 400, 'invalid_request')


def test_answer_field_of_the_wrong_kind_is_refused_by_the_service():
    learner = Learner()
    learner.start(MELTING)
    learner.act('continue')
    before = learner.state()
    error(learner.post('action', learner.command('answer', value='50')), 400, 'invalid_request')
    assert learner.state() == before
    learner.act('answer', choice='a')
    learner.act('continue')
    assert learner.view['question']['phase'] == 'transfer'
    before = learner.state()
    for value in ('50', correct_choice(MELTING, M_TRANSFER), 'a'):
        error(learner.post('action', learner.command('answer', value=value)), 400, 'invalid_request')
    assert learner.state() == before
    learner.act('answer', choice=correct_choice(MELTING, M_TRANSFER))
    learner.act('continue')
    before = learner.state()
    for choice in ('a', 'b', 'c'):
        error(learner.post('action', learner.command('answer', choice=choice)), 400, 'invalid_request')
    assert learner.state() == before
    learner.act('answer', value='50')
    learner.act('continue')
    assert learner.view['question']['phase'] == 'reason'
    before = learner.state()
    for value in ('50', correct_choice(MELTING, M_REASON), 'a'):
        error(learner.post('action', learner.command('answer', value=value)), 400, 'invalid_request')
    assert learner.state() == before
    fractions = Learner()
    fractions.start(FRACTIONS)
    fractions.act('continue')
    before = fractions.state()
    error(fractions.post('action', fractions.command('answer', value='5/7')), 400, 'invalid_request')
    assert fractions.state() == before


def test_choice_not_among_item_options_is_refused(monkeypatch):
    lesson = lessons.get(MELTING)
    guided = lesson.items[0]
    two = {**guided.item, 'options': guided.item['options'][:2]}
    narrowed = replace(lesson, items=(replace(guided, item=two), *lesson.items[1:]))
    monkeypatch.setattr(lessons, 'get', lambda lesson_id: narrowed if lesson_id == MELTING else None)
    learner = Learner()
    learner.start(MELTING)
    learner.act('continue')
    before = learner.state()
    assert [choice['id'] for choice in before['question']['choices']] == ['a', 'b']
    error(learner.post('action', learner.command('answer', choice='c')), 400, 'invalid_request')
    assert learner.state() == before


# --- hints ---

@pytest.mark.parametrize('lesson_id', [FRACTIONS, MELTING])
def test_hint_limit_follows_the_lesson(lesson_id):
    hints = lessons.get(lesson_id).items[0].hints
    learner = Learner()
    learner.start(lesson_id)
    learner.act('continue')
    question = learner.view['question']
    assert question['hint_limit'] == len(hints) and question['hints'] == [] and question['hint_allowed']
    assert not question['hint_used']
    for shown in range(1, len(hints) + 1):
        learner.act('hint')
        question = learner.view['question']
        assert question['hints'] == list(hints[:shown]) and question['hint_used']
        assert question['hint_allowed'] is (shown < len(hints))
        for unrevealed in hints[shown:]:
            assert unrevealed not in learner.bodies[-1]
    before = learner.state()
    error(learner.post('action', learner.command('hint')), 409, 'invalid_action')
    assert learner.state() == before
    learner.act('answer', choice='b' if lesson_id == FRACTIONS else correct_choice(MELTING, 0))
    learner.act('continue')
    later = ([('transfer', {'choice': correct_choice(MELTING, M_TRANSFER)}), ('practice', {'value': '50'}),
              ('reason', None)] if lesson_id == MELTING else [('practice', None)])
    for phase, answer in later:
        question = learner.view['question']
        assert question['phase'] == phase and question['hint_limit'] == 0 and question['hints'] == []
        assert not question['hint_allowed'] and not question['hint_used']
        before = learner.state()
        error(learner.post('action', learner.command('hint')), 409, 'invalid_action')
        assert learner.state() == before
        error(learner.post('action', learner.command('hint')), 409, 'invalid_action')
        assert learner.state() == before
        if answer is not None:
            learner.act('answer', **answer)
            learner.act('continue')


def test_hint_outside_question_is_refused():
    learner = Learner()
    learner.start(MELTING)
    error(learner.post('action', learner.command('hint')), 409, 'invalid_action')
    learner.act('continue')
    learner.act('answer', choice='b')
    before = learner.state()
    error(learner.post('action', learner.command('hint')), 409, 'invalid_action')
    assert learner.state() == before


# --- lesson switching, separation and the session cap ---

def test_starting_b_replaces_a_on_the_same_cookie():
    learner = Learner()
    learner.start(FRACTIONS)
    held = learner.act('continue')
    stale = learner.command('hint')
    learner.start(MELTING)
    current = learner.view
    assert current['lesson']['id'] == MELTING and len(service._sessions) == 1
    error(learner.post('action', stale), 409, 'stale_revision')
    error(learner.post('action', held), 409, 'stale_revision')
    assert learner.state() == current


def test_two_cookies_on_two_lessons_stay_independent():
    first, second = Learner(), Learner()
    first.start(FRACTIONS)
    second.start(MELTING)
    first.act('continue')
    second.act('continue')
    second.act('hint')
    first.act('answer', choice='b')
    second.act('hint')
    first.act('continue')
    second.act('answer', choice='b')
    first.act('answer', choice='a')
    second.act('continue')
    first.act('continue')
    second.act('answer', choice=wrong_choice(MELTING, M_TRANSFER))
    second.act('continue')
    second.act('answer', value='٥٠')
    finish_after_feedback(second)
    error(first.post('action', {**second.command('continue'), 'revision': second.view['revision']}),
          409, 'stale_revision')
    assert first.view['summary'] == {'first': {'correct': True, 'assisted': False},
                                     'practice': {'correct': False, 'assisted': False},
                                     'note': lessons.get(FRACTIONS).summary_note,
                                     'support': {'first': 'after_explanation', 'practice': 'after_explanation'}}
    assert second.view['summary'] == {'first': {'correct': False, 'assisted': True},
                                      'transfer': {'correct': False, 'assisted': False},
                                      'practice': {'correct': True, 'assisted': False},
                                      'reason': {'correct': True, 'assisted': False},
                                      'note': lessons.get(MELTING).summary_note,
                                      'support': {'first': 'hint', 'transfer': 'fresh_unassisted',
                                                  'practice': 'after_explanation', 'reason': 'after_explanation'}}
    assert first.state()['lesson']['id'] == FRACTIONS and second.state()['lesson']['id'] == MELTING


@pytest.mark.parametrize('extra', [FRACTIONS, MELTING])
def test_twenty_first_session_is_refused_for_either_lesson(extra):
    for index in range(service._SESSION_LIMIT):
        Learner().start((FRACTIONS, MELTING)[index % 2])
    learner = Learner()
    error(learner.post('start', {'lesson_id': extra}), 429, 'session_limit')
    assert len(service._sessions) == service._SESSION_LIMIT


# --- replay ---

def test_replay_binds_the_value():
    learner = melting_numeric(Learner())
    answer = learner.act('answer', value='50')
    view = learner.view
    assert learner.post('action', answer).json() == view
    for changed in ('٥٠', '51', ' 50'):
        error(learner.post('action', {**answer, 'value': changed}), 409, 'conflicting_command')
    error(learner.post('action', {key: answer[key] for key in ('revision', 'command_id', 'action')} | {'choice': 'a'}),
          409, 'conflicting_command')
    assert learner.state() == view


# --- full walks: summaries and no leaks ---

def _leak_markers(lesson, revealed_hints, chosen_feedback):
    """Strings that must never appear: rubric keys, every hint not yet shown and feedback not chosen."""
    markers = ['rubric', 'correct_option', 'expected', 'tolerance', 'grader', 'reviewer_ref', 'config', 'event_id',
               'tenant_id', 'evidence']
    for index, entry in enumerate(lesson.items):
        markers += [hint for position, hint in enumerate(entry.hints) if position >= revealed_hints[index]]
        markers += [text for key, text in entry.feedback.items() if key != chosen_feedback[index]]
    return markers


def _choice_by_kind(index, choice_kind):
    """Melting choice answer at an item index by kind: the rubric's correct option or the first wrong one."""
    return correct_choice(MELTING, index) if choice_kind == 'right' else wrong_choice(MELTING, index)


_KIND_INDEX = {'right': M_REASON, 'wrong': M_REASON, 't-right': M_TRANSFER, 't-wrong': M_TRANSFER}


def _resolve(kind):
    return _choice_by_kind(_KIND_INDEX[kind], kind.removeprefix('t-'))


AE, FU, HI = 'after_explanation', 'fresh_unassisted', 'hint'
WALKS = [  # lesson, hints, answers per item, feedback keys per item, assisted, correct and support per item
    (FRACTIONS, 0, ({'choice': 'b'}, {'choice': 'c'}), ('b', 'c'), (False, False), (True, True), (AE, AE)),
    (FRACTIONS, 1, ({'choice': 'a'}, {'choice': 'b'}), ('a', 'b'), (True, False), (False, False), (HI, AE)),
    (MELTING, 0, ({'choice': 'a'}, 't-right', {'value': '50'}, 'right'), ('a', 't-right', 'correct', 'right'),
     (False, False, False, False), (True, True, True, True), (AE, FU, AE, AE)),
    (MELTING, 2, ({'choice': 'c'}, 't-wrong', {'value': 'خمسين'}, 'wrong'), ('c', 't-wrong', 'unparseable', 'wrong'),
     (True, False, False, False), (False, False, False, False), (HI, FU, AE, AE)),
    (MELTING, 1, ({'choice': 'b'}, 't-right', {'value': '49'}, 'right'), ('b', 't-right', 'incorrect', 'right'),
     (True, False, False, False), (False, True, False, True), (HI, FU, AE, AE)),
    (MELTING, 0, ({'choice': 'a'}, 't-wrong', {'value': '50'}, 'wrong'), ('a', 't-wrong', 'correct', 'wrong'),
     (False, False, False, False), (True, False, True, False), (AE, FU, AE, AE)),
]


@pytest.mark.parametrize(('lesson_id', 'hints', 'answers', 'keys', 'assisted', 'correct', 'supports'), WALKS)
def test_full_walk_summary_and_no_leaks(lesson_id, hints, answers, keys, assisted, correct, supports):
    lesson = lessons.get(lesson_id)
    assert len(answers) == len(lesson.items)
    answers = [{'choice': _resolve(answer)} if type(answer) is str else answer for answer in answers]
    keys = [_resolve(key) if key in _KIND_INDEX else key for key in keys]
    learner = Learner()
    learner.get('lessons')
    learner.start(lesson_id)
    assert learner.get('source').status_code == 200
    learner.act('continue')
    for _ in range(hints):
        learner.act('hint')
    for index, (entry, answer, key) in enumerate(zip(lesson.items, answers, keys)):
        assert learner.view['question']['phase'] == entry.phase
        learner.act('answer', **answer)
        assert learner.view['feedback']['text'] == entry.feedback[key]
        assert learner.view['feedback']['answer_kind'] == entry.answer_kind
        assert learner.view['feedback']['has_next'] is (index + 1 < len(lesson.items))
        assert learner.view['source_available'] is (index == 0)
        learner.state()
        learner.act('continue')
        if index + 1 < len(lesson.items):
            error(learner.get('source'), 403, 'source_denied')
    summary = learner.view['summary']
    rows = summary_rows(lesson_id)
    assert summary == {**{row: {'correct': correct[index], 'assisted': assisted[index]}
                          for index, row in enumerate(rows)}, 'note': lesson.summary_note,
                       'support': dict(zip(rows, supports))}
    assert list(summary) == [*rows, 'note', 'support'] and list(summary['support']) == rows
    assert learner.get('source').status_code == 200
    markers = _leak_markers(lesson, (hints,) + (0,) * (len(lesson.items) - 1), keys)
    markers += [entry.rubric['config']['correct_option'] for entry in lesson.items if entry.answer_kind == 'choice']
    markers += ['choice.']
    for body in learner.bodies:
        for marker in markers:
            assert marker not in body, marker


def test_fractions_summary_has_exactly_first_practice_and_note():
    learner = Learner()
    learner.start(FRACTIONS)
    learner.act('continue')
    learner.act('answer', choice='b')
    learner.act('continue')
    assert learner.view['question']['phase'] == 'practice'
    learner.act('answer', choice='c')
    learner.act('continue')
    assert learner.view['stage'] == 'summary'
    assert list(learner.view['summary']) == ['first', 'practice', 'note', 'support']
    assert list(learner.view['summary']['support']) == ['first', 'practice']
    assert 'reason' not in learner.bodies[-1] and 'transfer' not in learner.bodies[-1]


def test_melting_journey_has_four_items_and_an_honest_reason_row():
    lesson = lessons.get(MELTING)
    assert [entry.phase for entry in lesson.items] == ['guided', 'transfer', 'practice', 'reason']
    assert [entry.answer_kind for entry in lesson.items] == ['choice', 'choice', 'numeric', 'choice']
    assert correct_choice(MELTING, M_REASON) != 'a' and correct_choice(MELTING, M_TRANSFER) != 'a'
    learner = Learner()
    learner.start(MELTING)
    learner.act('continue')
    learner.act('hint')
    learner.act('answer', choice=correct_choice(MELTING, 0))
    learner.act('continue')
    learner.act('answer', choice=correct_choice(MELTING, M_TRANSFER))
    learner.act('continue')
    learner.act('answer', value='٥٠')
    learner.act('continue')
    reason = lesson.items[M_REASON]
    question = learner.view['question']
    assert learner.view['title'] == reason.title and question['prompt'] == reason.item['prompt']
    assert question['choices'] == [{'id': option['id'].removeprefix('choice.'), 'label': option['text']}
                                   for option in reason.item['options']]
    assert question['hint_limit'] == 0 and not question['hint_allowed'] and not learner.view['source_available']
    error(learner.get('source'), 403, 'source_denied')
    choice = wrong_choice(MELTING, M_REASON)
    learner.act('answer', choice=choice)
    label = next(option['text'] for option in reason.item['options'] if option['id'] == f'choice.{choice}')
    assert learner.view['feedback'] == {'correct': False, 'text': reason.feedback[choice],
                                        'chosen_label': label, 'answer_kind': 'choice', 'has_next': False}
    error(learner.get('source'), 403, 'source_denied')
    for action, fields in (('answer', {'choice': choice}), ('hint', {})):
        before = learner.state()
        error(learner.post('action', learner.command(action, **fields)), 409, 'invalid_action')
        assert learner.state() == before
    learner.act('continue')
    assert learner.view['summary'] == {'first': {'correct': True, 'assisted': True},
                                       'transfer': {'correct': True, 'assisted': False},
                                       'practice': {'correct': True, 'assisted': False},
                                       'reason': {'correct': False, 'assisted': False},
                                       'note': lesson.summary_note,
                                       'support': {'first': 'hint', 'transfer': 'fresh_unassisted',
                                                   'practice': 'after_explanation', 'reason': 'after_explanation'}}
    before = learner.state()
    error(learner.post('action', learner.command('continue')), 409, 'invalid_action')
    assert learner.state() == before


def test_reason_item_correct_answer_is_graded_independently():
    learner = melting_reason(Learner())
    learner.act('answer', choice=correct_choice(MELTING, M_REASON))
    assert learner.view['feedback']['correct'] is True
    assert learner.view['feedback']['text'] == lessons.get(MELTING).items[M_REASON].feedback[correct_choice(MELTING, M_REASON)]
    learner.act('continue')
    assert learner.view['summary']['reason'] == {'correct': True, 'assisted': False}


def test_replay_of_the_reason_answer():
    learner = melting_reason(Learner())
    answer = learner.act('answer', choice=correct_choice(MELTING, M_REASON))
    view = learner.view
    assert learner.post('action', answer).json() == view
    error(learner.post('action', {**answer, 'choice': wrong_choice(MELTING, M_REASON)}), 409, 'conflicting_command')
    error(learner.post('action', {key: answer[key] for key in ('revision', 'command_id', 'action')} | {'value': '50'}),
          409, 'conflicting_command')
    assert learner.state() == view
    learner.act('continue')
    summary = learner.view
    assert learner.post('action', answer).json() == summary  # a replay returns the current view
    assert learner.state() == summary


def test_switching_lessons_on_the_reason_item_replaces_the_session():
    learner = melting_reason(Learner())
    held = learner.command('answer', choice=correct_choice(MELTING, M_REASON))
    learner.start(FRACTIONS)
    current = learner.view
    assert current['lesson']['id'] == FRACTIONS and current['stage'] == 'explanation' and len(service._sessions) == 1
    error(learner.post('action', held), 409, 'stale_revision')
    assert learner.state() == current
    learner.start(MELTING)
    assert learner.view['stage'] == 'explanation' and len(service._sessions) == 1
    error(learner.post('action', held), 409, 'stale_revision')


def test_reason_item_does_not_leak_before_it_starts():
    reason = lessons.get(MELTING).items[M_REASON]
    learner = melting_numeric(Learner())
    learner.act('answer', value='50')
    hidden = [reason.item['prompt'], *(option['text'] for option in reason.item['options']), *reason.feedback.values()]
    for body in learner.bodies:
        for text in hidden:
            assert text not in body


def test_action_cap_refuses_without_change(monkeypatch):
    monkeypatch.setattr(service, 'MAX_ACTIONS', 2)
    learner = Learner()
    learner.start(FRACTIONS)
    learner.act('continue')
    learner.act('hint')
    before = learner.state()
    error(learner.post('action', learner.command('answer', choice='b')), 429, 'action_limit')
    assert learner.state() == before


def test_action_cap_is_enforced_on_the_reason_item(monkeypatch):
    learner = melting_reason(Learner())
    used = len(service._sessions[learner.client.cookies['alpha_session'].value].receipts)
    monkeypatch.setattr(service, 'MAX_ACTIONS', used)
    before = learner.state()
    error(learner.post('action', learner.command('answer', choice=correct_choice(MELTING, M_REASON))), 429, 'action_limit')
    assert learner.state() == before


@pytest.mark.parametrize(('lesson_id', 'answers', 'expected'), [
    (FRACTIONS, ({'choice': 'b'}, {'choice': 'c'}), [True, False]),
    (MELTING, ({'choice': 'a'}, {'choice': 'a'}, {'value': '50'}, {'choice': 'b'}), [True, True, True, False]),
])
def test_feedback_has_next_marks_whether_another_item_follows(lesson_id, answers, expected):
    learner = Learner()
    learner.start(lesson_id)
    learner.act('continue')
    seen = []
    for answer in answers:
        learner.act('answer', **answer)
        seen.append(learner.view['feedback']['has_next'])
        assert learner.state()['feedback']['has_next'] is seen[-1]
        learner.act('continue')
    assert seen == expected and learner.view['stage'] == 'summary'


def test_summary_refuses_when_the_ledger_count_disagrees(monkeypatch):
    """AUTH-057 review S1: the summary needs events == items in the projection; otherwise 503 with no change."""
    learner = Learner()
    learner.start(FRACTIONS)
    learner.act('continue')
    learner.act('answer', choice='b')
    learner.act('continue')
    learner.act('answer', choice='c')
    before = learner.state()
    original = service.project_objective_mastery
    monkeypatch.setattr(service, 'project_objective_mastery', lambda *args, **kwargs: replace(
        original(*args, **kwargs), applied_event_count=1))
    error(learner.post('action', learner.command('continue')), 503, 'service_unavailable')
    monkeypatch.setattr(service, 'project_objective_mastery', original)
    assert learner.state() == before


def test_item_cursor_past_the_lesson_is_refused():
    """AUTH-057 review S1: a graded-event count at or past the item count never indexes past the lesson."""
    learner = melting_reason(Learner())
    cookie = learner.client.cookies['alpha_session'].value
    session = service._sessions[cookie]
    truncated = replace(session.lesson, items=session.lesson.items[:M_REASON])
    with pytest.raises(service.AlphaError) as refused:
        service._current_item(truncated, session.core)
    assert (refused.value.code, refused.value.status) == ('service_unavailable', 503)
    service._sessions[cookie] = replace(session, lesson=truncated)
    error(learner.get('state'), 503, 'service_unavailable')


# --- AUTH-058: transfer item, alpha evidence record and support labels ---

def _cookie(learner):
    return learner.client.cookies['alpha_session'].value


def _stored(learner):
    return service._sessions[_cookie(learner)]


def _numeric_answer(entry, right):
    return entry.rubric['config']['expected'] if right else '0'


def walk(learner, lesson_id, hints=0, right=True, start=True):
    """Answer every item of a lesson (all right or all wrong) and stop on the summary."""
    lesson = lessons.get(lesson_id)
    if start:
        learner.start(lesson_id)
    learner.act('continue')
    for _ in range(hints):
        learner.act('hint')
    for index, entry in enumerate(lesson.items):
        assert learner.view['question']['phase'] == entry.phase
        if entry.answer_kind == 'numeric':
            learner.act('answer', value=_numeric_answer(entry, right))
        else:
            pick = correct_choice(lesson_id, index) if right else wrong_choice(lesson_id, index)
            learner.act('answer', choice=pick)
        learner.act('continue')
    assert learner.view['stage'] == 'summary'
    return learner


def test_support_rule_exhaustive_table():
    """Every input combination of the pure support() rule (contract §4)."""
    from itertools import product
    seen = {}
    for novelty, hints, revealed, reveals_item, answered in product(
            ('new_situation', 'taught_situation'), (0, 1, 2), (False, True), (False, True), (False, True)):
        result = service.support(novelty, hints, revealed, reveals_item, answered)
        if hints > 0:
            expected = 'hint'
        elif (novelty, revealed, reveals_item, answered) == ('new_situation', False, False, False):
            expected = 'fresh_unassisted'
        else:
            expected = 'after_explanation'
        assert result == expected, (novelty, hints, revealed, reveals_item, answered)
        seen[result] = seen.get(result, 0) + 1
    assert seen == {'hint': 32, 'fresh_unassisted': 1, 'after_explanation': 15}


@pytest.mark.parametrize('right', [True, False])
@pytest.mark.parametrize('hinted', [False, True])
@pytest.mark.parametrize('lesson_id', list(lessons.LESSONS))
def test_no_item_other_than_the_transfer_is_ever_fresh(lesson_id, hinted, right):
    lesson = lessons.get(lesson_id)
    learner = walk(Learner(), lesson_id, hints=len(lesson.items[0].hints) if hinted else 0, right=right)
    evidence = _stored(learner).evidence
    assert len(evidence) == len(lesson.items) == len(_stored(learner).core.emitted_events)
    for position, (record, entry) in enumerate(zip(evidence, lesson.items)):
        assert (record.position, record.phase) == (position, entry.phase)
        assert (record.item_id, record.item_version) == (entry.item['id'], entry.item['version'])
        assert record.prior_teaching is True and record.answer_revealed is False
        assert record.prior_feedback_seen is (position >= 1)
        assert record.answered_before_in_this_browser_session is False
        if entry.phase == 'transfer':
            assert position == 1 and record.novelty == 'new_situation'
            assert record.prior_feedback_reveals_item_answer is False and record.source_available_at_submit is False
            assert record.support == 'fresh_unassisted'
        else:
            assert record.novelty == 'taught_situation' and record.support != 'fresh_unassisted'
            assert record.prior_feedback_reveals_item_answer is (position >= 1)
    assert evidence[0].support == ('hint' if hinted else 'after_explanation')


def test_restarting_the_same_lesson_makes_the_transfer_after_explanation():
    learner = walk(Learner(), MELTING)
    assert learner.view['summary']['support']['transfer'] == 'fresh_unassisted'
    walk(learner, MELTING)
    assert learner.view['summary']['support'] == {'first': 'after_explanation', 'transfer': 'after_explanation',
                                                  'practice': 'after_explanation', 'reason': 'after_explanation'}
    assert all(record.answered_before_in_this_browser_session for record in _stored(learner).evidence)


def test_answered_items_survive_a_lesson_switch_but_records_do_not():
    learner = melting_numeric(Learner())   # guided and transfer answered
    learner.start(FRACTIONS)
    session = _stored(learner)
    assert session.evidence == () and session.pending_hints == 0
    melting = lessons.get(MELTING)
    assert {(entry.item['id'], entry.item['version']) for entry in melting.items[:2]} <= session.answered_before
    walk(learner, FRACTIONS, start=False)
    walk(learner, MELTING)
    assert learner.view['summary']['support']['transfer'] == 'after_explanation'


def test_an_unanswered_transfer_does_not_count_as_answered_before():
    learner = melting_transfer(Learner())
    learner.start(MELTING)
    walk(learner, MELTING, start=False)
    assert learner.view['summary']['support']['transfer'] == 'fresh_unassisted'


def test_reset_loses_the_answered_set_stated_residual_gap():
    """Contract §4 residual gap: after reset the server cannot know; nothing is persisted."""
    learner = walk(Learner(), MELTING)
    response = learner.post('reset', {})
    assert response.status_code == 200 and response.json() == {'reset': True}
    assert not service._sessions
    walk(learner, MELTING)
    assert learner.view['summary']['support']['transfer'] == 'fresh_unassisted'


def test_transfer_hides_the_card_refuses_hints_and_keeps_a_wrong_answer_fresh():
    learner = melting_transfer(Learner())
    question = learner.view['question']
    assert question['hint_limit'] == 0 and not question['hint_allowed'] and question['hints'] == []
    assert learner.view['source_available'] is False
    error(learner.get('source'), 403, 'source_denied')
    before = learner.state()
    error(learner.post('action', learner.command('hint')), 409, 'invalid_action')
    assert learner.state() == before and _stored(learner).pending_hints == 0
    choice = wrong_choice(MELTING, M_TRANSFER)
    learner.act('answer', choice=choice)
    transfer = lessons.get(MELTING).items[M_TRANSFER]
    label = next(option['text'] for option in transfer.item['options'] if option['id'] == f'choice.{choice}')
    assert learner.view['feedback'] == {'correct': False, 'text': transfer.feedback[choice], 'chosen_label': label,
                                        'answer_kind': 'choice', 'has_next': True}
    assert learner.view['source_available'] is False
    error(learner.get('source'), 403, 'source_denied')
    record = _stored(learner).evidence[-1]
    assert (record.phase, record.correct, record.support) == ('transfer', False, 'fresh_unassisted')


def test_transfer_does_not_leak_before_it_starts():
    transfer = lessons.get(MELTING).items[M_TRANSFER]
    learner = Learner()
    learner.get('lessons')
    learner.start(MELTING)
    learner.get('source')
    learner.act('continue')
    learner.act('hint')
    learner.act('hint')
    learner.act('answer', choice=correct_choice(MELTING, 0))
    learner.state()
    hidden = [transfer.item['prompt'], *(option['text'] for option in transfer.item['options']),
              *transfer.feedback.values()]
    for body in learner.bodies:
        for text in hidden:
            assert text not in body
    learner.act('continue')
    assert learner.view['question']['prompt'] == transfer.item['prompt']
    assert not any(text in learner.bodies[-1] for text in transfer.feedback.values())


def test_one_record_per_graded_answer_and_none_on_replay():
    learner = Learner()
    learner.start(MELTING)
    learner.act('continue')
    learner.act('hint')
    assert _stored(learner).evidence == () and _stored(learner).pending_hints == 1
    learner.act('answer', choice=correct_choice(MELTING, 0))
    assert len(_stored(learner).evidence) == 1 and _stored(learner).pending_hints == 0
    learner.act('continue')
    answer = learner.act('answer', choice=correct_choice(MELTING, M_TRANSFER))
    view, stored = learner.view, _stored(learner)
    assert len(stored.evidence) == 2
    assert learner.post('action', answer).json() == view
    error(learner.post('action', {**answer, 'choice': wrong_choice(MELTING, M_TRANSFER)}), 409,
          'conflicting_command')
    assert _stored(learner).evidence == stored.evidence and learner.state() == view


def test_stale_revision_and_action_cap_on_the_transfer(monkeypatch):
    learner = melting_transfer(Learner())
    before = learner.state()
    held = learner.command('answer', choice=correct_choice(MELTING, M_TRANSFER), revision=before['revision'] - 1)
    error(learner.post('action', held), 409, 'stale_revision')
    assert learner.state() == before and len(_stored(learner).evidence) == 1
    monkeypatch.setattr(service, 'MAX_ACTIONS', len(_stored(learner).receipts))
    error(learner.post('action', learner.command('answer', choice=correct_choice(MELTING, M_TRANSFER))),
          429, 'action_limit')
    assert learner.state() == before and len(_stored(learner).evidence) == 1


SUMMARY_FORBIDDEN = ('status', 'independent', 'evidence_class', 'review_due', 'evidence', 'uncertainty',
                     'mastery', 'developing', 'exposed', 'ambiguous')


@pytest.mark.parametrize('lesson_id', list(lessons.LESSONS))
def test_summary_has_exactly_the_specified_keys_and_no_projection_fields(lesson_id):
    from dataclasses import fields
    from modules.learning.ledger import ConceptProjection
    learner = walk(Learner(), lesson_id)
    summary = learner.view['summary']
    rows = summary_rows(lesson_id)
    expected_rows = {FRACTIONS: ['first', 'practice'], MELTING: ['first', 'transfer', 'practice', 'reason']}
    assert rows == expected_rows[lesson_id]
    assert list(summary) == [*rows, 'note', 'support'] and list(summary['support']) == rows
    assert all(list(summary[row]) == ['correct', 'assisted'] for row in rows)
    text = json.dumps(summary, ensure_ascii=False)
    for marker in SUMMARY_FORBIDDEN:
        assert marker not in text, marker
    for name in (field.name for field in fields(ConceptProjection)):
        assert f'"{name}"' not in learner.bodies[-1], name


def _flip_core_class(monkeypatch, mapping):
    """Make the core report a misleading evidence_class on every new attempt event."""
    original = service.step_session

    def flipped(session, command, **kwargs):
        result = original(session, command, **kwargs)
        if result.emitted_event is None:
            return result
        event = replace(result.emitted_event, evidence_class=mapping[result.emitted_event.evidence_class])
        core = replace(result.session, emitted_events=(*result.session.emitted_events[:-1], event))
        return replace(result, session=core, emitted_event=event)

    monkeypatch.setattr(service, 'step_session', flipped)


@pytest.mark.parametrize('lesson_id', list(lessons.LESSONS))
@pytest.mark.parametrize('hinted', [False, True])
def test_summary_never_reads_the_core_evidence_class(monkeypatch, lesson_id, hinted):
    """Every unhinted attempt is relabelled 'assisted' by the core; the summary must not change.

    The reverse flip (a hinted attempt labelled 'independent') is refused by the ledger's own event validation,
    so it fails closed; see the next test."""
    hints = len(lessons.get(lesson_id).items[0].hints) if hinted else 0
    honest = walk(Learner(), lesson_id, hints=hints).view['summary']
    _flip_core_class(monkeypatch, {'independent': 'assisted', 'assisted': 'assisted'})
    learner = walk(Learner(), lesson_id, hints=hints)
    assert {event.evidence_class for event in _stored(learner).core.emitted_events} == {'assisted'}
    assert learner.view['summary'] == honest
    assert not all(row['assisted'] for row in honest.values() if type(row) is dict and 'assisted' in row)


def test_core_labelling_a_hinted_attempt_independent_fails_closed(monkeypatch):
    _flip_core_class(monkeypatch, {'independent': 'independent', 'assisted': 'independent'})
    learner = _at_last_feedback_hinted(MELTING)
    before = learner.state()
    error(learner.post('action', learner.command('continue')), 503, 'service_unavailable')
    assert learner.state() == before


def _at_last_feedback_hinted(lesson_id):
    lesson = lessons.get(lesson_id)
    learner = Learner()
    learner.start(lesson_id)
    learner.act('continue')
    learner.act('hint')
    for index, entry in enumerate(lesson.items):
        if entry.answer_kind == 'numeric':
            learner.act('answer', value=_numeric_answer(entry, True))
        else:
            learner.act('answer', choice=correct_choice(lesson_id, index))
        if index + 1 < len(lesson.items):
            learner.act('continue')
    return learner


@pytest.mark.parametrize('misleading', ['exposed', 'ambiguous'])
def test_core_exposed_or_ambiguous_class_fails_closed_without_a_record(monkeypatch, misleading):
    learner = melting_transfer(Learner())
    before, stored = learner.state(), _stored(learner)
    _flip_core_class(monkeypatch, {'independent': misleading, 'assisted': misleading})
    error(learner.post('action', learner.command('answer', choice=correct_choice(MELTING, M_TRANSFER))),
          503, 'service_unavailable')
    assert learner.state() == before and _stored(learner).evidence == stored.evidence


@pytest.mark.parametrize('needs_review', [True, False])
def test_pending_review_grade_fails_closed_without_a_record(monkeypatch, needs_review):
    learner = melting_transfer(Learner())
    before, stored = learner.state(), _stored(learner)
    transfer = lessons.get(MELTING).items[M_TRANSFER]

    def pending(item, rubric, submission, **kwargs):
        return GradeDecision(outcome='pending_review', grader_id='choice.v1', item_id=item['id'],
                             item_version=item['version'], rubric_id=rubric['id'], rubric_version=rubric['version'],
                             needs_human_review=needs_review, reason_code='test_pending_review')

    monkeypatch.setattr(state_machine, 'grade_submission', pending)
    error(learner.post('action', learner.command('answer', choice=correct_choice(MELTING, M_TRANSFER))),
          503, 'service_unavailable')
    assert learner.state() == before
    assert _stored(learner).evidence == stored.evidence and len(stored.evidence) == 1
    assert transfer.item['id'] not in {record.item_id for record in _stored(learner).evidence}


def test_pending_hints_disagreeing_with_the_event_fails_closed():
    for bad in (1, -1):
        learner = melting_transfer(Learner())
        before = learner.state()
        service._sessions[_cookie(learner)] = replace(_stored(learner), pending_hints=bad)
        error(learner.post('action', learner.command('answer', choice=correct_choice(MELTING, M_TRANSFER))),
              503, 'service_unavailable')
        assert learner.state() == before and len(_stored(learner).evidence) == 1
    learner = Learner()   # a hinted item whose service count is lost
    learner.start(MELTING)
    learner.act('continue')
    learner.act('hint')
    service._sessions[_cookie(learner)] = replace(_stored(learner), pending_hints=0)
    error(learner.post('action', learner.command('answer', choice=correct_choice(MELTING, 0))),
          503, 'service_unavailable')
    assert _stored(learner).evidence == ()


def _at_last_feedback(lesson_id):
    """Answer every item, stop on the last feedback, before the summary."""
    lesson = lessons.get(lesson_id)
    learner = Learner()
    learner.start(lesson_id)
    learner.act('continue')
    for index, entry in enumerate(lesson.items):
        if entry.answer_kind == 'numeric':
            learner.act('answer', value=_numeric_answer(entry, True))
        else:
            learner.act('answer', choice=correct_choice(lesson_id, index))
        if index + 1 < len(lesson.items):
            learner.act('continue')
    assert learner.view['stage'] == 'feedback' and not learner.view['feedback']['has_next']
    return learner


def _tamper(evidence):
    first, second = evidence[0], evidence[1]
    return {
        'shorter': evidence[:-1],
        'longer': (*evidence, evidence[-1]),
        'item_id': (replace(first, item_id=second.item_id), *evidence[1:]),
        'item_version': (replace(first, item_version=first.item_version + 1), *evidence[1:]),
        'hints_used': (replace(first, hints_used=first.hints_used + 1), *evidence[1:]),
        'correct': (replace(first, correct=not first.correct), *evidence[1:]),
        'answer_revealed': (replace(first, answer_revealed=True), *evidence[1:]),
        'position': (replace(first, position=1), *evidence[1:]),
        'phase': (replace(first, phase='practice'), *evidence[1:]),
        'support': (replace(first, support='independent'), *evidence[1:]),
        'fresh_with_source': (replace(first, support='fresh_unassisted', source_available_at_submit=True),
                              *evidence[1:]),
        'swapped': (second, first, *evidence[2:]),
    }


@pytest.mark.parametrize('lesson_id', list(lessons.LESSONS))
@pytest.mark.parametrize('mutation', ['shorter', 'longer', 'item_id', 'item_version', 'hints_used', 'correct',
                                      'answer_revealed', 'position', 'phase', 'support', 'fresh_with_source',
                                      'swapped'])
def test_summary_guard_fails_closed_when_records_disagree(lesson_id, mutation):
    learner = _at_last_feedback(lesson_id)
    before, stored = learner.state(), _stored(learner)
    service._sessions[_cookie(learner)] = replace(stored, evidence=_tamper(stored.evidence)[mutation])
    error(learner.post('action', learner.command('continue')), 503, 'service_unavailable')
    assert learner.state() == before
    service._sessions[_cookie(learner)] = stored
    learner.act('continue')
    assert learner.view['stage'] == 'summary'


def test_summary_guard_refuses_an_unsupported_item_total():
    """Events, records and projection all agree at one item; only the (2, 3, 4) total check can refuse."""
    learner = Learner()
    learner.start(FRACTIONS)
    learner.act('continue')
    learner.act('answer', choice=correct_choice(FRACTIONS, 0))
    stored = _stored(learner)
    service._sessions[_cookie(learner)] = replace(stored, lesson=replace(stored.lesson, items=stored.lesson.items[:1]))
    before = learner.state()
    error(learner.post('action', learner.command('continue')), 503, 'service_unavailable')
    assert learner.state() == before


def test_fresh_answer_with_the_card_available_fails_closed_at_submit(monkeypatch):
    learner = melting_transfer(Learner())
    stored = _stored(learner)
    monkeypatch.setattr(service, '_source_allowed', lambda core: True)
    error(learner.post('action', learner.command('answer', choice=correct_choice(MELTING, M_TRANSFER))),
          503, 'service_unavailable')
    assert _stored(learner).evidence == stored.evidence and _stored(learner).core == stored.core


# --- AUTH-058 code review cycle 1: recomputed support, submit-time identity, totals from the registry ---

def test_item_totals_come_from_the_registry_shapes():
    assert service._ITEM_TOTALS == tuple(sorted({len(shape) for shape in lessons.PHASE_SHAPES})) == (2, 3, 4)


def _tampered_summary_refused(learner, position, **changes):
    before, stored = learner.state(), _stored(learner)
    evidence = list(stored.evidence)
    evidence[position] = replace(evidence[position], **changes)
    service._sessions[_cookie(learner)] = replace(stored, evidence=tuple(evidence))
    error(learner.post('action', learner.command('continue')), 503, 'service_unavailable')
    assert learner.state() == before
    service._sessions[_cookie(learner)] = stored
    learner.act('continue')
    assert learner.view['stage'] == 'summary'


@pytest.mark.parametrize(('position', 'changes'), [
    (M_PRACTICE, {'support': 'fresh_unassisted'}),                            # fresh on a taught item
    (M_REASON, {'support': 'fresh_unassisted'}),
    (M_TRANSFER, {'support': 'after_explanation'}),                           # transfer under-reported
    (0, {'novelty': 'new_situation'}),                                        # novelty flipped
    (M_TRANSFER, {'novelty': 'taught_situation'}),
    (M_PRACTICE, {'prior_feedback_reveals_item_answer': False}),              # reveal flag flipped
    (M_TRANSFER, {'prior_feedback_reveals_item_answer': True}),
    (M_TRANSFER, {'answered_before_in_this_browser_session': True}),          # support no longer recomputes
], ids=['fresh-practice', 'fresh-reason', 'transfer-demoted', 'novelty-guided', 'novelty-transfer',
        'reveals-practice', 'reveals-transfer', 'answered-before'])
def test_summary_recomputes_support_and_context_from_the_lesson(position, changes):
    _tampered_summary_refused(_at_last_feedback(MELTING), position, **changes)


def test_summary_refuses_after_explanation_on_a_hinted_record():
    learner = _at_last_feedback_hinted(MELTING)
    assert _stored(learner).evidence[0].hints_used == 1 and _stored(learner).evidence[0].support == 'hint'
    _tampered_summary_refused(learner, 0, support='after_explanation')


def test_decision_for_another_item_fails_closed_at_submit(monkeypatch):
    """The grader names a different item than the one being answered: 503, nothing stored."""
    learner = melting_transfer(Learner())
    before, stored = learner.state(), _stored(learner)
    other = lessons.get(MELTING).items[M_REASON].item
    original = state_machine.grade_submission

    def misnamed(item, rubric, submission, **kwargs):
        return replace(original(item, rubric, submission, **kwargs), item_id=other['id'])

    monkeypatch.setattr(state_machine, 'grade_submission', misnamed)
    error(learner.post('action', learner.command('answer', choice=correct_choice(MELTING, M_TRANSFER))),
          503, 'service_unavailable')
    assert learner.state() == before and _stored(learner).evidence == stored.evidence
    assert _stored(learner).core == stored.core


def _wrap_submit(monkeypatch, change):
    original = service.step_session

    def wrapped(session, command, **kwargs):
        result = original(session, command, **kwargs)
        return result if result.grade_decision is None else change(result)

    monkeypatch.setattr(service, 'step_session', wrapped)


def test_event_disagreeing_with_its_decision_fails_closed_at_submit(monkeypatch):
    """The event still names the answered item; only the returned decision names another one."""
    learner = melting_transfer(Learner())
    before, stored = learner.state(), _stored(learner)
    reason_id = lessons.get(MELTING).items[M_REASON].item['id']
    _wrap_submit(monkeypatch, lambda result: replace(
        result, grade_decision=replace(result.grade_decision, item_id=reason_id)))
    error(learner.post('action', learner.command('answer', choice=correct_choice(MELTING, M_TRANSFER))),
          503, 'service_unavailable')
    assert learner.state() == before and _stored(learner).evidence == stored.evidence


def test_pending_review_outcome_alone_fails_closed_at_submit(monkeypatch):
    """Isolates the service's own pending_review check: the decision says pending_review without needing human
    review, while the core session, event and class look like an ordinary graded answer."""
    learner = melting_transfer(Learner())
    before, stored = learner.state(), _stored(learner)
    _wrap_submit(monkeypatch, lambda result: replace(
        result, grade_decision=replace(result.grade_decision, outcome='pending_review', needs_human_review=False)))
    error(learner.post('action', learner.command('answer', choice=correct_choice(MELTING, M_TRANSFER))),
          503, 'service_unavailable')
    assert learner.state() == before and _stored(learner).evidence == stored.evidence


# --- Alpha cleanup (2026-12-08): navigation vs. explicit reset and reload consistency ---

@pytest.mark.parametrize('body', [
    {}, {'screen': 'explanation'}, {'screen': 'summary'}, {'screen': 'picker', 'lesson_id': MELTING},
    {'screen': 'picker', 'lesson_id': None}, {'screen': 'intro'}, {'screen': 'intro', 'lesson_id': 'unknown'},
    {'screen': 'intro', 'lesson_id': 7}, {'screen': 'intro', 'lesson_id': MELTING, 'extra': 1},
    {'screen': 123},
])
def test_navigate_rejects_invalid_payloads(body):
    learner = Learner()
    error(learner.post('navigate', body), 400, 'invalid_request')
    assert not service._sessions


def test_navigate_method_not_allowed():
    learner = Learner()
    error(learner.get('navigate'), 405, 'invalid_method')


def test_navigate_picker_without_session_creates_no_session():
    learner = Learner()
    response = learner.post('navigate', {'screen': 'picker'})
    assert response.status_code == 200
    assert response.json() == {'stage': 'picker', 'lesson': None}
    assert 'alpha_session' not in response.cookies
    assert not service._sessions
    error(learner.get('state'), 410, 'session_expired')


def test_navigate_intro_without_session_creates_nav_session_and_enforces_limit():
    learner = Learner()
    lesson = lessons.get(MELTING)
    response = learner.post('navigate', {'screen': 'intro', 'lesson_id': MELTING})
    assert response.status_code == 200
    expected = {'stage': 'intro', 'lesson': {'id': lesson.lesson_id, 'title': lesson.title,
                                              'subject': lesson.subject, 'art': lesson.art}}
    assert response.json() == expected
    assert response.cookies['alpha_session']['httponly'] is True
    assert learner.state() == expected
    error(learner.get('source'), 403, 'source_denied')
    error(learner.post('action', {'revision': 0, 'command_id': 'cmd-nav-1', 'action': 'continue'}),
          409, 'invalid_action')

    # Fill remaining session slots and verify session_limit on intro navigation without session.
    for i in range(service._SESSION_LIMIT - 1):
        other = Learner()
        r = other.post('navigate', {'screen': 'intro', 'lesson_id': FRACTIONS})
        assert r.status_code == 200, f'slot {i}: {r.content}'
    error(Learner().post('navigate', {'screen': 'intro', 'lesson_id': MELTING}), 429, 'session_limit')


def test_navigate_from_active_run_clears_run_and_preserves_answered_before():
    learner = walk(Learner(), MELTING)
    old_revision = learner.view['revision']

    # Navigate to picker: state() agrees, action/source refused.
    nav_picker = learner.post('navigate', {'screen': 'picker'})
    assert nav_picker.status_code == 200 and nav_picker.json() == {'stage': 'picker', 'lesson': None}
    assert learner.state() == {'stage': 'picker', 'lesson': None}
    error(learner.get('source'), 403, 'source_denied')
    error(learner.post('action', {'revision': old_revision, 'command_id': 'cmd-stale-nav', 'action': 'continue'}),
          409, 'invalid_action')

    # Navigate to intro: state() agrees.
    lesson = lessons.get(MELTING)
    nav_intro = learner.post('navigate', {'screen': 'intro', 'lesson_id': MELTING})
    expected_intro = {'stage': 'intro', 'lesson': {'id': lesson.lesson_id, 'title': lesson.title,
                                                    'subject': lesson.subject, 'art': lesson.art}}
    assert nav_intro.status_code == 200 and nav_intro.json() == expected_intro
    assert learner.state() == expected_intro

    # Start again: stale revision from before navigate is refused, and transfer is labelled after_explanation.
    learner.start(MELTING)
    error(learner.post('action', {'revision': old_revision, 'command_id': 'cmd-stale-after-nav', 'action': 'continue'}),
          409, 'stale_revision')
    walk(learner, MELTING, start=False)
    assert learner.view['summary']['support']['transfer'] == 'after_explanation'


def test_reset_after_navigate_wipes_answered_before_and_state_expires():
    learner = walk(Learner(), MELTING)
    assert learner.post('navigate', {'screen': 'intro', 'lesson_id': MELTING}).status_code == 200
    response = learner.post('reset', {})
    assert response.status_code == 200 and response.json() == {'reset': True}
    assert not service._sessions
    error(learner.get('state'), 410, 'session_expired')
    walk(learner, MELTING)
    assert learner.view['summary']['support']['transfer'] == 'fresh_unassisted'


def test_expiry_in_nav_state_wipes_answered_before_and_returns_410(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(service, 'monotonic', lambda: clock[0])
    learner = walk(Learner(), MELTING)
    assert learner.post('navigate', {'screen': 'picker'}).status_code == 200
    clock[0] += service._SESSION_TTL + 1.0
    error(learner.get('state'), 410, 'session_expired')
    assert not service._sessions
    walk(learner, MELTING)
    assert learner.view['summary']['support']['transfer'] == 'fresh_unassisted'
