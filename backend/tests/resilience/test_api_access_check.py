import socket
import ssl

import pytest

from modules.providers.api_access_check import check_access


KEY = "synthetic-access-check-credential"


def forbidden(*args, **kwargs):
    pytest.fail("Access check attempted an unexpected operation")


@pytest.fixture(autouse=True)
def forbid_network(monkeypatch):
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)


class FakeResponse:
    def __init__(self, status):
        self.status = status
        self.closed = False

    read = read1 = getheader = getheaders = forbidden

    def close(self):
        self.closed = True


class FakeConnection:
    def __init__(self, response):
        self.response = response
        self.requests = []
        self.closed = False

    def request(self, method, path, body=None, headers=None):
        self.requests.append((method, path, body, headers))

    def getresponse(self):
        if isinstance(self.response, Exception):
            raise self.response
        return self.response

    def close(self):
        self.closed = True


@pytest.fixture
def exercise():
    def run(response):
        connection = FakeConnection(response)
        opened = []

        def connect(host, *, timeout, context):
            opened.append(host)
            assert 0 < timeout <= 30
            assert context.check_hostname
            assert context.verify_mode == ssl.CERT_REQUIRED
            return connection

        result = check_access(enabled=True, key_reader=lambda: KEY, connection_type=connect)

        assert opened == ["api.anthropic.com"]
        assert connection.closed
        assert KEY not in repr(result)
        assert len(connection.requests) == 1
        method, path, body, headers = connection.requests[0]
        assert (method, path, body) == ("GET", "/v1/models?limit=1", None)
        assert headers["x-api-key"] == KEY
        assert headers["anthropic-version"] == "2023-06-01"
        return result

    return run


@pytest.mark.parametrize("options", [{}, {"enabled": 1}])
def test_dry_run_does_not_touch_credentials_or_network(options):
    result = check_access(key_reader=forbidden, connection_type=forbidden, **options)

    assert result["status"] == "dry_run"


def test_invalid_credential_stops_before_connecting():
    result = check_access(
        enabled=True, key_reader=lambda: f"{KEY}\n", connection_type=forbidden
    )

    assert result["status"] == "failed"
    assert result["reason"] == "credential_unavailable"
    assert KEY not in repr(result)


@pytest.mark.parametrize("status", [200, 302, 400, 401, 429])
def test_access_reports_status_without_reading_response(exercise, status):
    response = FakeResponse(status)

    result = exercise(response)

    assert result["status"] == ("passed" if status == 200 else "failed")
    if status != 200:
        assert result["http_status"] == status
    assert response.closed


@pytest.mark.parametrize("status", [True, 700])
def test_invalid_http_status_is_never_exposed(exercise, status):
    response = FakeResponse(status)

    result = exercise(response)

    assert result["status"] == "failed"
    assert "http_status" not in result
    assert response.closed


@pytest.mark.parametrize(
    ("exception", "reason"),
    [
        (TimeoutError, "connection_timeout"),
        (ssl.SSLCertVerificationError, "tls_certificate_failed"),
        (ssl.SSLError, "tls_failed"),
        (socket.gaierror, "dns_failed"),
        (OSError, "connection_failed"),
    ],
)
def test_connection_errors_are_classified_without_raw_details(exercise, exception, reason):
    result = exercise(exception(KEY))

    assert result["status"] == "failed"
    assert result["reason"] == reason
    assert "http_status" not in result
