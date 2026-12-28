"""Bounded, versioned alpha state for trusted server storage; no stored authority."""
from dataclasses import asdict, fields
from datetime import datetime, timezone
import json
import math
import re

from modules.assessment.grader import grade_submission
from modules.tutoring import checkpoint as core_codec
from modules.tutoring.state_machine import MAX_HINTS_PER_ITEM, TutorCommand

VERSION = 1
MAX_BYTES = 524288
_SHA = re.compile(r'[0-9a-f]{64}')


class SnapshotError(ValueError):
    def __init__(self):
        super().__init__('invalid_snapshot')


def _require(condition):
    if not condition:
        raise SnapshotError()


def _fields(value, names):
    _require(type(value) is dict and set(value) == set(names))


def _integer(value, maximum, minimum=0):
    _require(type(value) is int and minimum <= value <= maximum)


def _text(value, maximum=4096):
    _require(type(value) is str and len(value) <= maximum)


def _utc(value):
    _require(type(value) is datetime and value.tzinfo is not None and value.utcoffset().total_seconds() == 0)
    return value


def _date(value):
    _text(value, 32)
    return _utc(datetime.fromisoformat(value))


def _unique(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result)
        result[key] = value
    return result


def _constant(value):
    raise SnapshotError()


def _history(value):
    from . import lessons
    _require(type(value) is list and len(value) <= 512)
    known = {(entry.item['id'], entry.item['version']) for lesson in lessons.LESSONS.values() for entry in lesson.items}
    result = []
    for pair in value:
        _require(type(pair) is list and len(pair) == 2 and type(pair[0]) is str and type(pair[1]) is int)
        _require(tuple(pair) in known)
        result.append(tuple(pair))
    _require(len(set(result)) == len(result))
    return frozenset(result)


