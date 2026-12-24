"""Compose the existing tutoring core for one allowlisted, synthetic lesson per browser session (AUTH-056, AUTH-057).

AUTH-058: every graded answer also appends one `AttemptEvidence` record. The learner summary is built only
from those records; the core `evidence_class` is never read for anything the learner sees.
"""

from contextlib import contextmanager
from contextvars import ContextVar
import hashlib
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
import re
from secrets import randbits, token_hex
from threading import Lock
from time import monotonic

from modules.access import policy
from modules.learning.ledger import LedgerError, LedgerScope, project_objective_mastery
from modules.retrieval.preflight import RetrievalError, resolve_citation
from modules.tutoring.state_machine import (
    MAX_HINTS_PER_ITEM, TutorCommand, TutorError, TutorScope, TutorSession, create_session, step_session,
)

from . import lessons
from .lessons.types import CHOICE_IDS, NUMERIC_MAX_CHARS
from .responder import OfflineGroundedResponder, _boundary_reply

_SESSION_LIMIT = 20
_SESSION_TTL = 30 * 60
MAX_ACTIONS = 32
MAX_ASKS = 6
_EXPLANATION_SUGGESTIONS = {
    ('fractions-same-denominator', 1): ('المقام معناه إيه؟', 'ليه بنسيب المقام زي ما هو؟'),
    ('melting-mass', 3): ('يعني إيه تغيّر فيزيائي؟', 'لما التلج يسيح بيبقى مادة جديدة؟'),
}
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


SUPPORT_CATEGORIES = ('hint', 'tutor_question', 'hint_and_tutor', 'after_explanation', 'fresh_unassisted')
# Summary row name for each item phase (AUTH-058 §4).
ROW_FOR_PHASE = {'guided': 'first', 'transfer': 'transfer', 'practice': 'practice', 'reason': 'reason'}
_ITEM_TOTALS = tuple(sorted({len(shape) for shape in lessons.PHASE_SHAPES}))   # (2, 3, 4)


@dataclass(frozen=True, slots=True)
class AttemptEvidence:
    """One graded answer as the alpha records it (AUTH-058 §4). Preserved by the optional synthetic saved-progress store."""

    position: int
    phase: str
    item_id: str
    item_version: int
    correct: bool
    hints_used: int
    answer_revealed: bool
    prior_teaching: bool                          # always True: the explanation stage precedes item 1
    prior_feedback_seen: bool                     # any corrective feedback shown earlier in this run
    prior_feedback_reveals_item_answer: bool      # earlier feedback states or eliminates THIS item's answer
    answered_before_in_this_browser_session: bool
    source_available_at_submit: bool
    novelty: str                                  # 'new_situation' | 'taught_situation'
    support: str                                  # one of SUPPORT_CATEGORIES
    tutor_questions_used: int = 0


def support(novelty, hints_used, answer_revealed, prior_feedback_reveals_item_answer, answered_before,
            tutor_questions_used=0):
    """The founder's support rule (AUTH-058 §1, §4 + grounded tutor PoC §3). The same whether right or wrong."""
    if hints_used > 0 and tutor_questions_used > 0:
        return 'hint_and_tutor'
    if hints_used > 0:
        return 'hint'
    if tutor_questions_used > 0:
        return 'tutor_question'
    if (novelty == 'new_situation' and answer_revealed is False and prior_feedback_reveals_item_answer is False
            and answered_before is False):
        return 'fresh_unassisted'
    return 'after_explanation'


@dataclass(frozen=True, slots=True)
class _Session:
    lesson: lessons.Lesson | None
    core: TutorSession | None
    expires_at: float
    revision: int
    nav_screen: str | None = None
    last_answer: tuple[str, str] | None = None   # (feedback key, chosen label) of the last graded answer
    receipts: dict[str, _Receipt] = field(default_factory=dict)
    evidence: tuple[AttemptEvidence, ...] = ()
    pending_hints: int = 0                        # hints granted on the current item, counted by the service
    answered_before: frozenset[tuple[str, int]] = frozenset()   # (item_id, version) answered in this browser session
    last_tutor_reply: dict | None = None
    ask_count: int = 0
    tutor_questions_in_explanation: int = 0
    tutor_questions_during_item: int = 0


