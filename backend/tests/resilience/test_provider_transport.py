import io
import json
import os
import socket

import pytest

from modules.providers import transport


CLAUDE = "claude-haiku-4-5"
GEMINI = "gemini-2.5-flash-lite"
BODY = {"prompt": "fixture"}


class FakeResponse:
    def __init__(self, content=b'{"fixture":true}', *, status=200, content_type="application/json"):
        self.status = status
        self.content_type = content_type
        self.stream = io.BytesIO(content)
        self.read_sizes = []
        self.on_read = None
        self.closed = False

    def getheader(self, name, default=None):
        if name.lower() == "content-type":
            return self.content_type
        if name.lower() == "location":
            return "https://redirect.invalid/"
        return default

    def read(self, size):
        assert 0 < size
        self.read_sizes.append(size)
        if self.on_read is not None:
            self.on_read()
        return self.stream.read(size)

    def close(self):
        self.closed = True


class FakeConnection:
    sock = None

    def __init__(self, response=None):
        self.response = response if response is not None else FakeResponse()
        self.requests = []
        self.timeout = None
        self.closed = False
        self.on_request = None
        self.close_error = None

    def request(self, method, path, *, body, headers):
        self.requests.append((method, path, body, headers))
        if self.on_request is not None:
            self.on_request()

    def getresponse(self):
        return self.response

    def close(self):
        self.closed = True
        if self.close_error is not None:
            raise self.close_error


class Harness:
    def __init__(self, response=None):
        self.connection = FakeConnection(response)
        self.opens = []
        self.now = 10.0
        self.cancelled = False
        self.on_open = None

    def factory(self, host, timeout):
        self.opens.append((host, timeout))
        if self.on_open is not None:
            self.on_open()
        return self.connection

    def exchange(self, provider="anthropic", model=CLAUDE, body=BODY, **options):
        options.setdefault("connection_factory", self.factory)
        options.setdefault("clock", lambda: self.now)
        options.setdefault("cancel", lambda: self.cancelled)
        return transport.run_exchange(provider, model, body, **options)

    def error(self, code, billing, **options):
        with pytest.raises(transport.TransportError) as caught:
            self.exchange(**options)
        assert caught.value.code == code
        assert caught.value.billing == billing
        return caught.value


