"""Bounded SKP1 framing for authored PDF extraction inputs."""

import hashlib
import hmac
import json
from itertools import islice

from modules.ingestion.contracts import canonical, detect_type

from .digital_pdf import _validated_expected
from .input_transport import (
    MAX_HEADER_BYTES,
    _EXPECTED_FIELDS,
    _bounded_integer,
    _read_exact,
    _reject_number,
    _unique_members,
    _validate_fields,
)

_MAGIC = b"SKP1"
_PREFIX_BYTES = 8


class KeylessTransportError(ValueError):
    """Invalid extraction input with a fixed, content-free reason code."""


def _snapshot_record(record, count):
    if type(record) is not dict or len(record) != count:
        raise ValueError
    # Cap the copy even if a caller changes the dict after the size check.
    entries = tuple(islice(record.items(), count + 1))
    if len(entries) != count or any(type(key) is not str for key, _ in entries):
        raise ValueError
    return dict(entries)


def _snapshot_fields(record, fields):
    snapshot = _snapshot_record(record, len(fields))
    _validate_fields(snapshot, fields)
    return snapshot


def _snapshot_expected(expected):
    return _validated_expected(_snapshot_fields(expected, _EXPECTED_FIELDS))


def _check_source(data, expected):
    if type(data) is not bytes or len(data) != expected["byte_count"]:
        raise ValueError
    detect_type(data, expected["media_type"])
    if not hmac.compare_digest(hashlib.sha256(data).hexdigest(), expected["source_sha256"]):
        raise ValueError


def encode_request(data, *, expected) -> bytes:
    """Frame bounded PDF bytes and their expected provenance."""
    try:
        expected = _snapshot_expected(expected)
        _check_source(data, expected)
        header = canonical({"expected": expected})
        if len(header) > MAX_HEADER_BYTES:
            raise ValueError
        return b"".join((_MAGIC, len(header).to_bytes(4, "big"), header, data))
    except (RuntimeError, ValueError):
        pass
    raise KeylessTransportError("invalid_keyless_request")


def read_request(stream) -> tuple[bytes, dict]:
    """Read one complete extraction input from a blocking buffered binary stream."""
    try:
        prefix = _read_exact(stream, _PREFIX_BYTES)
        header_size = int.from_bytes(prefix[4:], "big")
        if prefix[:4] != _MAGIC or not 1 <= header_size <= MAX_HEADER_BYTES:
            raise ValueError
        metadata = json.loads(
            _read_exact(stream, header_size).decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_members,
            parse_int=_bounded_integer,
            parse_float=_reject_number,
            parse_constant=_reject_number,
        )
        if type(metadata) is not dict or metadata.keys() != {"expected"}:
            raise ValueError
        expected = _snapshot_expected(metadata["expected"])
        data = _read_exact(stream, expected["byte_count"])
        trailer = stream.read(1)
        if type(trailer) is not bytes or trailer:
            raise ValueError
        _check_source(data, expected)
        return data, expected
    except Exception:
        # Stream and decoder errors may retain private input in their messages.
        pass
    raise KeylessTransportError("invalid_keyless_request")