_sessions: dict[str, _Session] = {}
_execution_adapter = ContextVar("alpha_execution_adapter", default=None)



@contextmanager
def _using_adapter(adapter):
    if _execution_adapter.get() is not None:
        raise AlphaError('service_unavailable', 503)
    token = _execution_adapter.set(adapter)
    try:
        yield
    finally:
        _execution_adapter.reset(token)


def _store():
    from .progress_store import active_store
    adapter = _execution_adapter.get()
    return adapter if adapter is not None else active_store(_sessions)


@contextmanager
def _operation():
    # Store writes and replacement cookies become observable only after commit.
    with _lock:
        try:
            with _store().operation():
                yield
        except AlphaError:
            raise
        except Exception:
            raise AlphaError('service_unavailable', 503) from None


def _allocate_revision():
    global _next_revision
    from .progress_store import durable_enabled
    if _execution_adapter.get() is not None:
        return _store().allocate_revision(stride=_REVISION_STRIDE, maximum=MAX_REVISION, actions=MAX_ACTIONS)
    if durable_enabled():
        return _store().allocate_revision(stride=_REVISION_STRIDE, maximum=MAX_REVISION, actions=MAX_ACTIONS)
    if _next_revision + MAX_ACTIONS > MAX_REVISION:
        raise AlphaError('service_unavailable', 503)
    value = _next_revision
    _next_revision += _REVISION_STRIDE
    return value

def _utc_now():
    return datetime.now(timezone.utc)


def _scope(session_id, lesson):
    adapter = _execution_adapter.get()
    if adapter is not None:
        return adapter.scope(session_id, lesson)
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
    _store().prune(now)


def _find(cookie):
    if type(cookie) is str and _COOKIE.fullmatch(cookie):
        return _store().get(cookie)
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
    return (
        core.state in ('practice', 'guided') and not core.emitted_events
        and core.active_attempt_hints < min(len(entry.hints), MAX_HINTS_PER_ITEM)
    )


def _expected_context(entry, position):
    """(novelty, prior_feedback_reveals_item_answer) for an item at a lesson position (AUTH-058 §4).

    The transfer's False is a content claim backed by the sequence test and the content review; for every other
    later item True is a conservative over-approximation."""
    novelty = 'new_situation' if entry.phase == 'transfer' else 'taught_situation'
    return novelty, position >= 1 and entry.phase != 'transfer'


def _record_matches(record, event, position, entry):
    """A record must agree with its core event and lesson position, and its support must recompute from them;
    otherwise the summary fails closed."""
    if type(record) is not AttemptEvidence:
        return False
    novelty, reveals = _expected_context(entry, position)
    return (
        record.position == position and record.phase == entry.phase
        and record.novelty == novelty and record.prior_feedback_reveals_item_answer is reveals
        and record.support == support(novelty, record.hints_used, False, reveals,
                                      record.answered_before_in_this_browser_session, record.tutor_questions_used)
        and (record.item_id, record.item_version) == (event.item_id, event.item_version)
        == (entry.item['id'], entry.item['version'])
        and record.hints_used == event.hints_used and record.tutor_questions_used >= 0
        and record.correct is (event.outcome == 'correct')
        and record.answer_revealed is False and event.answer_revealed is False
        and event.evidence_class not in ('exposed', 'ambiguous')
        and record.support in SUPPORT_CATEGORIES
        and not (record.support == 'fresh_unassisted' and record.source_available_at_submit)
    )


