"""Bounded internal trusted-store checkpoints for deterministic tutor sessions.

This codec authenticates neither storage nor citations. Restore requires fresh
server-derived scope; stored references still require live citation resolution.
No authorization flags or mastery projections are persisted here.
"""

from datetime import datetime, timezone
import json
import re

from modules.access import policy
from modules.learning.ledger import EvidenceEvent, validate_event
from modules.retrieval.preflight import CitationRef
from modules.tutoring.state_machine import (
    MAX_HINTS_PER_ITEM, POLICY_VERSION, STATES, TutorScope, TutorSession,
)


VERSION = 1
MAX_BYTES = 262144
MAX_COLLECTION = 512
MAX_CITATIONS = 10
MAX_TURNS = 512
MAX_STRING = 96
_ID = re.compile(r'[a-z][a-z0-9._-]{1,95}')
_SHA = re.compile(r'[0-9a-f]{64}')
_UTC = re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|\+00:00)')
_BINDING = ('tenant_id', 'learner_id', 'edition_id', 'edition_version',
            'objective_id', 'objective_version')
_SESSION = (
    'session_id', *_BINDING, 'state', 'turn_seq', 'active_item_id',
    'active_item_version', 'active_family_id', 'active_attempt_hints',
    'active_answer_revealed', 'exposed_items', 'cancelled_turn_ids',
    'command_digests', 'emitted_events', 'last_reason_code', 'last_citations',
    'last_grounded', 'safety_owner_ref', 'policy_version',
)
_EVENT = (
    'event_id', 'idempotency_key', 'event_kind', *_BINDING,
    'occurred_at', 'recorded_at', 'actor_role', 'item_id', 'item_version',
    'family_id', 'rubric_id', 'rubric_version', 'evidence_class', 'outcome',
    'hints_used', 'answer_revealed', 'supersedes_event_id', 'adjudicator_ref',
    'correction_action', 'new_outcome', 'new_evidence_class', 'reason_code',
)
_CITATION = ('material_id', 'material_version', 'anchor', 'chunk_index', 'chunk_sha256')
_FLAGS = (
    'actor_active', 'member_active', 'tenant_matches', 'learner_active',
    'relationship_valid', 'consent_valid', 'enrollment_valid',
    'entitlement_valid', 'course_active', 'edition_active',
)


class CheckpointError(ValueError):
    """Fixed public error: checkpoint contents must never appear in diagnostics."""

    def __init__(self):
        super().__init__('invalid_checkpoint')


def _require(condition):
    if not condition:
        raise CheckpointError()


def _identifier(value, maximum=MAX_STRING):
    _require(type(value) is str and len(value) <= maximum and _ID.fullmatch(value))


def _integer(value, minimum=1, maximum=None):
    _require(type(value) is int and value >= minimum
             and (maximum is None or value <= maximum))


def _fields(value, names):
    _require(type(value) is dict and set(value) == set(names))


def _sequence(value, maximum=MAX_COLLECTION):
    _require(type(value) is list and len(value) <= maximum)


def _pairs(value):
    _sequence(value)
    for pair in value:
        _require(type(pair) is list and len(pair) == 2)


def _datetime(value):
    _require(type(value) is str and len(value) <= 32 and _UTC.fullmatch(value))
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    _require(parsed.utcoffset() == timezone.utc.utcoffset(parsed))
    return parsed


def _event(value, session):
    _fields(value, _EVENT)
    data = dict(value)
    for name in _EVENT:
        field = data[name]
        if name in ('occurred_at', 'recorded_at'):
            data[name] = _datetime(field)
        elif name == 'answer_revealed':
            _require(type(field) is bool)
        elif name == 'hints_used':
            _integer(field, 0)
        elif name.endswith('_version'):
            if field is not None:
                _integer(field)
        elif field is not None:
            _identifier(field)
    event = EvidenceEvent(**data)
    validate_event(event)
    _require(all(getattr(event, name) == session[name] for name in _BINDING))
    return event


def _citation(value):
    _fields(value, _CITATION)
    _identifier(value['material_id'])
    _identifier(value['anchor'])
    _integer(value['material_version'])
    _integer(value['chunk_index'], 0)
    _require(type(value['chunk_sha256']) is str and _SHA.fullmatch(value['chunk_sha256']))
    return CitationRef(**value)