def test_default_transport_is_disabled_without_socket_or_credentials(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Default transport attempted socket creation or environment access")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(os, "getenv", forbidden)
    with pytest.raises(transport.TransportError) as caught:
        transport.run_exchange("anthropic", CLAUDE, BODY)
    assert caught.value.code == "disabled"
    assert caught.value.billing == "not_billed"


@pytest.mark.parametrize(
    "provider,model,host,path",
    [
        ("anthropic", CLAUDE, "api.anthropic.com", "/v1/messages"),
        (
            "gemini",
            GEMINI,
            "generativelanguage.googleapis.com",
            f"/v1beta/models/{GEMINI}:generateContent",
        ),
    ],
)
def test_fixed_endpoint_has_no_auth_and_returns_simulated_result(provider, model, host, path):
    harness = Harness()
    result = harness.exchange(provider, model, timeout=3.0)
    assert harness.opens == [(host, 3.0)]
    [(method, actual_path, body, headers)] = harness.connection.requests
    assert (method, actual_path) == ("POST", path)
    assert type(body) is bytes
    assert json.loads(body) == BODY
    normalized_headers = {name.lower(): value for name, value in headers.items()}
    assert normalized_headers["content-type"] == "application/json"
    assert not {"authorization", "proxy-authorization", "x-api-key", "x-goog-api-key"} & (
        normalized_headers.keys()
    )
    assert result.payload == {"fixture": True}
    assert result.origin == "simulated"
    assert harness.connection.closed


@pytest.mark.parametrize(
    "options",
    [
        {"provider": "unknown"},
        {"model": "../../models?key=fixture"},
        {"model": GEMINI},
        {"timeout": 0},
        {"timeout": -1},
        {"timeout": True},
        {"timeout": float("nan")},
        {"timeout": float("inf")},
        {"timeout": "2"},
        {"body": {"value": "x" * transport.MAX_REQUEST_BYTES}},
        {"body": {"value": {1: True, "1": False}}},
        {"body": {"value": float("nan")}},
    ],
)
def test_invalid_options_do_not_call_factory(options):
    harness = Harness()
    harness.error("invalid_request", "not_billed", **options)
    assert harness.opens == []
    assert harness.connection.requests == []


@pytest.mark.parametrize("status", [204, 302, 307, 400, 429, 503])
def test_non_200_closes_without_reading_or_following_redirect(status):
    response = FakeResponse(status=status)
    harness = Harness(response)
    harness.error("http_status", "unknown")
    assert len(harness.opens) == len(harness.connection.requests) == 1
    assert response.read_sizes == []
    assert harness.connection.closed


@pytest.mark.parametrize(
    "response_bytes,content_type",
    [
        (b'{"outer":{"duplicate":1,"duplicate":2}}', "application/json"),
        (b'{"invalid":NaN}', "application/json"),
        (b'{"invalid":Infinity}', "application/json"),
        (b'{"invalid":"\xff"}', "application/json"),
        (b'["fixture"]', "application/json"),
        (b'{"fixture":true}', "text/html"),
        (b'{"invalid":1e999}', "application/json"),
        (b'{"fixture":true}', None),
    ],
)
def test_unsafe_response_closes_and_preserves_uncertain_billing(response_bytes, content_type):
    harness = Harness(FakeResponse(response_bytes, content_type=content_type))
    harness.error("invalid_response", "unknown")
    assert harness.connection.response.closed
    assert harness.connection.closed


@pytest.mark.parametrize("overflow", [0, 1])
def test_response_byte_limit_reads_at_most_one_byte_past_bound(overflow):
    prefix, suffix = b'{"value":"', b'"}'
    filler = b"x" * (transport.MAX_RESPONSE_BYTES - len(prefix) - len(suffix) + overflow)
    response = FakeResponse(prefix + filler + suffix, content_type="Application/JSON; charset=utf-8")
    harness = Harness(response)
    if overflow:
        harness.error("response_too_large", "unknown")
    else:
        assert harness.exchange().payload == {"value": filler.decode()}
    assert sum(response.read_sizes) == transport.MAX_RESPONSE_BYTES + 1
    assert response.closed
    assert harness.connection.closed


def test_pre_dispatch_cancellation_does_not_construct_connection():
    harness = Harness()
    harness.cancelled = True
    harness.error("cancelled", "not_billed")
    assert harness.opens == []


def test_connection_time_is_charged_to_deadline_before_dispatch():
    harness = Harness()
    harness.on_open = lambda: setattr(harness, "now", 11.0)
    harness.error("timeout", "not_billed", timeout=1.0)
    assert len(harness.opens) == 1
    assert harness.connection.requests == []
    assert harness.connection.closed


def test_cancellation_after_request_has_uncertain_billing():
    harness = Harness()
    harness.connection.on_request = lambda: setattr(harness, "cancelled", True)
    harness.error("cancelled", "unknown")
    assert harness.connection.response.read_sizes == []
    assert harness.connection.closed


def test_body_read_cannot_return_success_after_overall_deadline():
    harness = Harness()
    harness.connection.response.on_read = lambda: setattr(harness, "now", 11.01)
    harness.error("timeout", "unknown", timeout=1.0)
    assert len(harness.connection.response.read_sizes) == 1
    assert harness.connection.closed


def test_socket_timeouts_follow_remaining_deadline_between_operations():
    harness = Harness()
    timeouts = []

    class FakeSocket:
        def settimeout(self, seconds):
            timeouts.append(seconds)

    harness.connection.sock = FakeSocket()
    harness.connection.on_request = lambda: setattr(harness, "now", 11.0)
    harness.connection.response.on_read = lambda: setattr(harness, "now", 12.0)
    assert harness.exchange(timeout=3.0).payload == {"fixture": True}
    assert timeouts == [3.0, 2.0, 2.0, 1.0]
    assert harness.connection.timeout == 1.0


def test_request_error_remains_uncertain_when_close_also_fails():
    harness = Harness()

    def fail_request():
        raise OSError("synthetic request detail")

    harness.connection.on_request = fail_request
    harness.connection.close_error = OSError("synthetic close detail")
    error = harness.error("transport_failure", "unknown")
    assert "synthetic" not in str(error)
    assert error.__cause__ is None
    assert error.__context__ is None
    assert harness.connection.closed


@pytest.mark.parametrize('reason', ['timeout', 'cancelled'])
def test_cleanup_cannot_publish_a_late_success(reason):
    harness = Harness()
    original_close = harness.connection.close
    def late_close():
        original_close()
        if reason == 'timeout':
            harness.now += 20
        else:
            harness.cancelled = True
    harness.connection.close = late_close
    harness.error(reason, 'unknown')
    assert harness.connection.closed
