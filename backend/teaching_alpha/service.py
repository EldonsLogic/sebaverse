"""Compose the existing tutoring core for one bounded, synthetic lesson."""

from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
import re
from secrets import randbits, token_hex
from threading import Lock
from time import monotonic

from modules.access import policy
from modules.learning.ledger import LedgerError, LedgerScope, project_objective_mastery
from modules.retrieval.preflight import RetrievalError, resolve_citation
from modules.tutoring.state_machine import TutorCommand, TutorError, TutorScope, TutorSession, create_session, step_session

from . import content

_SESSION_LIMIT = 20
_SESSION_TTL = 30 * 60
MAX_ACTIONS = 32
MAX_REVISION = 2**53 - 1
_REVISION_STRIDE = 64
_next_revision = randbits(46) * _REVISION_STRIDE
_COOKIE = re.compile(r'[0-9a-f]{64}')
_lock = Lock()


class AlphaError(ValueError):
    """Fixed HTTP denial without request or lesson data."""

    def __init__(self, code, status):
        super().__init__(code)
        self.code = code
        self.status = status


@dataclass(frozen=True, slots=True)
class _Receipt:
    revision: int
    action: str
    choice: str | None
    commands: tuple[TutorCommand, ...]


@dataclass(frozen=True, slots=True)
class _Session:
    core: TutorSession
    expires_at: float
    revision: int
    last_choice: str | None = None
    receipts: dict[str, _Receipt] = field(default_factory=dict)


_sessions: dict[str, _Session] = {}


def _utc_now():
    return datetime.now(timezone.utc)


def _scope(session_id):
    return TutorScope(
        tenant_id='fixture.alpha', learner_id=f'learner.{session_id}',
        edition_id=content.EDITION_ID, edition_version=content.VERSION, role='learner', purpose='tutoring',
        actor_active=True, member_active=True, tenant_matches=True, learner_active=True,
        relationship_valid=True, consent_valid=True, enrollment_valid=True, entitlement_valid=True,
        course_active=True, edition_active=True,
    )


def _checked_scope(core):
    scope = _scope(core.session_id)
    if (
        scope.role != 'learner' or scope.purpose != 'tutoring'
        or (scope.tenant_id, scope.learner_id, scope.edition_id, scope.edition_version)
        != (core.tenant_id, core.learner_id, core.edition_id, core.edition_version)
        or not policy.allowed(scope.to_access_scope())
    ):
        raise AlphaError('scope_denied', 403)
    return scope


def _prune(now):
    for cookie, session in tuple(_sessions.items()):
        if now >= session.expires_at:
            del _sessions[cookie]


def _find(cookie):
    if type(cookie) is str and _COOKIE.fullmatch(cookie):
        return _sessions.get(cookie)
    return None


def _require_session(cookie):
    _prune(monotonic())
    session = _find(cookie)
    if session is None:
        raise AlphaError('session_expired', 410)
    return session


def _command(core, scope, now, action, **fields):
    next_turn = f'{core.session_id}.{core.turn_seq + 1}'
    return TutorCommand(
        command_key=f'cmd.{next_turn}', session_id=core.session_id, turn_id=f'turn.{next_turn}',
        expected_state=core.state, expected_turn_seq=core.turn_seq, action=action, actor_role=scope.role,
        occurred_at=now, recorded_at=now, **fields,
    )


def _step(core, command, scope):
    try:
        return step_session(core, command, scope=scope, bundle=content.BUNDLE)
    except TutorError as exc:
        if str(exc) == 'retrieval_denied':
            raise AlphaError('source_unavailable', 503) from None
        if str(exc) in ('access_denied', 'scope_mismatch', 'invalid_actor'):
            raise AlphaError('scope_denied', 403) from None
        raise AlphaError('service_unavailable', 503) from None


def _source(core, scope, now):
    if core.last_grounded is not True or len(core.last_citations) != 1:
        raise AlphaError('source_unavailable', 503)
    try:
        citation = resolve_citation(content.BUNDLE, scope.to_retrieval_scope(), core.last_citations[0], now=now)
    except RetrievalError:
        raise AlphaError('source_unavailable', 503) from None
    return {'title': content.SOURCE_TITLE, 'text': citation.original_text,
            'version': citation.citation.material_version, 'provenance': 'original-authored'}


def _source_allowed(core):
    return core.state in ('explain', 'done') or (
        core.state in ('practice', 'guided', 'reflect')
        and (not core.emitted_events or (core.state == 'reflect' and len(core.emitted_events) == 1))
    )


def _choices(phase):
    return [{'id': option['id'].removeprefix('choice.'), 'label': option['text']}
            for option in content.ITEMS[phase][0]['options']]


def _summary(core, scope):
    events = core.emitted_events
    try:
        projection = project_objective_mastery(
            events, scope=LedgerScope(**asdict(scope)),
            objective_id=core.objective_id, objective_version=core.objective_version,
        )
    except LedgerError:
        raise AlphaError('service_unavailable', 503) from None
    if (
        len(events) != 2 or projection.applied_event_count != 2
        or projection.independent_count + projection.assisted_count != 2
    ):
        raise AlphaError('service_unavailable', 503)
    first, practice = events
    return {
        'first': {'correct': first.outcome == 'correct', 'assisted': first.evidence_class == 'assisted'},
        'practice': {'correct': practice.outcome == 'correct', 'assisted': practice.evidence_class == 'assisted'},
        'note': content.SUMMARY_NOTE,
    }


