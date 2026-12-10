"""Offline R069 prompt rendering and preflight budgeting.

Callers supply an approved local counter and its configuration identity. The
prefix digest tracks content changes only. Cache reuse requires separate scope,
version and authorization checks. JSON boundaries preserve fields for inspection.
"""

import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field


@dataclass(frozen=True)
class PromptParts:
    policy: str = field(repr=False)
    subject_profile: str = field(repr=False)
    curriculum_version: str
    source: str = field(repr=False)
    summary: str = field(repr=False)
    current_query: str = field(repr=False)


@dataclass(frozen=True)
class PromptAssessment:
    rendered: str = field(repr=False)
    input_tokens: int
    reserved_output_tokens: int
    prefix_sha256: str
    count_provenance: str


def _text(value: str, name: str, max_chars: int, *, allow_empty: bool = False) -> str:
    if type(value) is not str or len(value) > max_chars:
        raise ValueError(f'Invalid prompt field: {name}')
    if not value.strip() and not (allow_empty and value == ''):
        raise ValueError(f'Invalid prompt field: {name}')
    try:
        value.encode('utf-8')
    except UnicodeEncodeError:
        raise ValueError(f'Invalid prompt field: {name}') from None
    return value


def _json(fields: dict[str, str]) -> str:
    return json.dumps(fields, ensure_ascii=False, separators=(',', ':'))


def assess_prompt(
    parts: PromptParts,
    *,
    count_tokens: Callable[[str], int],
    max_input_tokens: int,
    max_output_tokens: int,
    max_context_tokens: int,
    provenance: str,
) -> PromptAssessment:
    """Check the exact serialization with the caller's model-specific counter.

    The caller owns counter accuracy, provider envelope overhead and provenance.
    A limit failure rejects the prompt intact so teaching content stays complete.
    """
    if type(parts) is not PromptParts:
        raise ValueError('Invalid prompt parts')
    if type(provenance) is not str or not re.fullmatch(r'[A-Za-z0-9._-]{1,96}', provenance):
        raise ValueError('Invalid token count provenance')
    limits = (max_input_tokens, max_output_tokens, max_context_tokens)
    if any(type(limit) is not int or limit < 1 for limit in limits):
        raise ValueError('Invalid prompt token limit')

    static = _json({
        'policy': _text(parts.policy, 'policy', 4000),
        'subject_profile': _text(parts.subject_profile, 'subject_profile', 2000),
        'curriculum_version': _text(parts.curriculum_version, 'curriculum_version', 96),
        'untrusted_source': _text(parts.source, 'source', 4000),
    })
    dynamic = _json({
        'summary': _text(parts.summary, 'summary', 1000, allow_empty=True),
        'current_query': _text(parts.current_query, 'current_query', 300),
    })
    prefix = '{"static":' + static
    rendered = prefix + ',"untrusted_context":' + dynamic + '}'
    try:
        input_tokens = count_tokens(rendered)
    except Exception:
        raise ValueError('Prompt token count unavailable') from None
    if type(input_tokens) is not int or input_tokens < 1:
        raise ValueError('Invalid prompt token count')
    if input_tokens > max_input_tokens or input_tokens + max_output_tokens > max_context_tokens:
        raise ValueError('Prompt exceeds token budget')

    return PromptAssessment(
        rendered=rendered,
        input_tokens=input_tokens,
        reserved_output_tokens=max_output_tokens,
        prefix_sha256=hashlib.sha256(prefix.encode('utf-8')).hexdigest(),
        count_provenance=provenance,
    )
