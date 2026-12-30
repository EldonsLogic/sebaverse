"""Synthetic alpha snapshots deny malformed input and preserve full service state."""
from datetime import datetime, timedelta, timezone
import json
import pytest
from teaching_alpha import service
from teaching_alpha.checkpoint import SnapshotError, encode_snapshot, decode_snapshot

NOW = datetime.now(timezone.utc)
BINDING = 'a' * 64

@pytest.mark.parametrize('payload', [b'', b'{}', b'{"version":1,"version":1}', b'null', b'[]', b'NaN'])
def test_invalid_payload(payload):
    with pytest.raises(SnapshotError, match='^invalid_snapshot$'):
        decode_snapshot(payload, cookie_hash=BINDING, now=NOW, monotonic_now=10.)


def test_roundtrip_and_binding():
    cookie, _ = service.start(None, 'fractions-same-denominator')
    session = service._sessions[cookie]
    payload = encode_snapshot(session, cookie_hash=BINDING, deadline=NOW + timedelta(minutes=20))
    restored = decode_snapshot(payload, cookie_hash=BINDING, now=NOW, monotonic_now=10.)
    assert restored.core == session.core
    assert restored.lesson is session.lesson
    assert restored.expires_at == 1210.
    with pytest.raises(SnapshotError):
        decode_snapshot(payload, cookie_hash='b' * 64, now=NOW, monotonic_now=10.)

@pytest.mark.parametrize('lesson_id', ['fractions-same-denominator', 'melting-mass'])
def test_full_journey_and_replay(lesson_id):
    cookie, view = service.start(None, lesson_id)
    for index in range(12):
        session = service._sessions[cookie]
        payload = encode_snapshot(session, cookie_hash=BINDING, deadline=NOW + timedelta(minutes=20))
        restored = decode_snapshot(payload, cookie_hash=BINDING, now=NOW, monotonic_now=10.)
        assert restored == service.replace(session, expires_at=1210.)
        service._sessions[cookie] = service.replace(restored, expires_at=service.monotonic() + 1200)
        if view['stage'] == 'summary':
            break
        action = 'answer' if view['stage'] == 'question' else 'continue'
        choice = 'a' if action == 'answer' else None
        value = None
        if action == 'answer' and view['question']['answer_kind'] == 'numeric':
            choice, value = None, '1'
        view = service.act(cookie, view['revision'], f'test.{index}', action, choice, value)
        assert service.act(cookie, view['revision'] - 1, f'test.{index}', action, choice, value) == view
    assert view['stage'] == 'summary'


def test_hint_and_navigation():
    cookie, view = service.start(None, 'fractions-same-denominator')
    view = service.act(cookie, view['revision'], 'test.continue', 'continue', None)
    service.act(cookie, view['revision'], 'test.hint', 'hint', None)
    session = service._sessions[cookie]
    payload = encode_snapshot(session, cookie_hash=BINDING, deadline=NOW + timedelta(minutes=20))
    restored = decode_snapshot(payload, cookie_hash=BINDING, now=NOW, monotonic_now=10.)
    assert restored.pending_hints == 1
    service.navigate(cookie, 'picker')
    payload = encode_snapshot(service._sessions[cookie], cookie_hash=BINDING, deadline=NOW + timedelta(minutes=20))
    assert decode_snapshot(payload, cookie_hash=BINDING, now=NOW, monotonic_now=10.).nav_screen == 'picker'


@pytest.mark.parametrize('mutation', ['extra', 'version', 'deadline', 'evidence', 'revision', 'core', 'lesson'])
def test_corruption(mutation):
    cookie, _ = service.start(None, 'fractions-same-denominator')
    data = json.loads(encode_snapshot(service._sessions[cookie], cookie_hash=BINDING, deadline=NOW + timedelta(minutes=20)))
    if mutation == 'extra': data['authority'] = True
    elif mutation == 'version': data['version'] = True
    elif mutation == 'deadline': data['deadline'] = NOW.isoformat()
    elif mutation == 'evidence': data['alpha']['evidence'] = [{}]
    elif mutation == 'revision': data['alpha']['revision'] = True
    elif mutation == 'core': data['core'] = '{}'
    elif mutation == 'lesson': data['lesson_version'] += 1
    with pytest.raises(SnapshotError, match='^invalid_snapshot$'):
        decode_snapshot(json.dumps(data).encode(), cookie_hash=BINDING, now=NOW, monotonic_now=10.)


