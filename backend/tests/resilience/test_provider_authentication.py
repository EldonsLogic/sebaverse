import socket
import ssl
from types import MappingProxyType

import pytest

from modules.providers import authentication, transport
from modules.providers.authentication import make_authenticated_factory
from modules.providers.transport import MAX_REQUEST_BYTES


CLAUDE = "claude-haiku-4-5"
GEMINI = "gemini-2.5-flash-lite"
CLAUDE_HOST = "api.anthropic.com"
CLAUDE_PATH = "/v1/messages"
CLAUDE_KEY = "fake-anthropic-secret"
GEMINI_KEY = "fake-gemini-secret"
ENVIRONMENT = MappingProxyType(
    {"ANTHROPIC_API_KEY": CLAUDE_KEY, "GEMINI_API_KEY": GEMINI_KEY}
)
HEADERS = {"Content-Type": "application/json", "Accept": "application/json"}


class FakeConnection:
    def __init__(self, host, *, timeout, context):
        self.host = host
        self.timeout = timeout
        self.context = context
        self.sock = None
        self.requests = []
        self.response = object()
        self.closed = False

    def request(self, method, path, *, body, headers):
        self.requests.append((method, path, body, headers))

    def getresponse(self):
        return self.response

    def close(self):
        self.closed = True


