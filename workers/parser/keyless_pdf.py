"""Bounded text extraction for bytes already released by a trusted supervisor."""

import hashlib
import hmac
import time

from modules.ingestion.contracts import MAX_OUTPUT, canonical, detect_type, validate_result

from .digital_pdf import (
    ExtractionError,
    RuntimeUnavailable,
    _EXPECTED,
    _PDF,
    _PROVENANCE,
    _SOFT_TIMEOUT,
    _extract,
    _native_call,
    _resource,
    _validated_expected,
)

__all__ = ["ExtractionError", "RuntimeUnavailable", "extract_source"]

_MAX_CLOCK = 2**53


def _clock_sample(clock):
    sample = _native_call(clock, "invalid_clock")
    # The range comparison also rejects NaN and infinities.
    if type(sample) not in (int, float) or not 0 <= sample <= _MAX_CLOCK:
        raise ExtractionError("invalid_clock")
    return sample


def extract_source(data, expected, *, document_factory=None, clock=time.monotonic):
    """Extract review-only text with a soft deadline checked around returned calls."""
    if type(expected) is not dict or len(expected) != len(_EXPECTED):
        raise ExtractionError("invalid_expected")
    expected = expected.copy()
    # Compare only exact strings in the shared validator, avoiding key hooks.
    if any(type(field) is not str for field in expected):
        raise ExtractionError("invalid_expected")
    expected = _validated_expected(expected)
    if type(data) is not bytes or len(data) != expected["byte_count"]:
        raise ExtractionError("source_size_mismatch")
    try:
        detect_type(data, _PDF)
    except ValueError:
        raise ExtractionError("source_type_mismatch") from None
    if not hmac.compare_digest(hashlib.sha256(data).hexdigest(), expected["source_sha256"]):
        raise ExtractionError("source_hash_mismatch")
    if document_factory is None:
        raise RuntimeUnavailable("runtime_unavailable")

    started = previous = _clock_sample(clock)
    denial = None

    def check_deadline():
        nonlocal previous, denial
        # Keep the first denial through cleanup. _resource still closes each owner.
        if denial is None:
            try:
                sample = _clock_sample(clock)
            except ExtractionError:
                denial = "invalid_clock"
            else:
                if sample < previous:
                    denial = "clock_rollback"
                elif sample - started >= _SOFT_TIMEOUT:
                    denial = "deadline_exceeded"
                previous = sample
        if denial is not None:
            raise ExtractionError(denial)

    with _resource(lambda: document_factory(data), check_deadline) as document:
        page_count, blocks = _extract(document, check_deadline)

    result = {field: expected[field] for field in _PROVENANCE}
    result.update(page_count=page_count, quality="needs_review", blocks=blocks)
    try:
        output_size = len(canonical(result))
    except ValueError:
        raise ExtractionError("invalid_result") from None
    if output_size > MAX_OUTPUT:
        raise ExtractionError("output_too_large")
    try:
        validate_result(result, expected)
    except ValueError:
        raise ExtractionError("invalid_result") from None
    check_deadline()
    return result