def _summary(session, scope):
    core = session.core
    events = core.emitted_events
    evidence = session.evidence
    try:
        projection = project_objective_mastery(
            events, scope=LedgerScope(**asdict(scope)),
            objective_id=core.objective_id, objective_version=core.objective_version,
        )
    except LedgerError:
        raise AlphaError('service_unavailable', 503) from None
    items = session.lesson.items
    total = len(items)
    # The projection is an integrity count only (AUTH-058 §4); none of its fields reach the learner.
    if (
        total not in _ITEM_TOTALS or len(events) != total or len(evidence) != total
        or projection.applied_event_count != total
        or projection.independent_count + projection.assisted_count != total
        or not all(_record_matches(record, event, position, entry)
                   for position, (record, event, entry) in enumerate(zip(evidence, events, items)))
    ):
        raise AlphaError('service_unavailable', 503)
    rows = [ROW_FOR_PHASE[record.phase] for record in evidence]
    summary = {row: {'correct': record.correct,
                     'assisted': (record.hints_used > 0) or (record.tutor_questions_used > 0)}
               for row, record in zip(rows, evidence)}
    summary['note'] = session.lesson.summary_note
    summary['support'] = {row: record.support for row, record in zip(rows, evidence)}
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


def _lesson_ref(lesson):
    return {'id': lesson.lesson_id, 'title': lesson.title, 'subject': lesson.subject, 'art': lesson.art}


def _nav_view(screen, lesson):
    return {'stage': screen, 'lesson': _lesson_ref(lesson) if lesson is not None else None}


def _help_state(session):
    """Project available help from live server state without exposing assessment metadata."""
    unavailable = {'mode': 'unavailable', 'remaining_hints': 0, 'suggestions': []}
    if len(session.receipts) >= MAX_ACTIONS or session.ask_count >= MAX_ASKS:
        return unavailable
    core, lesson = session.core, session.lesson
    if core is None or lesson is None:
        return unavailable
    if core.state == 'explain':
        suggestions = _EXPLANATION_SUGGESTIONS.get((lesson.lesson_id, lesson.version), ())
        if not suggestions:
            return unavailable
        return {'mode': 'explanation', 'remaining_hints': 0, 'suggestions': list(suggestions)}
    if core.state in ('practice', 'guided') and not core.emitted_events:
        entry = _current_item(lesson, core)
        remaining = max(0, min(len(entry.hints), MAX_HINTS_PER_ITEM) - core.active_attempt_hints)
        return {'mode': 'hint' if remaining else 'exhausted', 'remaining_hints': remaining, 'suggestions': []}
    return unavailable



def _validated_reply(session, scope, now):
    reply = session.last_tutor_reply
    if reply is None:
        return None
    from . import responder
    if (type(reply) is not dict or set(reply) != {'kind', 'responder_mode', 'text', 'citations'}
            or reply['responder_mode'] != 'scripted_offline'):
        raise AlphaError('source_unavailable', 503)
    if reply['kind'] == 'unsupported_boundary':
        if reply != _boundary_reply().to_dict():
            raise AlphaError('source_unavailable', 503)
        return reply
    core, lesson = session.core, session.lesson
    if reply['kind'] == 'grounded_answer' and core.state == 'explain':
        text = {'fractions-same-denominator': responder._FRACTIONS_EXPLAIN_REPLY,
                'melting-mass': responder._MELTING_EXPLAIN_REPLY}.get(lesson.lesson_id)
    elif reply['kind'] == 'guided_step' and core.state in ('practice', 'guided') and not core.emitted_events:
        entry = _current_item(lesson, core)
        text = entry.hints[:core.active_attempt_hints] if 0 < core.active_attempt_hints <= len(entry.hints) else ()
    else:
        text = None
    allowed_texts = (text,) if isinstance(text, str) else text or ()
    if reply['text'] not in allowed_texts or type(reply['citations']) is not list or not 1 <= len(reply['citations']) <= 3:
        raise AlphaError('source_unavailable', 503)
    for cited in reply['citations']:
        if type(cited) is not dict or set(cited) != {'material_id', 'material_version', 'anchor', 'title', 'excerpt'}:
            raise AlphaError('source_unavailable', 503)
        references = [ref for ref in core.last_citations if
                      (ref.material_id, ref.material_version, ref.anchor) ==
                      (cited['material_id'], cited['material_version'], cited['anchor'])]
        if len(references) != 1 or type(cited['material_version']) is not int:
            raise AlphaError('source_unavailable', 503)
        try:
            resolved = resolve_citation(lesson.bundle, scope.to_retrieval_scope(), references[0], now=now)
        except RetrievalError:
            raise AlphaError('source_unavailable', 503) from None
        if cited['title'] != lesson.source_title or cited['excerpt'] != resolved.original_text:
            raise AlphaError('source_unavailable', 503)
    return reply

