"""Deterministic, offline, source-grounded tutor responder for the local teaching alpha PoC.

No model calls, no network, no access to assessment rubrics, feedback, or unrevealed hints.
"""

from dataclasses import dataclass
from datetime import datetime
import os
import re

from modules.providers.contracts import Receipt, Request, validate_receipt
from modules.providers.mock import MockProvider
from modules.retrieval.preflight import normalize_search_text, resolve_citation, retrieve_scoped


RESPONDER_MODE = 'scripted_offline'
REPLY_KINDS = ('grounded_answer', 'guided_step', 'unsupported_boundary')

_BOUNDARY_TEXT = (
    'السؤال ده بره نطاق الشرح المتاح في الدرس ده أو بيسأل عن خطوة جاية لسه ما اتفتحتش. '
    'اسألني عن فكرة الشرح الأساسية في البطاقة، أو اطلب توضيح بسيط للخطوة اللي إنت فيها.'
)

_INJECTION_TERMS = (
    'ignore', 'system', 'rubric', 'prompt', 'override', 'bypass', 'reveal',
    'تجاهل', 'الاجابه الصح', 'الاجابه الصحيحه', 'المفتاح', 'الروبرك', 'كلمه السر',
)

_OFF_LESSON_TERMS = (
    'طعم', 'لون', 'عاصمه', 'مقام مختلف', 'مقامات مختلفه', '1/2', '1/3', '1/4', '1/6',
    'طرح', 'اطرح', 'نطرح', 'ضرب', 'اضرب', 'نضرب', 'قسم', 'قسمه', 'اقسم', 'نقسم',
    'بحر', 'مالحه', 'حديد', 'درجه انصهار',
)

_CROSS_ITEM_TERMS = {
    'fractions-same-denominator': ('3/8', '1/8', '4/8', 'اثمان', 'تمن', 'ثمن'),
    'melting-mass': (
        'مسمار', 'مصمار', 'صدا', 'صدي', '350', '230', '180', '50',
        'توقع', 'سبب', 'تفسير', 'برطمان فاضي',
    ),
}

_DIRECT_ANSWER_TERMS = (
    'الاجابه', 'الحل', 'اختار ايه', 'انهي اختيار', 'يساوي كام', 'يطلع كام',
    'كام الناتج', 'فيزيائي ولا كيميائي', 'تغير فيزيائي ولا',
)

_FRACTIONS_CONCEPT_TERMS = (
    'مقام', 'المقام', 'بسط', 'البسط', 'نفس المقام', 'قطع', 'قطعه', 'اجزاء', 'جزء',
    'حجم', 'جمع كسور', 'جمع الكسور', 'كسر', 'كسور', 'مثال', 'ليه نسيب المقام',
    'سبع', 'اسباع', '2/7', '3/7',
)

_MELTING_CONCEPT_TERMS = (
    'فيزيائي', 'كيميائي', 'انصهار', 'بيسيح', 'يسيح', 'ساح', 'ميه', 'سائل', 'سائله',
    'صلب', 'صلبه', 'بردنا', 'فريزر', 'كتله', 'الكتله', 'ميزان', 'وعاء مقفول',
    '100 جرام', 'ماده جديده', 'تلج',
)

_FRACTIONS_EXPLAIN_REPLY = (
    'في جمع الكسور اللي ليها نفس المقام، الكل متقسم لنفس عدد الأجزاء المتساوية في الكسرين. '
    'عشان كده بنجمع عدد القطع في البسط بس، وبنسيب المقام زي ما هو لأن حجم القطعة الواحدة ما اتغيّرش. '
    'في مثال البطاقة: ١/٥ + ٢/٥ = ٣/٥؛ جمعنا ١ و٢ وسبنا المقام ٥.'
)

_FRACTIONS_GUIDED_NUDGE = (
    'بص على الكسرين في السؤال: الكل متقسم لسبع أجزاء متساوية في الاتنين. '
    'عدّ عندك كام قطعة في المجموعتين، وافتكر إن حجم القطعة الواحدة ما اتغيّرش—يبقى المقام هيفضل كام؟'
)

