"""Compose the existing tutoring core for one allowlisted, synthetic lesson per browser session (AUTH-056, AUTH-057)."""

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

from . import lessons
from .lessons.types import CHOICE_IDS, NUMERIC_MAX_CHARS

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
    value: str | None
    commands: tuple[TutorCommand, ...]


@dataclass(frozen=True, slots=True)
class _Session:
    lesson: lessons.Lesson
    core: TutorSession
    expires_at: float
    revision: int
    last_answer: tuple[str, str] | None = None   # (feedback key, chosen label) of the last graded answer
    receipts: dict[str, _Receipt] = field(default_factory=dict)


_sessions: dict[str, _Session] = {}


def _utc_now():
    return datetime.now(timezone.utc)


def _scope(session_id, lesson):
    return TutorScope(
        tenant_id='fixture.alpha', learner_id=f'learner.{session_id}',
        edition_id=lesson.edition_id, edition_version=lesson.version, role='learner', purpose='tutoring',
        actor_active=True, member_active=True, tenant_matches=True, learner_active=True,
        relationship_valid=True, consent_valid=True, enrollment_valid=True, entitlement_valid=True,
        course_active=True, edition_active=True,
    )


def _checked_scope(session):
    core = session.core
    scope = _scope(core.session_id, session.lesson)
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


def _step(lesson, core, command, scope):
    try:
        return step_session(core, command, scope=scope, bundle=lesson.bundle)
    except TutorError as exc:
        if str(exc) == 'retrieval_denied':
            raise AlphaError('source_unavailable', 503) from None
        if str(exc) in ('access_denied', 'scope_mismatch', 'invalid_actor'):
            raise AlphaError('scope_denied', 403) from None
        raise AlphaError('service_unavailable', 503) from None


def _source(lesson, core, scope, now):
    if core.last_grounded is not True or len(core.last_citations) != 1:
        raise AlphaError('source_unavailable', 503)
    try:
        citation = resolve_citation(lesson.bundle, scope.to_retrieval_scope(), core.last_citations[0], now=now)
    except RetrievalError:
        raise AlphaError('source_unavailable', 503) from None
    return {'title': lesson.source_title, 'text': citation.original_text,
            'version': citation.citation.material_version, 'provenance': 'original-authored'}


def _source_allowed(core):
    return core.state in ('explain', 'done') or (
        core.state in ('practice', 'guided', 'reflect')
        and (not core.emitted_events or (core.state == 'reflect' and len(core.emitted_events) == 1))
    )


def _current_item(lesson, core):
    """The item being answered: its index is the number of graded events so far (AUTH-057)."""
    index = len(core.emitted_events)
    if index >= len(lesson.items):
        raise AlphaError('service_unavailable', 503)
    return lesson.items[index]


def _choices(entry):
    return [{'id': option['id'].removeprefix('choice.'), 'label': option['text']} for option in entry.item['options']]


def _hint_allowed(core, entry):
    return core.state in ('practice', 'guided') and not core.emitted_events and core.active_attempt_hints < len(entry.hints)


def _summary(session, scope):
    core = session.core
    events = core.emitted_events
    try:
        projection = project_objective_mastery(
            events, scope=LedgerScope(**asdict(scope)),
            objective_id=core.objective_id, objective_version=core.objective_version,
        )
    except LedgerError:
        raise AlphaError('service_unavailable', 503) from None
    total = len(session.lesson.items)
    if (
        total not in (2, 3) or len(events) != total or projection.applied_event_count != total
        or projection.independent_count + projection.assisted_count != total
    ):
        raise AlphaError('service_unavailable', 503)

    def attempt(event):
        return {'correct': event.outcome == 'correct', 'assisted': event.evidence_class == 'assisted'}

    summary = {'first': attempt(events[0]), 'practice': attempt(events[1])}
    if total == 3:
        summary['reason'] = attempt(events[2])
    summary['note'] = session.lesson.summary_note
    return summary


