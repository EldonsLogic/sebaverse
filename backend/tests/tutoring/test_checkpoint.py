"""Internal checkpoint compatibility; decoding does not authenticate client data."""

import json
from dataclasses import replace

import pytest

from modules.tutoring.checkpoint import CheckpointError, decode_checkpoint, encode_checkpoint
from modules.tutoring.state_machine import create_session, step_session
from tests.tutoring.test_tutor_state import _approved_bundle, _cmd, _find, _scope


def _flow(kind='initial'):
    bundle = _approved_bundle()
    scope = _scope()
    item = _find(bundle, 'item', 'item.quantitative')
    rubric = _find(bundle, 'rubric', 'rubric.quantitative')
    session = create_session(session_id='sess.checkpoint', scope=scope,
                             objective_id='objective.quantitative', objective_version=1)
    last = None

    def apply(action, **kwargs):
        nonlocal session, last
        last = _cmd(session, f'cmd.step{session.turn_seq}', action,
                    sec=session.turn_seq + 1, **kwargs)
        session = step_session(session, last, scope=scope, bundle=bundle).session

    if kind == 'initial':
        return session, last
    apply('check_access')
    if kind in ('grounded', 'guided_empty'):
        apply('select_explain', query='تساوي الطرفين')
        assert session.last_citations
        if kind == 'guided_empty':
            apply('start_guided')
        return session, last
    apply('start_practice', item=item)
    if kind in ('hinted', 'assisted', 'exposed'):
        apply('request_hint')
    if kind == 'exposed':
        apply('reveal_worked_answer')
    if kind in ('submitted', 'assisted', 'exposed', 'ambiguous'):
        apply('submit_answer', item=item, rubric=rubric, submission='7',
              model_proposal={'outcome': 'correct'} if kind == 'ambiguous' else None)
    if kind in ('paused', 'cancelled'):
        apply('pause_session' if kind == 'paused' else 'cancel_turn')
    return session, last


def _decode(payload, **overrides):
    args = dict(scope=_scope(), session_id='sess.checkpoint',
                objective_id='objective.quantitative', objective_version=1)
    args.update(overrides)
    return decode_checkpoint(payload, **args)


def _document(kind='initial'):
    return json.loads(encode_checkpoint(_flow(kind)[0]))


def _reject(document, **kwargs):
    payload = json.dumps(document).encode() if isinstance(document, dict) else document
    with pytest.raises(CheckpointError, match='^invalid_checkpoint$'):
        _decode(payload, **kwargs)


@pytest.mark.parametrize('kind', [
    'initial', 'practice', 'hinted', 'submitted', 'assisted', 'paused',
    'cancelled', 'exposed', 'ambiguous', 'grounded', 'guided_empty',
])
def test_real_sessions_roundtrip_preserves_state_and_replay(kind):
    session, last = _flow(kind)
    payload = encode_checkpoint(session)
    restored = _decode(payload)
    assert type(payload) is bytes
    assert restored == session
    assert encode_checkpoint(restored) == payload
    if last:
        before = step_session(session, last, scope=_scope())
        after = step_session(restored, last, scope=_scope())
        assert after == before
        assert after.replayed
    action = 'check_access' if kind == 'initial' else 'cancel_turn'
    if kind in ('paused', 'cancelled'):
        action = 'resume_session'
    next_command = _cmd(session, 'cmd.next', action, sec=30)
    assert step_session(restored, next_command, scope=_scope()) == step_session(
        session, next_command, scope=_scope())


@pytest.mark.parametrize(('kind', 'evidence'), [
    ('submitted', 'independent'), ('assisted', 'assisted'),
    ('exposed', 'exposed'), ('ambiguous', 'ambiguous'),
])
def test_assistance_and_evidence_survive_restore(kind, evidence):
    original, _ = _flow(kind)
    restored = _decode(encode_checkpoint(original))
    event = restored.emitted_events[0]
    assert event.evidence_class == evidence
    assert restored.emitted_events == original.emitted_events
    assert restored.exposed_items == original.exposed_items
    assert event.hints_used == (1 if kind in ('assisted', 'exposed') else 0)
    assert event.answer_revealed is (kind == 'exposed')


@pytest.mark.parametrize('overrides', [
    {'scope': _scope(consent_valid=False)}, {'scope': _scope(entitlement_valid=False)},
    {'scope': _scope(learner_id='fixture.other')}, {'scope': _scope(tenant_id='fixture.other')},
    {'scope': _scope(edition_id='edition.other')}, {'scope': _scope(edition_version=2)},
    {'objective_id': 'objective.other'}, {'objective_version': 2}, {'session_id': 'sess.other'},
])
def test_live_scope_and_expected_binding_required(overrides):
    _reject(encode_checkpoint(_flow('submitted')[0]), **overrides)


@pytest.mark.parametrize(('field', 'value'), [
    ('policy_version', 'tutor.future'), ('unknown', 'extra'),
    ('turn_seq', True), ('edition_version', True), ('objective_version', True),
    ('active_attempt_hints', True), ('active_answer_revealed', 1),
    ('state', 'invented'), ('turn_seq', -1), ('turn_seq', 513),
    ('session_id', 's' * 81),
])
def test_invalid_session_scalars_fail_closed(field, value):
    document = _document()
    document['session'][field] = value
    _reject(document)


