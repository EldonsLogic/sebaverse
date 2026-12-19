"""Actual API transitions for authored local hints; no educator-quality claim."""

import socket

import pytest

from teaching_alpha import lessons, service
from test_tutor_ask import FRACTIONS, MELTING, Learner, settings_override  # noqa: F401


def _session(learner):
    return service._sessions[learner.client.cookies['alpha_session'].value]


@pytest.mark.parametrize('first', ['ask', 'button'])
def test_melting_ask_and_button_share_ordered_authored_hint_quota(first, monkeypatch):
    def no_network(*args, **kwargs):
        raise AssertionError('Hint routing attempted network access')

    monkeypatch.setattr(socket, 'socket', no_network)
    monkeypatch.setattr(socket, 'create_connection', no_network)
    learner = Learner()
    learner.start(MELTING)
    assert learner.act('continue').status_code == 200
    hints = list(lessons.get(MELTING).items[0].hints)
    assert len(hints) == 2
    actions = ('ask', 'button') if first == 'ask' else ('button', 'ask')
    for index, action in enumerate(actions):
        response = learner.ask('التلج وهو بيسيح ده تغيّر فيزيائي ولا كيميائي؟') if action == 'ask' else learner.act('hint')
        assert response.status_code == 200
        view = response.json()
        assert view['question']['hints'] == hints[:index + 1]
        if action == 'ask':
            reply = view['tutor_reply']
            assert reply['kind'] == 'guided_step'
            assert reply['responder_mode'] == 'scripted_offline'
            assert reply['text'] == hints[index]
            assert 'تغيّر فيزيائي' not in reply['text']
        assert _session(learner).pending_hints == index + 1
    assert learner.view['question']['hint_allowed'] is False
    before = _session(learner)
    assert learner.act('hint').status_code == 409
    assert _session(learner) is before
    assert learner.ask('إيه الإجابة؟').json()['tutor_reply']['kind'] == 'unsupported_boundary'
    assert learner.view['question']['hints'] == hints
    assert _session(learner).pending_hints == 2
    assert _session(learner).tutor_questions_during_item == 1
    assert learner.act('answer', choice='a').status_code == 200
    assert learner.act('continue').status_code == 200
    assert learner.act('answer', choice='c').status_code == 200
    assert learner.act('continue').status_code == 200
    assert learner.act('answer', value='50').status_code == 200
    assert learner.act('continue').status_code == 200
    assert learner.act('answer', choice='b').status_code == 200
    assert learner.act('continue').status_code == 200
    assert learner.view['summary']['support']['first'] == 'hint_and_tutor'


def test_two_supported_asks_reveal_exact_next_hint_then_boundary():
    learner = Learner()
    learner.start(MELTING)
    learner.act('continue')
    hints = list(lessons.get(MELTING).items[0].hints)
    for index, hint in enumerate(hints):
        reply = learner.ask('إيه الإجابة؟').json()['tutor_reply']
        assert reply['text'] == hint
        assert learner.view['question']['hints'] == hints[:index + 1]
        for unrevealed in hints[index + 1:]:
            assert unrevealed not in str(learner.view)
    assert learner.ask('إيه الإجابة؟').json()['tutor_reply']['kind'] == 'unsupported_boundary'
    assert _session(learner).pending_hints == len(hints)


def test_explanation_source_and_unsupported_queries_do_not_consume_hints():
    learner = Learner()
    learner.start(FRACTIONS)
    assert learner.ask('إيه هو المقام؟').json()['tutor_reply']['kind'] == 'grounded_answer'
    assert learner.client.get('/api/alpha/source').status_code == 200
    assert _session(learner).pending_hints == 0
    learner.act('continue')
    for query in ('عاصمة مصر إيه؟', 'لو المقام مختلف نجمع إزاي؟'):
        assert learner.ask(query).json()['tutor_reply']['kind'] == 'unsupported_boundary'
        assert learner.view['question']['hints'] == []
        assert _session(learner).pending_hints == 0
        assert _session(learner).tutor_questions_during_item == 0


def test_ask_hint_replay_and_rejected_requests_leave_session_unchanged(monkeypatch):
    learner = Learner()
    learner.start(MELTING)
    learner.act('continue')
    revision = learner.view['revision']
    response = learner.ask('إيه الإجابة؟', command_id='hint-replay', revision=revision)
    assert response.status_code == 200
    snapshot = _session(learner)
    assert learner.ask('إيه الإجابة؟', command_id='hint-replay', revision=revision).json() == response.json()
    assert _session(learner) is snapshot
    assert learner.ask('إيه الإجابة؟', revision=revision).status_code == 409
    assert _session(learner) is snapshot

    def denied(session):
        raise service.AlphaError('scope_denied', 403)

    monkeypatch.setattr(service, '_checked_scope', denied)
    assert learner.ask('إيه الإجابة؟').status_code == 403
    assert _session(learner) is snapshot


@pytest.mark.parametrize('failure,status', [('source_missing', 503), ('citation_denied', 403)])
def test_source_failure_before_hint_transition_is_atomic(monkeypatch, failure, status):
    learner = Learner()
    learner.start(MELTING)
    learner.act('continue')
    snapshot = _session(learner)

    def fail_source(*args, **kwargs):
        raise service.RetrievalError(failure)

    monkeypatch.setattr(service.OfflineGroundedResponder, 'respond', fail_source)
    assert learner.ask('إيه الإجابة؟').status_code == status
    assert _session(learner) is snapshot
    assert snapshot.pending_hints == 0
    assert snapshot.core.active_attempt_hints == 0


def test_final_view_failure_after_hint_transition_is_atomic(monkeypatch):
    learner = Learner()
    learner.start(MELTING)
    learner.act('continue')
    snapshot = _session(learner)
    original_advance = service._advance
    advanced = []

    def track_advance(*args, **kwargs):
        fields, commands = original_advance(*args, **kwargs)
        advanced.append((fields, commands))
        return fields, commands

    def fail_view(session, scope, now):
        assert advanced
        assert session.pending_hints == 1
        assert session.core.active_attempt_hints == 1
        raise service.AlphaError('source_unavailable', 503)

    monkeypatch.setattr(service, '_advance', track_advance)
    monkeypatch.setattr(service, '_view', fail_view)
    assert learner.ask('إيه الإجابة؟').status_code == 503
    assert len(advanced) == 1
    assert _session(learner) is snapshot
    assert snapshot.pending_hints == 0
    assert snapshot.core.active_attempt_hints == 0
    assert snapshot.tutor_questions_during_item == 0


def test_supported_query_with_no_authored_hints_returns_boundary(monkeypatch):
    from dataclasses import replace

    learner = Learner()
    learner.start(MELTING)
    learner.act('continue')
    snapshot = _session(learner)
    # Test-only lesson view fixture: original reviewed bundle/source remain intact.
    empty_item = replace(snapshot.lesson.items[0], hints=())
    lesson = replace(snapshot.lesson, items=(empty_item, *snapshot.lesson.items[1:]))
    monkeypatch.setitem(service._sessions, learner.client.cookies['alpha_session'].value,
                        replace(snapshot, lesson=lesson))
    response = learner.ask('إيه الإجابة؟')
    assert response.status_code == 200
    assert response.json()['tutor_reply']['kind'] == 'unsupported_boundary'
    assert response.json()['question']['hints'] == []
    assert response.json()['question']['hint_allowed'] is False
    assert _session(learner).pending_hints == 0
    assert _session(learner).core.active_attempt_hints == 0
    assert _session(learner).tutor_questions_during_item == 0