def _question(core, entry):
    revealed = min(core.active_attempt_hints, len(entry.hints))
    numeric = entry.answer_kind == 'numeric'
    return {
        'phase': entry.phase, 'prompt': entry.item['prompt'], 'answer_kind': entry.answer_kind,
        'choices': None if numeric else _choices(entry),
        'input': {'label': entry.input_label, 'max_length': NUMERIC_MAX_CHARS} if numeric else None,
        'hint_allowed': _hint_allowed(core, entry), 'hint_limit': len(entry.hints),
        'hints': list(entry.hints[:revealed]), 'hint_used': core.active_attempt_hints > 0,
    }


def _view(session, scope, now):
    core, lesson = session.core, session.lesson
    show_source = _source_allowed(core)
    # Recheck the lesson's backing rights even when the current item hides the citation.
    source = _source(lesson, core, scope, now)
    view = {'revision': session.revision,
            'lesson': {'id': lesson.lesson_id, 'title': lesson.title, 'subject': lesson.subject, 'art': lesson.art},
            'lesson_title': lesson.title, 'body': None, 'source_available': show_source,
            'question': None, 'feedback': None, 'summary': None}
    if core.state == 'explain':
        view.update(stage='explanation', title=lesson.explanation_title, body=source['text'])
    elif core.state in ('practice', 'guided'):
        entry = _current_item(lesson, core)
        view.update(stage='question', title=entry.title, question=_question(core, entry))
    elif (core.state == 'reflect' and session.last_answer is not None
          and 0 < len(core.emitted_events) <= len(lesson.items)):
        entry = lesson.items[len(core.emitted_events) - 1]
        event = core.emitted_events[-1]
        key, chosen = session.last_answer
        view.update(stage='feedback', title='نراجع اختيارك' if entry.answer_kind == 'choice' else 'نراجع إجابتك',
                    feedback={'correct': event.outcome == 'correct', 'text': entry.feedback[key],
                              'chosen_label': chosen, 'answer_kind': entry.answer_kind,
                              'has_next': len(core.emitted_events) < len(lesson.items)})
    elif core.state == 'done':
        view.update(stage='summary', title='خلصت التجربة', summary=_summary(session, scope))
    else:
        raise AlphaError('service_unavailable', 503)
    return view


def lesson_list():
    """Public picker fields only: no item, rubric, hint, answer or feedback data."""
    return {'lessons': [{
        'id': lesson.lesson_id, 'title': lesson.title, 'subject': lesson.subject, 'summary': lesson.summary,
        'intro_title': lesson.intro_title, 'intro_body': lesson.intro_body, 'art': lesson.art,
        'review': {'status': lesson.review.status,
                   'ai_reviewed': any(reviewer.kind == 'ai' for reviewer in lesson.review.reviewers),
                   'educator_reviewed': lesson.review.educator_reviewed,
                   'native_speaker_reviewed': lesson.review.native_speaker_reviewed},
    } for lesson in lessons.LESSONS.values()]}


def start(old_cookie, lesson_id):
    global _next_revision
    with _lock:
        started = monotonic()
        _prune(started)
        previous = _find(old_cookie)
        if previous is None and len(_sessions) >= _SESSION_LIMIT:
            raise AlphaError('session_limit', 429)
        if _next_revision + MAX_ACTIONS > MAX_REVISION:
            raise AlphaError('service_unavailable', 503)
        lesson = lessons.get(lesson_id)
        if lesson is None:
            raise AlphaError('invalid_request', 400)
        if previous is not None:
            _checked_scope(previous)
        now = _utc_now()
        session_id = f'alpha.{token_hex(16)}'
        core = create_session(session_id=session_id, scope=_scope(session_id, lesson), objective_id=lesson.objective_id,
                              objective_version=lesson.objective_version)
        session = _Session(lesson, core, started + _SESSION_TTL, _next_revision)
        scope = _checked_scope(session)
        core = _step(lesson, core, _command(core, scope, now, 'check_access'), scope).session
        core = _step(lesson, core, _command(core, scope, now, 'select_explain', query=lesson.query), scope).session
        session = replace(session, core=core)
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
        return _view(session, _checked_scope(session), _utc_now())