def test_ask_digest_and_history():
    cookie, view = service.start(None, 'fractions-same-denominator')
    query = 'المقام معناه إيه؟'
    view = service.ask(cookie, view['revision'], 'test.ask', query)
    payload = encode_snapshot(service._sessions[cookie], cookie_hash=BINDING, deadline=NOW + timedelta(minutes=20))
    assert query.encode() not in payload
    restored = decode_snapshot(payload, cookie_hash=BINDING, now=NOW, monotonic_now=service.monotonic())
    service._sessions[cookie] = restored
    assert service.ask(cookie, view['revision'] - 1, 'test.ask', query) == view
    view = service.act(cookie, view['revision'], 'test.next', 'continue', None)
    view = service.act(cookie, view['revision'], 'test.answer', 'answer', 'a')
    cookie, _ = service.start(cookie, 'fractions-same-denominator')
    payload = encode_snapshot(service._sessions[cookie], cookie_hash=BINDING, deadline=NOW + timedelta(minutes=20))
    assert decode_snapshot(payload, cookie_hash=BINDING, now=NOW, monotonic_now=10.).answered_before


@pytest.mark.parametrize('delta', [0, -1, 1801])
def test_expiry_bounds(delta):
    cookie, _ = service.start(None, 'fractions-same-denominator')
    data = json.loads(encode_snapshot(service._sessions[cookie], cookie_hash=BINDING, deadline=NOW + timedelta(minutes=20)))
    data['deadline'] = (NOW + timedelta(seconds=delta)).isoformat()
    with pytest.raises(SnapshotError):
        decode_snapshot(json.dumps(data).encode(), cookie_hash=BINDING, now=NOW, monotonic_now=10.)


@pytest.mark.parametrize('mutation', [
    'choice', 'extra_value', 'different_option', 'missing_feedback', 'old_choice',
    'numeric_value', 'numeric_label', 'numeric_key', 'swapped_revisions',
])
def test_answer_receipts_and_feedback_must_match_replayed_commands(mutation, monkeypatch):
    monkeypatch.setattr(service, '_sessions', {})
    numeric = mutation.startswith('numeric')
    cookie, view = service.start(None, 'melting-mass' if numeric else 'fractions-same-denominator')

    def act(key, action, choice=None, value=None):
        nonlocal view
        view = service.act(cookie, view['revision'], key, action, choice, value)

    act('start', 'continue')
    act('z.first', 'answer', 'a')
    if numeric:
        act('next', 'continue')
        act('middle', 'answer', 'b')
        act('again', 'continue')
        act('a.numeric', 'answer', value=' ٥٠ ')
    elif mutation == 'old_choice':
        act('next', 'continue')
    session = service._sessions[cookie]
    raw = encode_snapshot(session, cookie_hash=BINDING, deadline=NOW + timedelta(minutes=20))
    assert decode_snapshot(raw, cookie_hash=BINDING, now=NOW, monotonic_now=10.).last_answer == session.last_answer
    data = json.loads(raw)
    alpha = data['alpha']
    if mutation == 'swapped_revisions':
        start, answer = alpha['receipts']['start'], alpha['receipts']['z.first']
        start['revision'], answer['revision'] = answer['revision'], start['revision']
    elif mutation in ('choice', 'old_choice'):
        alpha['receipts']['z.first']['choice'] = 'b'
    elif mutation == 'extra_value':
        alpha['receipts']['z.first']['value'] = '50'
    elif mutation == 'different_option':
        option = next(o for o in session.lesson.items[0].item['options'] if o['id'] == 'choice.b')
        alpha['last_answer'] = ['b', option['text']]
    elif mutation == 'missing_feedback':
        alpha['last_answer'] = None
    elif mutation == 'numeric_value':
        alpha['receipts']['a.numeric']['value'] = '50'
    elif mutation == 'numeric_label':
        alpha['last_answer'][1] = '٦٠'
    elif mutation == 'numeric_key':
        alpha['last_answer'][0] = 'incorrect'
    with pytest.raises(SnapshotError, match='^invalid_snapshot$'):
        decode_snapshot(json.dumps(data).encode(), cookie_hash=BINDING, now=NOW, monotonic_now=10.)