@pytest.mark.parametrize('payload', [
    b'{', b'[]', b'null', b'\xff', b'{"version":1,"version":1,"session":{}}',
    b'{"version":NaN,"session":{}}', b'{"version":Infinity,"session":{}}',
    b' ' * 262145,
])
def test_malformed_json_and_byte_limit_fail_closed(payload):
    _reject(payload)


@pytest.mark.parametrize('change', ['version', 'version_bool', 'extra', 'missing', 'duplicate'])
def test_envelope_is_exact_and_versioned(change):
    document = _document()
    if change == 'version':
        document['version'] = 2
    elif change == 'version_bool':
        document['version'] = True
    elif change == 'extra':
        document['authority'] = 'server'
    elif change == 'missing':
        del document['session']['policy_version']
    else:
        payload = json.dumps(document).replace('"turn_seq": 0', '"turn_seq": 0, "turn_seq": 0')
        return _reject(payload.encode())
    _reject(document)


@pytest.mark.parametrize('change', ['receipt', 'event', 'active_partial', 'hint_without_item', 'revealed_without_item'])
def test_duplicate_records_and_inconsistent_active_item_fail_closed(change):
    document = _document('submitted' if change == 'event' else 'practice')
    session = document['session']
    if change == 'receipt':
        session['command_digests'].append(session['command_digests'][0])
    elif change == 'event':
        session['emitted_events'].append(session['emitted_events'][0])
    elif change == 'active_partial':
        session['active_family_id'] = None
    else:
        session.update(active_item_id=None, active_item_version=None, active_family_id=None)
        session['active_attempt_hints' if change == 'hint_without_item' else 'active_answer_revealed'] = 1 if change == 'hint_without_item' else True
    _reject(document)


@pytest.mark.parametrize('stamp', ['2026-11-26T12:00:00', '2026-11-26T12:00:00+02:00', 'invalid'])
def test_event_timestamps_require_valid_utc(stamp):
    document = _document('submitted')
    document['session']['emitted_events'][0]['occurred_at'] = stamp
    _reject(document)


@pytest.mark.parametrize(('field', 'value'), [
    ('learner_id', 'fixture.other'), ('recorded_at', '2026-11-25T12:00:00+00:00'),
])
def test_event_scope_and_chronology_remain_bound_to_session(field, value):
    document = _document('submitted')
    document['session']['emitted_events'][0][field] = value
    _reject(document)


def test_bounds_apply_to_collections_and_citations():
    document = _document('practice')
    document['session']['cancelled_turn_ids'] = [f'turn.c{i}' for i in range(513)]
    _reject(document)
    document = _document('grounded')
    document['session']['last_citations'] *= 11
    _reject(document)


def test_encoder_rejects_invalid_dataclass_instead_of_emitting_checkpoint():
    session, _ = _flow()
    with pytest.raises(CheckpointError, match='^invalid_checkpoint$'):
        encode_checkpoint(replace(session, edition_version=True))


@pytest.mark.parametrize(('field', 'value'), [
    ('command_digests', []), ('emitted_events', []),
    ('exposed_items', set()), ('cancelled_turn_ids', ()),
])
def test_encoder_requires_immutable_native_collections(field, value):
    session, _ = _flow()
    with pytest.raises(CheckpointError, match='^invalid_checkpoint$'):
        encode_checkpoint(replace(session, **{field: value}))


@pytest.mark.parametrize('scope', [
    _scope(consent_valid=1), _scope(role='model'), _scope(purpose='analytics'),
])
def test_restore_requires_typed_live_authorization(scope):
    _reject(encode_checkpoint(_flow()[0]), scope=scope)


def test_mutable_payload_bytes_are_rejected():
    _reject(bytearray(encode_checkpoint(_flow()[0])))


def test_unused_event_fields_remain_structurally_validated():
    document = _document('submitted')
    document['session']['emitted_events'][0]['new_evidence_class'] = ['independent']
    _reject(document)


def test_nested_event_duplicate_keys_fail_closed():
    payload = encode_checkpoint(_flow('submitted')[0])
    needle = b'"hints_used":0'
    assert needle in payload
    _reject(payload.replace(needle, needle + b',"hints_used":0'))


@pytest.mark.parametrize('kind', ['hinted', 'exposed', 'paused_hinted', 'submitted'])
def test_assistance_and_attempt_exposure_cannot_be_omitted(kind):
    if kind == 'paused_hinted':
        session, _ = _flow('hinted')
        command = _cmd(session, 'cmd.pause-assisted', 'pause_session', sec=20)
        session = step_session(session, command, scope=_scope()).session
        restored = _decode(encode_checkpoint(session))
        assert restored.active_attempt_hints == 1
        assert restored.exposed_items == session.exposed_items
        document = json.loads(encode_checkpoint(session))
    elif kind == 'exposed':
        session, _ = _flow('hinted')
        command = _cmd(session, 'cmd.reveal', 'reveal_worked_answer', sec=20)
        session = step_session(session, command, scope=_scope()).session
        document = json.loads(encode_checkpoint(session))
    else:
        document = _document(kind)
    assert document['session']['exposed_items']
    document['session']['exposed_items'] = []
    _reject(document)