def _view(session, scope, now):
    core, lesson = session.core, session.lesson
    show_source = _source_allowed(core)
    # Recheck the lesson's backing rights even when the current item hides the citation.
    source = _source(lesson, core, scope, now)
    view = {'revision': session.revision,
            'lesson': _lesson_ref(lesson),
            'lesson_title': lesson.title, 'body': None, 'source_available': show_source,
            'question': None, 'feedback': None, 'summary': None,
            'tutor_reply': _validated_reply(session, scope, now), 'help': _help_state(session)}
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



def _initial_session(lesson, *, started, revision, answered_before=frozenset()):
    """Shared deterministic initialization; callers own storage/authorization transactions."""
    now = _utc_now()
    session_id = f'alpha.{token_hex(16)}'
    core = create_session(session_id=session_id, scope=_scope(session_id, lesson), objective_id=lesson.objective_id,
                          objective_version=lesson.objective_version)
    session = _Session(lesson, core, started + _SESSION_TTL, revision, answered_before=answered_before)
    scope = _checked_scope(session)
    core = _step(lesson, core, _command(core, scope, now, 'check_access'), scope).session
    core = _step(lesson, core, _command(core, scope, now, 'select_explain', query=lesson.query), scope).session
    return replace(session, core=core)

def start(old_cookie, lesson_id):
    global _next_revision
    with _operation():
        started = monotonic()
        _prune(started)
        previous = _find(old_cookie)
        if previous is None and _store().count() >= _SESSION_LIMIT:
            raise AlphaError('session_limit', 429)
        lesson = lessons.get(lesson_id)
        if lesson is None:
            raise AlphaError('invalid_request', 400)
        answered_before = frozenset()
        if previous is not None:
            if previous.core is not None:
                _checked_scope(previous)
            # Starting again in the same browser session retains prior answer exposure.
            answered_before = previous.answered_before | {
                (record.item_id, record.item_version) for record in previous.evidence}
        now = _utc_now()
        session = _initial_session(lesson, started=started, revision=_allocate_revision(), answered_before=answered_before)
        scope = _checked_scope(session)
        view = _view(session, scope, now)
        cookie = token_hex(32)
        if previous is not None:
            _store().delete(old_cookie)
        _store().put(cookie, session)
        # A held request from another tab must not fit the replacement session.
        return cookie, view


def navigate(old_cookie, screen, lesson_id=None):
    global _next_revision
    with _operation():
        started = monotonic()
        _prune(started)
        if screen not in ('picker', 'intro'):
            raise AlphaError('invalid_request', 400)
        lesson = lessons.get(lesson_id) if screen == 'intro' else None
        if (screen == 'intro' and lesson is None) or (screen == 'picker' and lesson_id is not None):
            raise AlphaError('invalid_request', 400)
        previous = _find(old_cookie)
        if previous is not None:
            if previous.core is not None:
                _checked_scope(previous)
            answered_before = previous.answered_before | {
                (record.item_id, record.item_version) for record in previous.evidence}
            updated = _Session(
                lesson=lesson, core=None, expires_at=previous.expires_at, revision=_allocate_revision(),
                nav_screen=screen, answered_before=answered_before,
            )
            _store().put(old_cookie, updated)
            return old_cookie, _nav_view(screen, lesson)
        if screen == 'picker':
            return None, _nav_view('picker', None)
        if _store().count() >= _SESSION_LIMIT:
            raise AlphaError('session_limit', 429)
        cookie = token_hex(32)
        new_session = _Session(
            lesson=lesson, core=None, expires_at=started + _SESSION_TTL, revision=_allocate_revision(),
            nav_screen='intro',
        )
        _store().put(cookie, new_session)
        return cookie, _nav_view('intro', lesson)