def source(cookie):
    with _lock:
        session = _require_session(cookie)
        scope = _checked_scope(session)
        if not _source_allowed(session.core):
            raise AlphaError('source_denied', 403)
        return _source(session.lesson, session.core, scope, _utc_now())


def reset(cookie):
    with _lock:
        _prune(monotonic())
        session = _find(cookie)
        if session is not None:
            del _sessions[cookie]
            _checked_scope(session)


def _graded_submission(entry, choice, value):
    """Map exactly one answer field to the grader submission; a field of the wrong kind is a bad request."""
    if entry.answer_kind == 'choice':
        option_ids = [option['id'] for option in entry.item['options']]
        if value is not None or choice not in CHOICE_IDS or f'choice.{choice}' not in option_ids:
            raise AlphaError('invalid_request', 400)
        return f'choice.{choice}'
    if choice is not None or type(value) is not str or not value.strip() or len(value) > NUMERIC_MAX_CHARS:
        raise AlphaError('invalid_request', 400)
    return value


def _answer_label(entry, choice, value, decision):
    if entry.answer_kind == 'choice':
        label = next(option['text'] for option in entry.item['options'] if option['id'] == f'choice.{choice}')
        return choice, label
    if decision.reason_code == 'numeric_unparseable':
        key = 'unparseable'
    else:
        key = 'correct' if decision.outcome == 'correct' else 'incorrect'
    return key, value.strip()


def _advance(session, scope, now, action, choice, value):
    core, lesson = session.core, session.lesson
    commands = []

    def apply(kind, **fields):
        nonlocal core
        command = _command(core, scope, now, kind, **fields)
        result = _step(lesson, core, command, scope)
        commands.append(command)
        core = result.session
        return result

    last_answer = None
    if action == 'continue' and core.state == 'explain':
        apply('start_practice', item=lesson.items[0].item)
    elif action == 'continue' and core.state == 'reflect':
        if len(core.emitted_events) < len(lesson.items):
            apply('reflect_next', target_state='select')
            apply('start_practice', item=lesson.items[len(core.emitted_events)].item)
        else:
            apply('reflect_next', target_state='schedule')
            apply('finish_session')
    elif action == 'hint' and _hint_allowed(core, lesson.items[0]):
        apply('request_hint')
    elif action == 'answer' and core.state in ('practice', 'guided'):
        entry = _current_item(lesson, core)
        submission = _graded_submission(entry, choice, value)
        result = apply('submit_answer', item=entry.item, rubric=entry.rubric, submission=submission)
        decision = result.grade_decision
        if decision is None or result.emitted_event is None or decision.needs_human_review:
            raise AlphaError('service_unavailable', 503)
        last_answer = _answer_label(entry, choice, value, decision)
    else:
        raise AlphaError('invalid_action', 409)
    return core, last_answer, tuple(commands)


def act(cookie, revision, command_id, action, choice, value=None):
    with _lock:
        session = _require_session(cookie)
        scope = _checked_scope(session)
        now = _utc_now()
        prior = session.receipts.get(command_id)
        if prior is not None:
            if (revision, action, choice, value) != (prior.revision, prior.action, prior.choice, prior.value):
                raise AlphaError('conflicting_command', 409)
            for command in prior.commands:
                if not _step(session.lesson, session.core, command, scope).replayed:
                    raise AlphaError('service_unavailable', 503)
            return _view(session, scope, now)
        if revision != session.revision:
            raise AlphaError('stale_revision', 409)
        if len(session.receipts) >= MAX_ACTIONS:
            raise AlphaError('action_limit', 429)
        core, last_answer, commands = _advance(session, scope, now, action, choice, value)
        receipt = _Receipt(revision, action, choice, value, commands)
        updated = replace(session, core=core, last_answer=last_answer, revision=revision + 1,
                          receipts={**session.receipts, command_id: receipt})
        view = _view(updated, scope, now)
        _sessions[cookie] = updated
        return view