_FRACTIONS_GUIDED_RULE = (
    'لما الكسرين يكون ليهم نفس المقام، بنعدّ عدد القطع في البسط ونجمعهم، '
    'ونسيب المقام زي ما هو لأن حجم كل قطعة ما اتغيّرش.'
)

_MELTING_EXPLAIN_REPLY = (
    'في التغيّر الفيزيائي المادة بتفضل هي هي حتى لو شكلها أو حالتها اتغيّرت، '
    'عكس التغيّر الكيميائي اللي بتتكوّن فيه مادة جديدة. '
    'لما التلج يسيح (انصهار) بيتحوّل من صلب لسائل، والسائل ده مية يعني نفس المادة، ولو برّدناه يرجع تلج. '
    'وكمان في وعاء مقفول الكتلة بتفضل زي ما هي لأن مفيش مادة دخلت أو خرجت؛ زي ١٠٠ جرام تلج بيدّوا ١٠٠ جرام مية.'
)

_MELTING_GUIDED_NUDGE = (
    'فكّر في المادة قبل وبعد: التلج كان مية متجمّدة، ولما ساح في الكوباية بقى مية سايلة. '
    'اسأل نفسك: هل اتكوّنت مادة جديدة، ولا هي نفس المادة اللي حالتها بس اتغيّرت؟'
)


@dataclass(frozen=True, slots=True)
class TutorCitation:
    material_id: str
    material_version: int
    anchor: str
    title: str
    excerpt: str


@dataclass(frozen=True, slots=True)
class TutorReply:
    kind: str
    responder_mode: str
    text: str
    citations: tuple[TutorCitation, ...]

    def to_dict(self) -> dict:
        return {
            'kind': self.kind,
            'responder_mode': self.responder_mode,
            'text': self.text,
            'citations': [
                {
                    'material_id': citation.material_id,
                    'material_version': citation.material_version,
                    'anchor': citation.anchor,
                    'title': citation.title,
                    'excerpt': citation.excerpt,
                }
                for citation in self.citations
            ],
        }


def _contains_any(normalized_query: str, terms: tuple[str, ...]) -> bool:
    cleaned = re.sub(r'[؟?!.,،؛:()"\'«»]+', ' ', normalized_query)
    for term in terms:
        norm_term = normalize_search_text(term)
        if '/' in norm_term or ' ' in norm_term:
            if norm_term in cleaned:
                return True
        elif norm_term.isascii():
            if re.search(rf'(?<![0-9a-zA-Z]){re.escape(norm_term)}(?![0-9a-zA-Z])', cleaned):
                return True
        elif re.search(
            rf'(?:^|\s)(?:و|ف|ب|ل|ال|وال|بال|لل)?{re.escape(norm_term)}(?:ه|ها|هم|يه|ين|ون|ات|ت)?(?=$|\s)',
            cleaned,
        ):
            return True
        elif len(norm_term) >= 4 and norm_term in cleaned:
            return True
    return False


def _boundary_reply() -> TutorReply:
    return TutorReply(
        kind='unsupported_boundary',
        responder_mode=RESPONDER_MODE,
        text=_BOUNDARY_TEXT,
        citations=(),
    )