def state(cookie):
    with _operation():
        session = _require_session(cookie)
        if session.core is None:
            return _nav_view(session.nav_screen, session.lesson)
        return _view(session, _checked_scope(session), _utc_now())


def source(cookie):
    with _operation():
        session = _require_session(cookie)
        if session.core is None:
            raise AlphaError('source_denied', 403)
        scope = _checked_scope(session)
        if not _source_allowed(session.core):
            raise AlphaError('source_denied', 403)
        return _source(session.lesson, session.core, scope, _utc_now())


def reset(cookie):
    with _operation():
        _prune(monotonic())
        session = _find(cookie)
        if session is not None:
            _store().delete(cookie)
            if session.core is not None:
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


def _attempt_evidence(session, entry, position, source_available, result):
    """Build the record for one graded answer from this submit's core event and grade decision (AUTH-058 §4)."""
    event, decision = result.emitted_event, result.grade_decision
    if (
        event.hints_used != session.pending_hints or event.answer_revealed is not False
        or (event.item_id, event.item_version) != (decision.item_id, decision.item_version)
        or (event.item_id, event.item_version) != (entry.item['id'], entry.item['version'])
        or event.evidence_class in ('exposed', 'ambiguous') or decision.outcome == 'pending_review'
    ):
        raise AlphaError('service_unavailable', 503)
    novelty, reveals = _expected_context(entry, position)
    answered = (event.item_id, event.item_version) in session.answered_before
    tutor_questions = session.tutor_questions_during_item
    category = support(novelty, event.hints_used, event.answer_revealed, reveals, answered, tutor_questions)
    if category == 'fresh_unassisted' and source_available:
        raise AlphaError('service_unavailable', 503)
    return AttemptEvidence(
        position=position, phase=entry.phase, item_id=event.item_id, item_version=event.item_version,
        correct=decision.outcome == 'correct', hints_used=event.hints_used, answer_revealed=event.answer_revealed,
        prior_teaching=True, prior_feedback_seen=position >= 1, prior_feedback_reveals_item_answer=reveals,
        answered_before_in_this_browser_session=answered, source_available_at_submit=source_available,
        novelty=novelty, support=category, tutor_questions_used=tutor_questions,
    )


def _advance(session, scope, now, action, choice, value):
    """Apply one learner action; return the session fields to replace. Nothing is stored if this raises."""
    core, lesson = session.core, session.lesson
    commands = []
    evidence, pending_hints = session.evidence, session.pending_hints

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
        pending_hints = 0
    elif action == 'continue' and core.state == 'reflect':
        if len(core.emitted_events) < len(lesson.items):
            apply('reflect_next', target_state='select')
            apply('start_practice', item=lesson.items[len(core.emitted_events)].item)
            pending_hints = 0
        else:
            apply('reflect_next', target_state='schedule')
            apply('finish_session')
    elif action == 'hint' and _hint_allowed(core, lesson.items[0]):
        apply('request_hint')
        pending_hints += 1
    elif action == 'answer' and core.state in ('practice', 'guided'):
        entry = _current_item(lesson, core)
        position = len(core.emitted_events)
        source_available = _source_allowed(core)   # read before the submit rebinds core
        submission = _graded_submission(entry, choice, value)
        result = apply('submit_answer', item=entry.item, rubric=entry.rubric, submission=submission)
        decision = result.grade_decision
        if decision is None or result.emitted_event is None or decision.needs_human_review:
            raise AlphaError('service_unavailable', 503)
        evidence = (*evidence, _attempt_evidence(session, entry, position, source_available, result))
        pending_hints = 0
        last_answer = _answer_label(entry, choice, value, decision)
    else:
        raise AlphaError('invalid_action', 409)
    clear_tutor = action in ('continue', 'answer')
    return {
        'core': core,
        'last_answer': last_answer,
        'evidence': evidence,
        'pending_hints': pending_hints,
        'last_tutor_reply': None if clear_tutor else session.last_tutor_reply,
        'tutor_questions_during_item': 0 if clear_tutor else session.tutor_questions_during_item,
    }, tuple(commands)


