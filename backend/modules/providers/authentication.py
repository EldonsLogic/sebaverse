"""Internal HTTPS connection preparation for eligible provider evaluations.

Before invoking the factory, the caller must verify content and account
eligibility and reserve and commit the applicable budget for dispatch.
This is an internal trusted-code interface, not isolation from hostile
Python code. The fixture runner is not an authenticated evaluator.
"""

from http.client import HTTPSConnection
import os
import ssl

from .offline import Provider, _check_selection
from .transport import MAX_REQUEST_BYTES, _TARGETS


_KEY_NAMES = {
    'anthropic': 'ANTHROPIC_API_KEY',
    'gemini': 'GEMINI_API_KEY',
}
_JSON_HEADERS = {'Content-Type': 'application/json', 'Accept': 'application/json'}
_HEADER_NAMES = frozenset(name.lower() for name in _JSON_HEADERS)


def _timeout_is_valid(seconds) -> bool:
    return type(seconds) in (int, float) and 0 < seconds <= 30


def _call(operation, *args, **kwargs):
    try:
        return operation(*args, **kwargs)
    except TimeoutError:
        error = TimeoutError('Provider connection timed out')
    except Exception:
        error = RuntimeError('Provider connection operation failed')
    # Avoid retaining an upstream exception that may contain request details.
    raise error


def _verified_context():
    # PROTOCOL_TLS_CLIENT enables certificate and hostname verification.
    # Unlike create_default_context(), this does not open SSLKEYLOGFILE.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_default_certs(ssl.Purpose.SERVER_AUTH)
    return context


class _AuthenticatedConnection:
    def __init__(self, connection, path: str, auth_headers: dict[str, str]):
        self._connection = connection
        self._path = path
        self._auth_headers = auth_headers

    def __repr__(self) -> str:
        return '<authenticated provider connection>'

    @property
    def timeout(self):
        return self._connection.timeout

    @timeout.setter
    def timeout(self, seconds):
        if not _timeout_is_valid(seconds):
            raise ValueError('Invalid provider timeout')
        self._connection.timeout = seconds

    @property
    def sock(self):
        return getattr(self._connection, 'sock', None)

    def request(self, method, path, body, headers=None) -> None:
        if (
            type(method) is not str
            or method != 'POST'
            or type(path) is not str
            or path != self._path
            or type(body) is not bytes
            or not 1 <= len(body) <= MAX_REQUEST_BYTES
        ):
            raise ValueError('Invalid authenticated provider request')
        if headers is not None:
            if type(headers) is not dict or len(headers) > len(_HEADER_NAMES):
                raise ValueError('Invalid provider headers')
            seen = set()
            for name, value in headers.items():
                if (
                    type(name) is not str
                    or name.lower() not in _HEADER_NAMES
                    or name.lower() in seen
                    or type(value) is not str
                    or value != 'application/json'
                ):
                    raise ValueError('Invalid provider headers')
                seen.add(name.lower())
        _call(
            self._connection.request,
            'POST',
            self._path,
            body=body,
            headers={**_JSON_HEADERS, **self._auth_headers},
        )

    def getresponse(self):
        return _call(self._connection.getresponse)

    def close(self) -> None:
        _call(self._connection.close)


def make_authenticated_factory(
    provider: Provider,
    model: str,
    *,
    enabled: bool = False,
    environ=None,
    connection_type=None,
):
    """Prepare a verified, fixed-origin HTTPS factory with no network activity."""
    if enabled is not True:
        raise ValueError('Authenticated provider connections are disabled')
    _check_selection(provider, model)
    environment = os.environ if environ is None else environ
    try:
        key = environment.get(_KEY_NAMES[provider])
    except Exception:
        key = None
    if type(key) is not str or not 16 <= len(key) <= 512 or any(
        not '!' <= character <= '~' for character in key
    ):
        raise ValueError('Missing or invalid provider credential')
    if provider == 'anthropic':
        auth_headers = {'x-api-key': key, 'anthropic-version': '2023-06-01'}
    else:
        auth_headers = {'x-goog-api-key': key}
    expected_host, path = _TARGETS[provider]
    expected_path = path.format(model=model)
    connect = HTTPSConnection if connection_type is None else connection_type

    def factory(host, timeout):
        if type(host) is not str or host != expected_host:
            raise ValueError('Invalid provider host')
        if not _timeout_is_valid(timeout):
            raise ValueError('Invalid provider timeout')
        context = _call(_verified_context)
        connection = _call(connect, expected_host, timeout=timeout, context=context)
        return _AuthenticatedConnection(connection, expected_path, auth_headers)

    factory.origin = 'authenticated_provider'
    return factory
