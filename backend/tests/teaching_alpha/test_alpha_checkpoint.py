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
