"""Bounded, synchronous exchanges for synthetic provider transport fixtures.

A trusted, injected connection must implement HTTPConnection-style methods and
honor operation timeouts. The runner checks cancellation and a total deadline
between operations. It cannot interrupt a blocked factory, connection or
cancellation callback. No default connection is available.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
import json
import math
import time
from typing import Literal

from .offline import Provider, _check_selection


MAX_REQUEST_BYTES = 16 * 1024
MAX_RESPONSE_BYTES = 64 * 1024
_READ_CHUNK_BYTES = 4096
_TARGETS = {
    'anthropic': ('api.anthropic.com', '/v1/messages'),
    'gemini': (
        'generativelanguage.googleapis.com',
        '/v1beta/models/{model}:generateContent',
    ),
}
Billing = Literal['not_billed', 'unknown']


class TransportError(Exception):
    def __init__(self, code: str, billing: Billing):
        super().__init__(code)
        self.code = code
        self.billing = billing


@dataclass(frozen=True)
class TransportResult:
    payload: dict
    origin: Literal['simulated'] = field(default='simulated', init=False)


class _ExchangeFailure(Exception):
    """Internal failure carrying only a fixed classification."""


def _unique_object(pairs: list) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def _finite_float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError
    return number


def _decode_object(data: bytes) -> dict:
    result = json.loads(
        data.decode('utf-8'),
        object_pairs_hook=_unique_object,
        parse_constant=_finite_float,
        parse_float=_finite_float,
    )
    if type(result) is not dict:
        raise ValueError
    return result


def _encode_request(body: dict) -> bytes:
    if type(body) is not dict:
        raise ValueError
    encoder = json.JSONEncoder(
        ensure_ascii=False,
        allow_nan=False,
        separators=(',', ':'),
    )
    encoded = bytearray()
    for part in encoder.iterencode(body):
        available = MAX_REQUEST_BYTES - len(encoded)
        if len(part) > available:
            raise ValueError
        chunk = part.encode('utf-8')
        if len(chunk) > available:
            raise ValueError
        encoded.extend(chunk)
    data = bytes(encoded)
    # The encoder can coerce numeric keys, including into duplicate JSON keys.
    _decode_object(data)
    return data


def _external(operation, *args, **kwargs):
    try:
        return operation(*args, **kwargs)
    except TimeoutError:
        failure = 'timeout'
    except Exception:
        failure = 'transport_failure'
    # Raise outside the handler so no injected exception is retained as context.
    raise _ExchangeFailure(failure)


def _close(resource) -> None:
    try:
        close = getattr(resource, 'close', None)
        if close is not None:
            close()
    except Exception:
        pass


def run_exchange(
    provider: Provider,
    model: str,
    body: dict,
    *,
    connection_factory: Callable | None = None,
    cancel: Callable[[], bool] | None = None,
    clock: Callable[[], float] = time.monotonic,
    timeout: float = 15.0,
) -> TransportResult:
    """Run one exchange and return untrusted, strictly parsed JSON."""
    if connection_factory is None:
        raise TransportError('disabled', 'not_billed')
    # This runner only emits fixture provenance. A live client needs its own
    # dispatch, accounting and native receipt coordinator before activation.
    try:
        origin = getattr(connection_factory, 'origin', 'simulated')
    except Exception:
        origin = None
    if type(origin) is not str or origin != 'simulated':
        raise TransportError('disabled', 'not_billed')

    try:
        _check_selection(provider, model)
        if type(timeout) not in (int, float) or not math.isfinite(timeout) or timeout <= 0:
            raise ValueError
        request = _encode_request(body)
    except (TypeError, ValueError, RecursionError, OverflowError):
        request = None
    if request is None:
        raise TransportError('invalid_request', 'not_billed')

    def remaining() -> float:
        if cancel is not None and _external(cancel):
            raise _ExchangeFailure('cancelled')
        left = deadline - _external(clock)
        if not math.isfinite(left) or left <= 0:
            raise _ExchangeFailure('timeout')
        return left

    def configure_timeout(seconds: float) -> None:
        connection.timeout = seconds
        sock = getattr(connection, 'sock', None)
        if sock is not None:
            sock.settimeout(seconds)

    def prepare_operation() -> None:
        _external(configure_timeout, remaining())
        remaining()

    host, path = _TARGETS[provider]
    connection = response = None
    dispatched = False
    result = None
    try:
        deadline = _external(clock) + timeout
        connection = _external(connection_factory, host, remaining())
        remaining()

        send_request = _external(lambda: connection.request)
        prepare_operation()
        dispatched = True
        _external(
            send_request,
            'POST',
            path.format(model=model),
            body=request,
            headers={'Content-Type': 'application/json', 'Accept': 'application/json'},
        )
        remaining()

        prepare_operation()
        response = _external(lambda: connection.getresponse())
        remaining()

        status = _external(lambda: response.status)
        remaining()
        if type(status) is not int or status != 200:
            raise _ExchangeFailure('http_status')
        content_type = _external(lambda: response.getheader('Content-Type'))
        remaining()
        if (
            type(content_type) is not str
            or content_type.split(';', 1)[0].strip().casefold() != 'application/json'
        ):
            raise _ExchangeFailure('invalid_response')

        data = bytearray()
        while True:
            size = min(_READ_CHUNK_BYTES, MAX_RESPONSE_BYTES - len(data) + 1)
            prepare_operation()
            chunk = _external(lambda: response.read(size))
            remaining()
            if type(chunk) is not bytes:
                raise _ExchangeFailure('invalid_response')
            if len(chunk) > size or len(data) + len(chunk) > MAX_RESPONSE_BYTES:
                raise _ExchangeFailure('response_too_large')
            if not chunk:
                break
            data.extend(chunk)

        try:
            payload = _decode_object(bytes(data))
        except (ValueError, RecursionError):
            raise _ExchangeFailure('invalid_response') from None
        remaining()
        result = TransportResult(payload)
    except _ExchangeFailure as exc:
        failure = exc.args[0]
    except Exception:
        failure = 'transport_failure'
    finally:
        _close(response)
        _close(connection)
    if result is not None:
        try:
            remaining()
        except _ExchangeFailure as exc:
            failure = exc.args[0]
        except Exception:
            failure = 'transport_failure'
        else:
            return result
    raise TransportError(failure, 'unknown' if dispatched else 'not_billed')