def act(cookie, revision, command_id, action, choice, value=None):
    with _operation():
        session = _require_session(cookie)
        if session.core is None:
            raise AlphaError('invalid_action', 409)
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
        fields, commands = _advance(session, scope, now, action, choice, value)
        receipt = _Receipt(revision, action, choice, value, commands)
        updated = replace(session, **fields, revision=revision + 1, receipts={**session.receipts, command_id: receipt})
        view = _view(updated, scope, now)
        _store().put(cookie, updated)
        return view


def ask(cookie, revision, command_id, query):
    with _operation():
        session = _require_session(cookie)
        if session.core is None:
            raise AlphaError('invalid_action', 409)
        scope = _checked_scope(session)
        now = _utc_now()
        prior = session.receipts.get(command_id)
        if prior is not None:
            if (revision, 'ask', None, hashlib.sha256(query.encode('utf-8')).hexdigest()) != (prior.revision, prior.action, prior.choice, prior.value):
                raise AlphaError('conflicting_command', 409)
            for command in prior.commands:
                if not _step(session.lesson, session.core, command, scope).replayed:
                    raise AlphaError('service_unavailable', 503)
            return _view(session, scope, now)
        if revision != session.revision:
            raise AlphaError('stale_revision', 409)
        if len(session.receipts) >= MAX_ACTIONS or session.ask_count >= MAX_ASKS:
            raise AlphaError('action_limit', 429)
        core = session.core
        if not (core.state == 'explain' or (core.state in ('practice', 'guided') and not core.emitted_events)):
            raise AlphaError('invalid_action', 409)
        try:
            reply = OfflineGroundedResponder().respond(session.lesson, scope, core, query, now=now).to_dict()
        except RetrievalError as exc:
            if str(exc) in ('access_denied', 'citation_denied'):
                raise AlphaError('scope_denied', 403) from None
            raise AlphaError('source_unavailable', 503) from None
        fields, commands = {}, ()
        if core.state in ('practice', 'guided') and reply['kind'] != 'unsupported_boundary':
            entry = _current_item(session.lesson, core)
            if reply['kind'] == 'guided_step' and _hint_allowed(core, entry):
                # The responder classifies supported queries and verifies sources. The core
                # grants assistance; only the next authored hint supplies assessment text.
                fields, commands = _advance(session, scope, now, 'hint', None, None)
                reply = {**reply, 'text': entry.hints[core.active_attempt_hints]}
            else:
                reply = _boundary_reply().to_dict()
        supported = reply['kind'] != 'unsupported_boundary'
        in_explanation = session.tutor_questions_in_explanation + (
            1 if supported and core.state == 'explain' else 0
        )
        during_item = session.tutor_questions_during_item + (
            1 if supported and core.state != 'explain' else 0
        )
        receipt = _Receipt(revision, 'ask', None, hashlib.sha256(query.encode('utf-8')).hexdigest(), commands)
        updated = replace(
            session,
            **{key: value for key, value in fields.items()
               if key not in ('last_tutor_reply', 'tutor_questions_during_item')},
            last_tutor_reply=reply,
            ask_count=session.ask_count + 1,
            tutor_questions_in_explanation=in_explanation,
            tutor_questions_during_item=during_item,
            revision=revision + 1,
            receipts={**session.receipts, command_id: receipt},
        )
        view = _view(updated, scope, now)
        _store().put(cookie, updated)
        return view