def _view(session, scope, now):
    core = session.core
    show_source = _source_allowed(core)
    # Recheck the lesson's backing rights even when the current item hides the citation.
    source = _source(core, scope, now)
    view = {'revision': session.revision, 'lesson_title': content.LESSON_TITLE, 'body': None,
            'source_available': show_source, 'question': None, 'feedback': None, 'summary': None}
    if core.state == 'explain':
        view.update(stage='explanation', title='نعدّ القطع ونخلّي حجمها زي ما هو', body=source['text'])
    elif core.state in ('practice', 'guided'):
        phase = 'practice' if core.emitted_events else 'guided'
        used = core.active_attempt_hints > 0
        view.update(stage='question', title='نجمع خطوة خطوة' if phase == 'guided' else 'سؤال جديد من غير تلميح',
                    question={'phase': phase, 'prompt': content.ITEMS[phase][0]['prompt'], 'choices': _choices(phase),
                              'hint_allowed': phase == 'guided' and not used, 'hint_used': used,
                              'hint': content.HINT if used else None})
    elif core.state == 'reflect':
        phase = 'guided' if len(core.emitted_events) == 1 else 'practice'
        event = core.emitted_events[-1]
        chosen = next(choice['label'] for choice in _choices(phase) if choice['id'] == session.last_choice)
        view.update(stage='feedback', title='نراجع اختيارك',
                    feedback={'correct': event.outcome == 'correct', 'text': content.FEEDBACK[phase][session.last_choice],
                              'chosen_label': chosen})
    elif core.state == 'done':
        view.update(stage='summary', title='خلصت التجربة', summary=_summary(core, scope))
    else:
        raise AlphaError('service_unavailable', 503)
    return view


def start(old_cookie):
    global _next_revision
    with _lock:
        started = monotonic()
        _prune(started)
        previous = _find(old_cookie)
        if previous is None and len(_sessions) >= _SESSION_LIMIT:
            raise AlphaError('session_limit', 429)
        if _next_revision + MAX_ACTIONS > MAX_REVISION:
            raise AlphaError('service_unavailable', 503)
        if previous is not None:
            _checked_scope(previous.core)
        now = _utc_now()
        session_id = f'alpha.{token_hex(16)}'
        core = create_session(session_id=session_id, scope=_scope(session_id), objective_id=content.OBJECTIVE_ID,
                              objective_version=content.VERSION)
        scope = _checked_scope(core)
        core = _step(core, _command(core, scope, now, 'check_access'), scope).session
        core = _step(core, _command(core, scope, now, 'select_explain', query=content.QUERY), scope).session
        session = _Session(core, started + _SESSION_TTL, _next_revision)
        view = _view(session, scope, now)
        cookie = token_hex(32)
        if previous is not None:
            del _sessions[old_cookie]
        _sessions[cookie] = session
        # A held request from another tab must not fit the replacement session.
        _next_revision += _REVISION_STRIDE
        return cookie, view


def state(cookie):
    with _lock:
        session = _require_session(cookie)
        return _view(session, _checked_scope(session.core), _utc_now())


def source(cookie):
    with _lock:
        core = _require_session(cookie).core
        scope = _checked_scope(core)
        if not _source_allowed(core):
            raise AlphaError('source_denied', 403)
        return _source(core, scope, _utc_now())


def reset(cookie):
    with _lock:
        _prune(monotonic())
        session = _find(cookie)
        if session is not None:
            del _sessions[cookie]
            _checked_scope(session.core)


def _advance(session, scope, now, action, choice):
    core = session.core
    commands = []

    def apply(kind, **fields):
        nonlocal core
        command = _command(core, scope, now, kind, **fields)
        result = _step(core, command, scope)
        commands.append(command)
        core = result.session
        return result

    last_choice = None
    if action == 'continue' and core.state == 'explain':
        apply('start_practice', item=content.ITEMS['guided'][0])
    elif action == 'continue' and core.state == 'reflect':
        if len(core.emitted_events) == 1:
            apply('reflect_next', target_state='select')
            apply('start_practice', item=content.ITEMS['practice'][0])
        else:
            apply('reflect_next', target_state='schedule')
            apply('finish_session')
    elif action == 'hint' and core.state == 'practice' and not core.emitted_events:
        apply('request_hint')
    elif action == 'answer' and core.state in ('practice', 'guided'):
        phase = 'practice' if core.emitted_events else 'guided'
        item, rubric = content.ITEMS[phase]
        result = apply('submit_answer', item=item, rubric=rubric, submission=f'choice.{choice}')
        if result.grade_decision is None or result.emitted_event is None or result.grade_decision.needs_human_review:
            raise AlphaError('service_unavailable', 503)
        last_choice = choice
    else:
        raise AlphaError('invalid_action', 409)
    return core, last_choice, tuple(commands)


def act(cookie, revision, command_id, action, choice):
    with _lock:
        session = _require_session(cookie)
        scope = _checked_scope(session.core)
        now = _utc_now()
        prior = session.receipts.get(command_id)
        if prior is not None:
            if (revision, action, choice) != (prior.revision, prior.action, prior.choice):
                raise AlphaError('conflicting_command', 409)
            for command in prior.commands:
                if not _step(session.core, command, scope).replayed:
                    raise AlphaError('service_unavailable', 503)
            return _view(session, scope, now)
        if revision != session.revision:
            raise AlphaError('stale_revision', 409)
        if len(session.receipts) >= MAX_ACTIONS:
            raise AlphaError('action_limit', 429)
        core, last_choice, commands = _advance(session, scope, now, action, choice)
        receipt = _Receipt(revision, action, choice, commands)
        updated = replace(session, core=core, last_choice=last_choice, revision=revision + 1,
                          receipts={**session.receipts, command_id: receipt})
        view = _view(updated, scope, now)
        _sessions[cookie] = updated
        return view
