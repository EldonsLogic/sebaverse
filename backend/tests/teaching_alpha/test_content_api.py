"""AUTH-056 HTTP tests: lesson picker, lesson-scoped sessions, numeric answers, hint limits and no leaks."""

from dataclasses import replace
from itertools import count
import json

from django.test import Client, override_settings
import pytest

from teaching_alpha import lessons, service


HOST = '127.0.0.1:5175'
ORIGIN = f'http://{HOST}'
FRACTIONS = 'fractions-same-denominator'
MELTING = 'melting-mass'
MAX_REPLY_BYTES = 16_384
_ids = count()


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


# --- mirror of web/src/teaching_alpha/api.ts validators (feedback adds answer_kind, see FEEDBACK_KEYS) ---

VIEW_KEYS = {'stage', 'revision', 'lesson', 'lesson_title', 'title', 'body', 'source_available', 'question',
             'feedback', 'summary'}
QUESTION_KEYS = {'phase', 'prompt', 'answer_kind', 'choices', 'input', 'hint_allowed', 'hint_limit', 'hints',
                 'hint_used'}
FEEDBACK_KEYS = {'correct', 'text', 'chosen_label', 'answer_kind'}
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
    stage, question, feedback, summary = view['stage'], view['question'], view['feedback'], view['summary']
    if stage == 'explanation':
        assert question is None and feedback is None and summary is None
    elif stage == 'question':
        assert feedback is None and summary is None and set(question) == QUESTION_KEYS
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
        assert feedback['answer_kind'] in ('choice', 'numeric')
    else:
        assert stage == 'summary' and question is None and feedback is None
        assert set(summary) == {'first', 'practice', 'note'} and _text(summary['note'])
        for attempt in (summary['first'], summary['practice']):
            assert set(attempt) == {'correct', 'assisted'}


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


def melting_numeric(learner):
    """Start melting and move to the numeric practice item with an unhinted correct guided answer."""
    learner.start(MELTING)
    learner.act('continue')
    learner.act('answer', choice='a')
    learner.act('continue')
    assert learner.view['question']['answer_kind'] == 'numeric'
    return learner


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
    entry = lessons.get(MELTING).items[1]
    learner.act('answer', value=value)
    assert learner.view['stage'] == 'feedback'
    assert learner.view['feedback'] == {'correct': correct, 'text': entry.feedback[key],
                                        'chosen_label': value.strip(), 'answer_kind': 'numeric'}
    learner.act('continue')
    assert learner.view['summary']['practice'] == {'correct': correct, 'assisted': False}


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
    for prepare in (lambda learner: (learner.start(MELTING), learner.act('continue')), melting_numeric):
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
    before = learner.state()
    for choice in ('a', 'b', 'c'):
        error(learner.post('action', learner.command('answer', choice=choice)), 400, 'invalid_request')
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
    narrowed = replace(lesson, items=(replace(guided, item=two), lesson.items[1]))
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
    learner.act('answer', choice='b' if lesson_id == FRACTIONS else 'a')
    learner.act('continue')
    question = learner.view['question']
    assert question['phase'] == 'practice' and question['hint_limit'] == 0 and question['hints'] == []
    assert not question['hint_allowed'] and not question['hint_used']
    before = learner.state()
    error(learner.post('action', learner.command('hint')), 409, 'invalid_action')
    assert learner.state() == before
    error(learner.post('action', learner.command('hint')), 409, 'invalid_action')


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
    second.act('answer', value='٥٠')
    second.act('continue')
    error(first.post('action', {**second.command('continue'), 'revision': second.view['revision']}),
          409, 'stale_revision')
    assert first.view['summary'] == {'first': {'correct': True, 'assisted': False},
                                     'practice': {'correct': False, 'assisted': False},
                                     'note': lessons.get(FRACTIONS).summary_note}
    assert second.view['summary'] == {'first': {'correct': False, 'assisted': True},
                                      'practice': {'correct': True, 'assisted': False},
                                      'note': lessons.get(MELTING).summary_note}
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


WALKS = [  # lesson, hints, first answer, second answer, feedback keys, (assisted, assisted), (correct, correct)
    (FRACTIONS, 0, {'choice': 'b'}, {'choice': 'c'}, ('b', 'c'), (False, False), (True, True)),
    (FRACTIONS, 1, {'choice': 'a'}, {'choice': 'b'}, ('a', 'b'), (True, False), (False, False)),
    (MELTING, 0, {'choice': 'a'}, {'value': '50'}, ('a', 'correct'), (False, False), (True, True)),
    (MELTING, 2, {'choice': 'c'}, {'value': 'خمسين'}, ('c', 'unparseable'), (True, False), (False, False)),
    (MELTING, 1, {'choice': 'b'}, {'value': '49'}, ('b', 'incorrect'), (True, False), (False, False)),
]


@pytest.mark.parametrize(('lesson_id', 'hints', 'first', 'second', 'keys', 'assisted', 'correct'), WALKS)
def test_full_walk_summary_and_no_leaks(lesson_id, hints, first, second, keys, assisted, correct):
    lesson = lessons.get(lesson_id)
    learner = Learner()
    learner.get('lessons')
    learner.start(lesson_id)
    assert learner.get('source').status_code == 200
    learner.act('continue')
    for _ in range(hints):
        learner.act('hint')
    learner.act('answer', **first)
    assert learner.view['feedback']['text'] == lesson.items[0].feedback[keys[0]]
    assert learner.view['feedback']['answer_kind'] == lesson.items[0].answer_kind
    learner.state()
    learner.act('continue')
    error(learner.get('source'), 403, 'source_denied')
    learner.act('answer', **second)
    assert learner.view['feedback']['text'] == lesson.items[1].feedback[keys[1]]
    learner.act('continue')
    summary = learner.view['summary']
    assert summary == {'first': {'correct': correct[0], 'assisted': assisted[0]},
                       'practice': {'correct': correct[1], 'assisted': assisted[1]},
                       'note': lesson.summary_note}
    assert learner.get('source').status_code == 200
    markers = _leak_markers(lesson, (hints, 0), keys)
    for body in learner.bodies:
        for marker in markers:
            assert marker not in body, marker


def test_action_cap_refuses_without_change(monkeypatch):
    monkeypatch.setattr(service, 'MAX_ACTIONS', 2)
    learner = Learner()
    learner.start(FRACTIONS)
    learner.act('continue')
    learner.act('hint')
    before = learner.state()
    error(learner.post('action', learner.command('answer', choice='b')), 429, 'action_limit')
    assert learner.state() == before