def _restore(data, cookie_hash, now, monotonic_now):
    from . import service, lessons
    _fields(data, ('version', 'cookie_hash', 'deadline', 'lesson_id', 'lesson_version', 'core', 'alpha'))
    _require(type(data['version']) is int and data['version'] == VERSION)
    _require(type(cookie_hash) is str and _SHA.fullmatch(cookie_hash) and data['cookie_hash'] == cookie_hash)
    deadline = _date(data['deadline'])
    remaining = (deadline - _utc(now)).total_seconds()
    _require(0 < remaining <= 1800)
    _require(type(monotonic_now) in (int, float) and math.isfinite(monotonic_now))
    lesson = lessons.get(data['lesson_id'])
    _require((lesson is None and data['lesson_id'] is None and data['lesson_version'] is None)
             or (lesson is not None and type(data['lesson_version']) is int and lesson.version == data['lesson_version']))
    alpha = data['alpha']
    names = tuple(f.name for f in fields(service._Session) if f.name not in ('lesson', 'core', 'expires_at'))
    _fields(alpha, names)
    alpha = dict(alpha)
    _integer(alpha['revision'], service.MAX_REVISION)
    for name, limit in (('pending_hints', MAX_HINTS_PER_ITEM), ('ask_count', service.MAX_ASKS),
                        ('tutor_questions_in_explanation', service.MAX_ASKS), ('tutor_questions_during_item', service.MAX_ASKS)):
        _integer(alpha[name], limit)
    _require(alpha['tutor_questions_in_explanation'] + alpha['tutor_questions_during_item'] <= alpha['ask_count'])
    alpha['answered_before'] = _history(alpha['answered_before'])
    core = None
    if data['core'] is not None:
        _require(lesson is not None and alpha['nav_screen'] is None)
        _text(data['core'], core_codec.MAX_BYTES)
        nested = data['core'].encode('utf-8')
        identity = json.loads(nested, object_pairs_hook=_unique)['session']['session_id']
        core = core_codec.decode_checkpoint(nested, scope=service._scope(identity, lesson), session_id=identity,
                                           objective_id=lesson.objective_id, objective_version=lesson.objective_version)
        _require(core.turn_seq <= 2 + service.MAX_ACTIONS * 2)
    else:
        _require(alpha['nav_screen'] in ('picker', 'intro'))
        _require((alpha['nav_screen'] == 'picker') == (lesson is None))
    evidence = alpha['evidence']
    _require(type(evidence) is list and len(evidence) <= 4)
    records = []
    for index, value in enumerate(evidence):
        _fields(value, (f.name for f in fields(service.AttemptEvidence)))
        for name in ('position', 'item_version', 'hints_used', 'tutor_questions_used'):
            _integer(value[name], service.MAX_ASKS if name == 'tutor_questions_used' else 96)
        for name in ('correct', 'answer_revealed', 'prior_teaching', 'prior_feedback_seen',
                     'prior_feedback_reveals_item_answer', 'answered_before_in_this_browser_session', 'source_available_at_submit'):
            _require(type(value[name]) is bool)
        record = service.AttemptEvidence(**value)
        _require(core is not None and index < len(core.emitted_events) and index < len(lesson.items))
        _require(service._record_matches(record, core.emitted_events[index], index, lesson.items[index]))
        _require(record.prior_teaching and record.prior_feedback_seen == (index >= 1))
        _require(record.source_available_at_submit == (index == 0))
        _require(record.answered_before_in_this_browser_session == ((record.item_id, record.item_version) in alpha['answered_before']))
        records.append(record)
    _require(len(records) == (len(core.emitted_events) if core else 0))
    alpha['evidence'] = tuple(records)
    _require(type(alpha['receipts']) is dict and len(alpha['receipts']) <= service.MAX_ACTIONS)
    receipts = {}
    command_keys = set()
    for key, receipt in alpha['receipts'].items():
        _require(type(key) is str and re.fullmatch(r'[a-zA-Z0-9._-]{1,96}', key))
        _fields(receipt, ('revision', 'action', 'choice', 'value', 'commands'))
        _integer(receipt['revision'], alpha['revision'] - 1)
        _require(receipt['action'] in ('continue', 'hint', 'answer', 'ask'))
        _require(receipt['choice'] is None or receipt['choice'] in ('a', 'b', 'c', 'd'))
        if receipt['value'] is not None:
            _text(receipt['value'], 64)
        if receipt['action'] == 'ask':
            _require(receipt['choice'] is None and type(receipt['value']) is str and _SHA.fullmatch(receipt['value']))
        commands = receipt['commands']
        _require(type(commands) is list and len(commands) <= 2 and core is not None)
        expected = {'hint': [('request_hint',)], 'answer': [('submit_answer',)],
                    'ask': [(), ('request_hint',)],
                    'continue': [('start_practice',), ('reflect_next', 'start_practice'),
                                 ('reflect_next', 'finish_session')]}
        _require(tuple(c.get('action') for c in commands if type(c) is dict) in expected[receipt['action']])
        if receipt['action'] in ('hint', 'continue'):
            _require(receipt['choice'] is None and receipt['value'] is None)
        restored = []
        for command in commands:
            _fields(command, (f.name for f in fields(TutorCommand)))
            command = dict(command)
            command['occurred_at'] = _date(command['occurred_at'])
            command['recorded_at'] = _date(command['recorded_at'])
            _require(command['action'] in ('start_practice', 'reflect_next', 'finish_session', 'request_hint', 'submit_answer'))
            for name in ('item', 'rubric'):
                if command[name] is not None:
                    _require(any(json.dumps(command[name], sort_keys=True) == json.dumps(getattr(entry, name), sort_keys=True) for entry in lesson.items))
            for name in ('model_proposal', 'query', 'reviewer_ref', 'reason_code', 'submitted_unit'):
                _require(command[name] is None)
            _require(command['uncertain'] is False)
            _integer(command['expected_turn_seq'], 66)
            for name in ('command_key', 'session_id', 'turn_id', 'expected_state', 'action', 'actor_role'):
                _text(command[name], 96)
            if command['submission'] is not None:
                _text(command['submission'], 64)
            _require(command['target_state'] is None or command['target_state'] in ('select', 'schedule'))
            cmd = TutorCommand(**command)
            _require(cmd.command_key not in command_keys)
            command_keys.add(cmd.command_key)
            _require(service._step(lesson, core, cmd, service._scope(core.session_id, lesson)).replayed)
            restored.append(cmd)
        receipts[key] = service._Receipt(**{**receipt, 'commands': tuple(restored)})
    _require({r.revision for r in receipts.values()} == set(range(alpha['revision'] - len(receipts), alpha['revision'])))
    _require(sum(r.action == 'ask' for r in receipts.values()) == alpha['ask_count'])
    alpha['receipts'] = receipts
    # JSON keys are sorted by command ID. Revisions must follow the replayed
    # turns after the two setup commands. Some tutor questions consume no turn.
    ordered = sorted(receipts.values(), key=lambda r: r.revision)
    if core is not None:
        turns = [cmd.expected_turn_seq for receipt in ordered for cmd in receipt.commands]
        _require(turns == list(range(2, core.turn_seq)))
    answers = [r for r in ordered if r.action == 'answer']
    _require(len(answers) == len(records))
    expected_label = None
    for index, receipt in enumerate(answers):
        entry = lesson.items[index]
        cmd = receipt.commands[0]
        _require(cmd.item == entry.item and cmd.rubric == entry.rubric)
        _require(service._graded_submission(entry, receipt.choice, receipt.value) == cmd.submission)
        decision = grade_submission(entry.item, entry.rubric, cmd.submission)
        _require(not decision.needs_human_review and decision.outcome == core.emitted_events[index].outcome)
        if core.state == 'reflect' and index == len(answers) - 1:
            expected_label = service._answer_label(entry, receipt.choice, receipt.value, decision)
    if core is not None and core.state == 'reflect':
        _require(expected_label is not None)
    _require(alpha['last_answer'] == (list(expected_label) if expected_label else None))
    alpha['last_answer'] = expected_label
    reply = alpha['last_tutor_reply']
    if reply is not None:
        _fields(reply, ('kind', 'responder_mode', 'text', 'citations'))
        _require(reply['kind'] in ('grounded_answer', 'guided_step', 'unsupported_boundary'))
        _require(reply['responder_mode'] == 'scripted_offline')
        _text(reply['text'])
        _require(type(reply['citations']) is list and len(reply['citations']) <= 10)
        for citation in reply['citations']:
            _fields(citation, ('material_id', 'material_version', 'anchor', 'title', 'excerpt'))
            for name in ('material_id', 'anchor', 'title', 'excerpt'):
                _text(citation[name])
            _integer(citation['material_version'], 2**31, 1)
    if core is None:
        _require(not receipts and not records and reply is None and alpha['pending_hints'] == alpha['ask_count'] == 0)
    else:
        _require(alpha['pending_hints'] == (core.active_attempt_hints if core.state in ('practice', 'guided') else 0))
        _require(set(dict(core.command_digests)) == command_keys | {f'cmd.{core.session_id}.1', f'cmd.{core.session_id}.2'})
    return service._Session(lesson=lesson, core=core, expires_at=monotonic_now + remaining, **alpha)