@pytest.fixture(autouse=True)
def forbid_network(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Authentication fixture attempted network access")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(authentication, "HTTPSConnection", forbidden)


@pytest.fixture
def opened():
    return []


@pytest.fixture
def constructor(opened):
    def connect(host, *, timeout, context):
        connection = FakeConnection(host, timeout=timeout, context=context)
        opened.append(connection)
        return connection

    return connect


@pytest.fixture
def factory(constructor):
    return make_authenticated_factory(
        "anthropic", CLAUDE, enabled=True, environ=ENVIRONMENT, connection_type=constructor
    )


@pytest.mark.parametrize("options", [{}, {"enabled": 1}])
def test_disabled_factory_avoids_environment_tls_and_connection(monkeypatch, options):
    class UnreadableEnvironment:
        def __getattribute__(self, name):
            pytest.fail("Disabled factory accessed credentials")

        def __getitem__(self, key):
            pytest.fail("Disabled factory accessed credentials")

    def forbidden(*args, **kwargs):
        pytest.fail("Disabled factory prepared a connection")

    monkeypatch.setattr(authentication, "_verified_context", forbidden)
    with pytest.raises(ValueError):
        make_authenticated_factory(
            "anthropic", CLAUDE, environ=UnreadableEnvironment(), connection_type=forbidden,
            **options,
        )


@pytest.mark.parametrize(
    "provider,model,host,path,auth_headers",
    [
        (
            "anthropic", CLAUDE, CLAUDE_HOST, CLAUDE_PATH,
            {"x-api-key": CLAUDE_KEY, "anthropic-version": "2023-06-01"},
        ),
        (
            "gemini", GEMINI, "generativelanguage.googleapis.com",
            f"/v1beta/models/{GEMINI}:generateContent", {"x-goog-api-key": GEMINI_KEY},
        ),
    ],
)
def test_only_expected_provider_receives_credentials(
    provider, model, host, path, auth_headers, constructor, opened
):
    factory = make_authenticated_factory(
        provider, model, enabled=True, environ=ENVIRONMENT, connection_type=constructor
    )

    assert opened == []
    assert factory.origin == "authenticated_provider"
    connection = factory(host, 3.0)
    [underlying] = opened
    assert (underlying.host, underlying.timeout) == (host, 3.0)
    assert underlying.context.verify_mode == ssl.CERT_REQUIRED
    assert underlying.context.check_hostname

    caller_headers = {"content-type": "application/json", "ACCEPT": "application/json"}
    connection.request("POST", path, body=b"{}", headers=caller_headers)
    assert caller_headers == {"content-type": "application/json", "ACCEPT": "application/json"}
    [(method, target, body, headers)] = underlying.requests
    assert (method, target, body) == ("POST", path, b"{}")
    assert {name.lower(): value for name, value in headers.items()} == {
        **{name.lower(): value for name, value in HEADERS.items()},
        **auth_headers,
    }

    for secret in ENVIRONMENT.values():
        assert secret not in repr(factory)
        assert secret not in repr(connection)
        assert secret not in target

    assert connection.getresponse() is underlying.response
    connection.close()
    assert underlying.closed


@pytest.mark.parametrize("provider,model", [("unknown", CLAUDE), ("anthropic", GEMINI)])
def test_invalid_provider_or_model_cannot_construct_connection(provider, model, constructor, opened):
    with pytest.raises(ValueError):
        make_authenticated_factory(
            provider, model, enabled=True, environ=ENVIRONMENT, connection_type=constructor
        )
    assert opened == []


@pytest.mark.parametrize("key", [None, "", "short", "has space in fake secret", "x" * 16 + "\n", "é" * 16])
def test_missing_or_malformed_credential_is_rejected(key, constructor, opened):
    environ = {} if key is None else {"ANTHROPIC_API_KEY": key}
    with pytest.raises(ValueError) as caught:
        make_authenticated_factory(
            "anthropic", CLAUDE, enabled=True, environ=environ, connection_type=constructor
        )
    if key and len(key) >= 16:
        assert key not in str(caught.value)
    assert opened == []


@pytest.mark.parametrize(
    "host,timeout",
    [
        ("api.anthropic.com.invalid", 2),
        ("api.anthropic.com:443", 2),
        ("API.ANTHROPIC.COM", 2),
        ("generativelanguage.googleapis.com", 2),
        (CLAUDE_HOST, 0),
        (CLAUDE_HOST, float("inf")),
        (CLAUDE_HOST, float("nan")),
        (CLAUDE_HOST, 30.01),
        (CLAUDE_HOST, True),
    ],
)
def test_host_and_timeout_validated_before_connection(factory, opened, host, timeout):
    with pytest.raises(ValueError):
        factory(host, timeout)
    assert opened == []


@pytest.mark.parametrize(
    "method,path,body,headers",
    [
        ("GET", CLAUDE_PATH, b"{}", HEADERS),
        ("POST", "https://api.anthropic.com/v1/messages", b"{}", HEADERS),
        ("POST", "/v1/messages?version=other", b"{}", HEADERS),
        ("POST", CLAUDE_PATH, "{}", HEADERS),
        ("POST", CLAUDE_PATH, b"", HEADERS),
        ("POST", CLAUDE_PATH, b"x" * (MAX_REQUEST_BYTES + 1), HEADERS),
        *[
            ("POST", CLAUDE_PATH, b"{}", {name: "replacement"})
            for name in ("aUtHoRiZaTiOn", "X-API-KEY", "X-Goog-Api-Key", "HOST", "Proxy-Authorization")
        ],
        ("POST", CLAUDE_PATH, b"{}", {"Content-Type": "text/plain"}),
        ("POST", CLAUDE_PATH, b"{}", {"Accept": "application/json", "accept": "application/json"}),
    ],
)
def test_request_restrictions_prevent_dispatch(factory, opened, method, path, body, headers):
    connection = factory(CLAUDE_HOST, 2.0)
    with pytest.raises(ValueError):
        connection.request(method, path, body=body, headers=headers)
    [underlying] = opened
    assert underlying.requests == []


def test_timeout_and_socket_follow_underlying_connection(factory, opened):
    connection = factory(CLAUDE_HOST, 30.0)
    [underlying] = opened
    assert connection.timeout == underlying.timeout == 30.0
    assert connection.sock is None
    underlying.sock = object()
    assert connection.sock is underlying.sock

    connection.timeout = 1.25
    assert underlying.timeout == 1.25
    connection.request("POST", CLAUDE_PATH, body=b"x" * MAX_REQUEST_BYTES, headers=HEADERS)


def test_simulated_exchange_rejects_authenticated_factory_before_opening(factory, opened):
    with pytest.raises(transport.TransportError) as caught:
        transport.run_exchange("anthropic", CLAUDE, {}, connection_factory=factory)
    assert caught.value.billing == "not_billed"
    assert opened == []


@pytest.mark.parametrize("failure", [OSError, TimeoutError])
def test_dispatch_exception_is_redacted_and_classified(failure):
    class FailingConnection(FakeConnection):
        def request(self, method, path, *, body, headers):
            raise failure(f"underlying error with {headers['x-api-key']}")

    factory = make_authenticated_factory(
        "anthropic", CLAUDE, enabled=True, environ=ENVIRONMENT, connection_type=FailingConnection
    )
    connection = factory(CLAUDE_HOST, 2.0)
    error = TimeoutError if failure is TimeoutError else RuntimeError
    with pytest.raises(error) as caught:
        connection.request("POST", CLAUDE_PATH, body=b"{}", headers=HEADERS)
    assert CLAUDE_KEY not in str(caught.value)
    assert caught.value.__context__ is None


def test_tls_does_not_create_a_keylog_file(factory, tmp_path, monkeypatch):
    keylog = tmp_path / 'never-created.keys'
    monkeypatch.setenv('SSLKEYLOGFILE', str(keylog))
    connection = factory('api.anthropic.com', 3)
    assert connection._connection.context.keylog_filename is None
    assert not keylog.exists()
    connection.close()


def test_malformed_origin_is_rejected_without_custom_comparison():
    from modules.providers.transport import TransportError, run_exchange
    class BadOrigin:
        def __eq__(self, other):
            pytest.fail('Malformed provenance comparison executed')
    def forbidden(*args):
        pytest.fail('Malformed factory opened a connection')
    forbidden.origin = BadOrigin()
    with pytest.raises(TransportError) as caught:
        run_exchange('anthropic', CLAUDE, {}, connection_factory=forbidden)
    assert caught.value.billing == 'not_billed'
