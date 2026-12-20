"""Fixed-origin authentication for the isolated Sonnet 5.5 comparison."""
from http.client import HTTPSConnection
import os

from .authentication import _AuthenticatedConnection, _call, _timeout_is_valid, _verified_context
from .transport import _TARGETS


def make_authenticated_factory(
    provider: str,
    model: str,
    *,
    enabled: bool = False,
    environ=None,
    connection_type=None,
):
    """Prepare a verified, fixed-origin HTTPS factory with no network activity."""
    if enabled is not True:
        raise ValueError('Authenticated provider connections are disabled')
    if (type(provider) is not str or provider != 'anthropic'
            or type(model) is not str or model != 'claude-sonnet-5-5'):
        raise ValueError('Invalid comparison provider or model')
    environment = os.environ if environ is None else environ
    try:
        key = environment.get('ANTHROPIC_API_KEY')
    except Exception:
        key = None
    if type(key) is not str or not 16 <= len(key) <= 512 or any(
        not '!' <= character <= '~' for character in key
    ):
        raise ValueError('Missing or invalid provider credential')
    auth_headers = {'x-api-key': key, 'anthropic-version': '2023-06-01'}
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