def _session(value):
    _fields(value, _SESSION)
    data = dict(value)
    _identifier(data['session_id'], 80)
    for name in _BINDING:
        if name.endswith('_version'):
            _integer(data[name])
        else:
            _identifier(data[name])
    _require(type(data['policy_version']) is str and data['policy_version'] == POLICY_VERSION)
    _require(type(data['state']) is str and data['state'] in STATES)
    _integer(data['turn_seq'], 0, MAX_TURNS)
    _integer(data['active_attempt_hints'], 0, MAX_HINTS_PER_ITEM)
    _require(type(data['active_answer_revealed']) is bool)
    active = [data[name] is not None for name in
              ('active_item_id', 'active_item_version', 'active_family_id')]
    _require(all(active) or not any(active))
    if all(active):
        _identifier(data['active_item_id'])
        _integer(data['active_item_version'])
        _identifier(data['active_family_id'])
    else:
        _require(data['active_attempt_hints'] == 0 and not data['active_answer_revealed'])
    _require(data['state'] not in {'practice', 'diagnose'} or all(active))
    _identifier(data['last_reason_code'])
    if data['safety_owner_ref'] is not None:
        _identifier(data['safety_owner_ref'])
        _require(re.split(r'[._-]', data['safety_owner_ref'], maxsplit=1)[0]
                 not in {'model', 'llm', 'ai'})
    _require(data['last_grounded'] is None or type(data['last_grounded']) is bool)

    _pairs(data['exposed_items'])
    exposures = []
    for item_id, version in data['exposed_items']:
        _identifier(item_id)
        _integer(version)
        exposures.append((item_id, version))
    _require(len(set(exposures)) == len(exposures))
    data['exposed_items'] = frozenset(exposures)
    if data['active_attempt_hints'] > 0 or data['active_answer_revealed']:
        _require((data['active_item_id'], data['active_item_version']) in data['exposed_items'])
    _sequence(data['cancelled_turn_ids'])
    for turn_id in data['cancelled_turn_ids']:
        _identifier(turn_id)
    _require(len(set(data['cancelled_turn_ids'])) == len(data['cancelled_turn_ids']))
    data['cancelled_turn_ids'] = frozenset(data['cancelled_turn_ids'])

    _pairs(data['command_digests'])
    commands = []
    for command_key, digest in data['command_digests']:
        _identifier(command_key, 80)
        _require(type(digest) is str and _SHA.fullmatch(digest))
        commands.append((command_key, digest))
    _require(len({key for key, _ in commands}) == len(commands) == data['turn_seq'])
    data['command_digests'] = tuple(commands)
    _sequence(data['emitted_events'])
    _require(len(data['emitted_events']) <= data['turn_seq'])
    events = tuple(_event(event, data) for event in data['emitted_events'])
    _require(len({event.event_id for event in events}) == len(events))
    _require(len({event.idempotency_key for event in events}) == len(events))
    _require(all((event.item_id, event.item_version) in data['exposed_items']
                 for event in events if event.event_kind == 'attempt'))
    data['emitted_events'] = events
    _sequence(data['last_citations'], MAX_CITATIONS)
    data['last_citations'] = tuple(_citation(citation) for citation in data['last_citations'])
    del data['policy_version']
    return TutorSession(**data)


def _object(value, expected, names):
    _require(type(value) is expected)
    return {name: getattr(value, name) for name in names}


def _native(session):
    data = _object(session, TutorSession, _SESSION)
    for name in ('exposed_items', 'cancelled_turn_ids'):
        _require(type(data[name]) is frozenset and len(data[name]) <= MAX_COLLECTION)
    for name in ('command_digests', 'emitted_events', 'last_citations'):
        _require(type(data[name]) is tuple and len(data[name]) <= MAX_COLLECTION)
    for pair in (*data['exposed_items'], *data['command_digests']):
        _require(type(pair) is tuple and len(pair) == 2)
    # Validate pairs before sorting, so mixed malformed values cannot be repaired.
    exposures = [list(pair) for pair in data['exposed_items']]
    for item_id, version in exposures:
        _identifier(item_id)
        _integer(version)
    for turn_id in data['cancelled_turn_ids']:
        _identifier(turn_id)
    data['exposed_items'] = sorted(exposures)
    data['cancelled_turn_ids'] = sorted(data['cancelled_turn_ids'])
    data['command_digests'] = [list(pair) for pair in data['command_digests']]
    events = []
    for event in data['emitted_events']:
        fields = _object(event, EvidenceEvent, _EVENT)
        for name in ('occurred_at', 'recorded_at'):
            instant = fields[name]
            _require(type(instant) is datetime and instant.utcoffset() is not None)
            fields[name] = instant.astimezone(timezone.utc).isoformat()
        events.append(fields)
    data['emitted_events'] = events
    data['last_citations'] = [_object(ref, CitationRef, _CITATION) for ref in data['last_citations']]
    return data


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result)
        result[key] = value
    return result


def _reject_constant(_value):
    raise CheckpointError()


def encode_checkpoint(session: TutorSession) -> bytes:
    """Validate and encode a session; caller owns trusted storage admission."""
    try:
        data = _native(session)
        _session(data)
        payload = json.dumps({'version': VERSION, 'session': data}, sort_keys=True,
                             ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')
        _require(len(payload) <= MAX_BYTES)
        return payload
    except (ValueError, TypeError, OverflowError, RecursionError):
        raise CheckpointError() from None


def decode_checkpoint(payload: bytes, *, scope: TutorScope, session_id: str,
                      objective_id: str, objective_version: int) -> TutorSession:
    """Restore from a trusted internal store against fresh server authorization."""
    try:
        _require(type(payload) is bytes and len(payload) <= MAX_BYTES)
        _require(type(scope) is TutorScope)
        for name in ('tenant_id', 'learner_id', 'edition_id'):
            _identifier(getattr(scope, name))
        _integer(scope.edition_version)
        _require(type(scope.role) is str and type(scope.purpose) is str)
        _require(all(type(getattr(scope, name)) is bool for name in _FLAGS))
        _require(policy.allowed(scope.to_access_scope()))
        _identifier(session_id, 80)
        _identifier(objective_id)
        _integer(objective_version)
        data = json.loads(payload.decode('utf-8'), object_pairs_hook=_unique_object,
                          parse_constant=_reject_constant)
        _fields(data, ('version', 'session'))
        _require(type(data['version']) is int and data['version'] == VERSION)
        session = _session(data['session'])
        _require(session.session_id == session_id and session.objective_id == objective_id
                 and session.objective_version == objective_version)
        _require(all(getattr(session, name) == getattr(scope, name) for name in
                     ('tenant_id', 'learner_id', 'edition_id', 'edition_version')))
        return session
    except (ValueError, TypeError, OverflowError, RecursionError):
        raise CheckpointError() from None