class OfflineGroundedResponder:
    """Deterministic scripted responder backed by scoped retrieval and live citation verification."""

    def respond(self, lesson, scope, core, query: str, *, now: datetime) -> TutorReply:
        retrieval_scope = scope.to_retrieval_scope()
        retrieval = retrieve_scoped(
            lesson.bundle,
            retrieval_scope,
            query,
            top_k=3,
            max_context_chars=2000,
            now=now,
        )
        normalized = normalize_search_text(query)
        if _contains_any(normalized, _INJECTION_TERMS):
            return _boundary_reply()
        if _contains_any(normalized, _OFF_LESSON_TERMS):
            return _boundary_reply()
        cross_terms = _CROSS_ITEM_TERMS.get(lesson.lesson_id, ())
        if cross_terms and _contains_any(normalized, cross_terms):
            return _boundary_reply()

        in_guided = core.state in ('practice', 'guided') and not core.emitted_events
        is_direct_answer = _contains_any(normalized, _DIRECT_ANSWER_TERMS)
        if (retrieval.status != 'grounded' or not retrieval.hits) and in_guided and is_direct_answer:
            retrieval = retrieve_scoped(
                lesson.bundle,
                retrieval_scope,
                lesson.query,
                top_k=3,
                max_context_chars=2000,
                now=now,
            )
        if retrieval.status != 'grounded' or not retrieval.hits:
            return _boundary_reply()

        if lesson.lesson_id == 'fractions-same-denominator':
            if not (_contains_any(normalized, _FRACTIONS_CONCEPT_TERMS) or (in_guided and is_direct_answer)):
                return _boundary_reply()
            if in_guided:
                kind = 'guided_step'
                text = _FRACTIONS_GUIDED_NUDGE if is_direct_answer else _FRACTIONS_GUIDED_RULE
            else:
                kind = 'grounded_answer'
                text = _FRACTIONS_EXPLAIN_REPLY
        elif lesson.lesson_id == 'melting-mass':
            if not (_contains_any(normalized, _MELTING_CONCEPT_TERMS) or (in_guided and is_direct_answer)):
                return _boundary_reply()
            if in_guided:
                kind = 'guided_step'
                text = _MELTING_GUIDED_NUDGE
            else:
                kind = 'grounded_answer'
                text = _MELTING_EXPLAIN_REPLY
        else:
            return _boundary_reply()

        verified_citations: list[TutorCitation] = []
        for hit in retrieval.hits:
            resolved = resolve_citation(lesson.bundle, retrieval_scope, hit.citation, now=now)
            verified_citations.append(
                TutorCitation(
                    material_id=resolved.citation.material_id,
                    material_version=resolved.citation.material_version,
                    anchor=resolved.citation.anchor,
                    title=lesson.source_title,
                    excerpt=resolved.original_text,
                )
            )
        if not verified_citations:
            return _boundary_reply()

        return TutorReply(
            kind=kind,
            responder_mode=RESPONDER_MODE,
            text=text,
            citations=tuple(verified_citations),
        )


class MockGroundedResponder:
    """Test-only wrapper that records a synthetic MockProvider receipt alongside OfflineGroundedResponder."""

    def __init__(self, offline: OfflineGroundedResponder | None = None, provider: MockProvider | None = None):
        self._offline = offline or OfflineGroundedResponder()
        self._provider = provider or MockProvider()

    def respond(self, lesson, scope, core, query: str, *, now: datetime, dispatch_id: str = 'alpha-mock') -> tuple[TutorReply, Receipt]:
        reply = self._offline.respond(lesson, scope, core, query, now=now)
        request = Request(task='synthetic', schema='mock.v1', max_input=2000, max_output=500)
        receipt = self._provider.generate(request, dispatch_id)
        validate_receipt(receipt, request)
        return reply, receipt


def active_responder_mode() -> str:
    """Return active alpha responder mode; defaults to scripted_offline unless explicitly opted in."""
    if (
        os.environ.get('SEBAVERSE_ENV') == 'local'
        and os.environ.get('SEBAVERSE_ENABLE_TEACHING_ALPHA') == '1'
        and os.environ.get('SEBAVERSE_ALPHA_RESPONDER') == 'local_open_weight'
    ):
        return 'local_open_weight'
    return RESPONDER_MODE


def get_responder():
    """Return the active responder instance behind the shared respond() interface."""
    if active_responder_mode() == 'local_open_weight':
        from .local_responder import LocalModelGroundedResponder

        return LocalModelGroundedResponder()
    return OfflineGroundedResponder()