def decode_snapshot(payload: bytes, *, cookie_hash: str, now: datetime, monotonic_now: float):
    try:
        _require(type(payload) is bytes and len(payload) <= MAX_BYTES)
        return _restore(json.loads(payload.decode('utf-8'), object_pairs_hook=_unique, parse_constant=_constant),
                        cookie_hash, now, monotonic_now)
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
        raise SnapshotError() from None


def encode_snapshot(session, *, cookie_hash: str, deadline: datetime) -> bytes:
    try:
        alpha = {f.name: getattr(session, f.name) for f in fields(session)
                 if f.name not in ('lesson', 'core', 'expires_at')}
        alpha['evidence'] = [asdict(record) for record in session.evidence]
        alpha['receipts'] = {key: asdict(receipt) for key, receipt in session.receipts.items()}
        alpha['answered_before'] = sorted([list(pair) for pair in session.answered_before])
        def native(value):
            if type(value) is datetime:
                return _utc(value).isoformat()
            raise SnapshotError()
        data = {'version': VERSION, 'cookie_hash': cookie_hash, 'deadline': _utc(deadline).isoformat(),
                'lesson_id': session.lesson.lesson_id if session.lesson else None,
                'lesson_version': session.lesson.version if session.lesson else None,
                'core': core_codec.encode_checkpoint(session.core).decode('utf-8') if session.core else None,
                'alpha': alpha}
        payload = json.dumps(data, default=native, ensure_ascii=False, allow_nan=False, separators=(',', ':'), sort_keys=True).encode('utf-8')
        decode_snapshot(payload, cookie_hash=cookie_hash, now=datetime.now(timezone.utc), monotonic_now=0.)
        return payload
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
        raise SnapshotError() from None
