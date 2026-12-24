"""Public help availability is scoped metadata, never unrevealed hint content."""

from dataclasses import replace
import json

import pytest

from teaching_alpha import lessons, service
from test_tutor_ask import FRACTIONS, MELTING, Learner, settings_override  # noqa: F401


def assert_help(view, mode, remaining):
    help_state = view['help']
    assert set(help_state) == {'mode', 'remaining_hints', 'suggestions'}
    assert help_state['mode'] == mode
    assert type(help_state['remaining_hints']) is int
    assert help_state['remaining_hints'] == remaining
    assert isinstance(help_state['suggestions'], list)
    assert all(isinstance(query, str) and query.strip() for query in help_state['suggestions'])
    if mode in ('unavailable', 'exhausted'):
        assert help_state['suggestions'] == []
    return help_state


@pytest.mark.parametrize('lesson_id', [FRACTIONS, MELTING])
def test_authored_explanation_suggestions_each_ground_in_current_lesson(lesson_id):
    learner = Learner()
    initial = learner.start(lesson_id)
    suggestions = assert_help(initial, 'explanation', 0)['suggestions']
    assert len(suggestions) == 2
    assert len(set(suggestions)) == 2
    hints = lessons.get(lesson_id).items[0].hints
    for hint in hints:
        assert hint not in json.dumps(initial, ensure_ascii=False)
    for suggestion in suggestions:
        reply = learner.ask(suggestion).json()['tutor_reply']
        assert reply['kind'] == 'grounded_answer'
        assert reply['citations']
        assert_help(learner.view, 'explanation', 0)


@pytest.mark.parametrize('first', ['ask', 'hint'])
def test_guided_remaining_matches_shared_ordered_quota_without_future_hint_leak(first):
    learner = Learner()
    learner.start(MELTING)
    learner.act('continue')
    hints = list(lessons.get(MELTING).items[0].hints)
    assert_help(learner.view, 'hint', len(hints))
    query = 'إيه الإجابة؟'
    for index, action in enumerate((first, 'hint' if first == 'ask' else 'ask')):
        result = learner.ask(query) if action == 'ask' else learner.act('hint')
        assert result.status_code == 200
        assert learner.view['question']['hints'] == hints[:index + 1]
        remaining = len(hints) - index - 1
        assert_help(learner.view, 'hint' if remaining else 'exhausted', remaining)
        for future in hints[index + 1:]:
            assert future not in json.dumps(learner.view, ensure_ascii=False)


@pytest.mark.parametrize('lesson_id,choice', [(FRACTIONS, 'b'), (MELTING, 'a')])
def test_feedback_and_independent_question_help_unavailable(lesson_id, choice):
    learner = Learner()
    learner.start(lesson_id)
    learner.act('continue')
    learner.act('answer', choice=choice)
    assert_help(learner.view, 'unavailable', 0)
    learner.act('continue')
    assert_help(learner.view, 'unavailable', 0)


@pytest.mark.parametrize('budget', ['asks', 'actions'])
def test_exhausted_transport_budget_removes_help_suggestions(budget, monkeypatch):
    learner = Learner()
    learner.start(MELTING)
    session_id = learner.client.cookies['alpha_session'].value
    current = service._sessions[session_id]
    if budget == 'asks':
        replacement = replace(current, ask_count=service.MAX_ASKS)
    else:
        monkeypatch.setattr(service, 'MAX_ACTIONS', len(current.receipts))
        replacement = current
    monkeypatch.setitem(service._sessions, session_id, replacement)
    response = learner.client.get('/api/alpha/state')
    assert response.status_code == 200
    assert_help(response.json(), 'unavailable', 0)


def test_live_scope_denial_prevents_help_metadata_response(monkeypatch):
    learner = Learner()
    learner.start(FRACTIONS)

    def deny(session):
        raise service.AlphaError('scope_denied', 403)

    monkeypatch.setattr(service, '_checked_scope', deny)
    response = learner.client.get('/api/alpha/state')
    assert response.status_code == 403
    assert response.json() == {'error': 'scope_denied'}


def test_missing_source_prevents_even_help_metadata_response(monkeypatch):
    learner = Learner()
    learner.start(FRACTIONS)

    def unavailable(*args, **kwargs):
        raise service.AlphaError('source_unavailable', 503)

    monkeypatch.setattr(service, '_source', unavailable)
    response = learner.client.get('/api/alpha/state')
    assert response.status_code == 503
    assert response.json() == {'error': 'source_unavailable'}


def test_unknown_suggestion_version_fails_closed_with_original_source_scope(monkeypatch):
    learner = Learner()
    original = learner.start(FRACTIONS)
    project_help = service._help_state
    seen_versions = []

    def unknown_metadata_version(session):
        # Only the metadata projection sees the future version. The real lesson,
        # reviewed bundle, retrieval scope and source-resolution path stay intact.
        future = replace(session.lesson, version=session.lesson.version + 100)
        seen_versions.append(future.version)
        return project_help(replace(session, lesson=future))

    monkeypatch.setattr(service, '_help_state', unknown_metadata_version)
    response = learner.client.get('/api/alpha/state')
    assert response.status_code == 200
    assert seen_versions
    assert_help(response.json(), 'unavailable', 0)
    assert response.json()['body'] == original['body']
    assert response.json()['lesson'] == original['lesson']
    assert learner.client.get('/api/alpha/source').status_code == 200
