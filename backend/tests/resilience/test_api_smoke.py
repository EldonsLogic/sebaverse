import io
import json
import socket
from datetime import datetime, timezone

import pytest

from modules.providers import api_smoke
from modules.providers.operator_budget import EvaluationLedger, EvaluationLedgerError


MODEL = "claude-haiku-4-5"
KEY = "synthetic-smoke-credential-only"
QUOTED_DATE = datetime(2026, 12, 11, 12, tzinfo=timezone.utc)
RESERVATION = "synthetic-reservation"


@pytest.fixture(autouse=True)
def forbid_network(monkeypatch):
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)


def forbidden(*args, **kwargs):
    pytest.fail("Smoke test attempted an unexpected operation")


def message(**changes):
    return {
        "id": "msg_fixture",
        "type": "message",
        "role": "assistant",
        "model": MODEL,
        "content": [{"type": "text", "text": "OK"}],
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "usage": {"input_tokens": 10, "output_tokens": 1},
        **changes,
    }


class FakeResponse(io.BytesIO):
    def __init__(self, body, *, status=200, request_id=None):
        super().__init__(body)
        self.status = status
        self.request_id = request_id

    def getheader(self, name, default=None):
        return {
            "content-type": "application/json",
            "content-length": str(len(self.getvalue())),
            "request-id": self.request_id,
        }.get(name.lower(), default)

    def getheaders(self):
        headers = [
            ("Content-Type", self.getheader("Content-Type")),
            ("Content-Length", self.getheader("Content-Length")),
        ]
        if self.request_id is not None:
            headers.append(("request-id", self.getheader("request-id")))
        return headers

    def read1(self, size=-1):
        return self.read(size)


class FakeConnection:
    sock = None

    def __init__(self, response, events):
        self.response = response
        self.events = events
        self.requests = []
        self.closed = False

    def request(self, method, path, body=None, headers=None):
        self.events.append("dispatch")
        self.requests.append((method, path, json.loads(body), headers))

    def getresponse(self):
        if isinstance(self.response, Exception):
            raise self.response
        return self.response

    def close(self):
        self.closed = True


class FakeLedger:
    def __init__(self, events):
        self.events = events
        self.reserved = []
        self.unknown = []
        self.settled = []

    def reserve(self, cost):
        self.events.append("reserve")
        self.reserved.append(cost)
        return RESERVATION

    def mark_unknown(self, reservation):
        self.unknown.append(reservation)

    def settle(self, reservation, cost, usage):
        self.settled.append((reservation, cost, usage))


@pytest.fixture
def fake_smoke():
    events = []
    ledger = FakeLedger(events)

    def run(response, **changes):
        connection = FakeConnection(response, events)

        def connect(host, timeout):
            assert host == "api.anthropic.com"
            assert timeout > 0
            connection.timeout = timeout
            events.append("connect")
            return connection

        options = {
            "live": True,
            "key_reader": lambda: KEY,
            "connection_factory": connect,
            "ledger": ledger,
            "now": QUOTED_DATE,
            **changes,
        }
        return api_smoke.run_smoke(**options), connection

    return run, ledger, events


def test_dry_run_reveals_budget_without_accessing_live_dependencies():
    result = api_smoke.run_smoke(
        key_reader=forbidden, connection_factory=forbidden, ledger=object(), clock=forbidden
    )

    assert result["status"] == "dry_run"
    assert result["model"] == MODEL
    assert result["reserved_micro_usd"] == 10_000
    assert result["max_output_tokens"] == 8


def test_live_sends_one_fixed_request_and_settles_native_usage(fake_smoke):
    run, ledger, events = fake_smoke
    result, connection = run(
        FakeResponse(json.dumps(message(model="claude-haiku-4-5-20251001")).encode())
    )

    assert events == ["reserve", "connect", "dispatch"]
    assert connection.closed
    assert len(connection.requests) == 1
    assert result["status"] == "passed"
    method, path, body, headers = connection.requests[0]
    assert headers["x-api-key"] == KEY
    assert headers["anthropic-version"] == "2023-06-01"
    assert (method, path) == ("POST", "/v1/messages")
    assert body == {
        "model": MODEL,
        "max_tokens": 8,
        "messages": [{"role": "user", "content": "Reply exactly OK."}],
    }
    assert ledger.reserved == [10_000]
    assert ledger.unknown == []
    assert len(ledger.settled) == 1
    reservation, cost, usage = ledger.settled[0]
    assert (reservation, cost) == (RESERVATION, 15)
    assert usage == {
        "model": "claude-haiku-4-5-20251001",
        "message_id": "msg_fixture",
        "price_version": "haiku4.5-20261211",
        "input_tokens": 10,
        "output_tokens": 1,
        "cache_read_tokens": 0,
        "cache_write_tokens": 0,
    }
    assert KEY not in repr(result)


@pytest.mark.parametrize(
    "response",
    [
        lambda: FakeResponse(b"not json"),
        lambda: FakeResponse(b'{"model":"a","model":"b"}'),
        lambda: FakeResponse(b" " * (65_536 + 1)),
        lambda: FakeResponse(b"{}", status=302),
        lambda: FakeResponse(json.dumps(message(model="other-model")).encode()),
        lambda: FakeResponse(
            json.dumps(message(usage={"input_tokens": True, "output_tokens": 1})).encode()
        ),
        lambda: FakeResponse(
            json.dumps(message(usage={
                "input_tokens": 10,
                "output_tokens": 1,
                "provider_surcharge_tokens": 3,
            })).encode()
        ),
        lambda: TimeoutError(KEY),
    ],
    ids=[
        "malformed", "duplicate-key", "oversized", "redirect", "model",
        "usage", "unknown-usage", "timeout",
    ],
)
def test_unverified_live_response_retains_reservation_and_closes(fake_smoke, response):
    run, ledger, events = fake_smoke
    result, connection = run(response())

    assert events == ["reserve", "connect", "dispatch"]
    assert connection.closed
    assert ledger.reserved == [10_000]
    assert result["status"] != "passed"
    assert ledger.unknown == [RESERVATION]
    assert ledger.settled == []
    assert KEY not in repr(result)


def test_bad_credential_prevents_reservation_and_dispatch(fake_smoke):
    run, ledger, events = fake_smoke
    raw_key = f"{KEY}\n"
    result, _ = run(object(), key_reader=lambda: raw_key)

    assert events == []
    assert ledger.reserved == []
    assert KEY not in repr(result)


@pytest.mark.parametrize(
    "body",
    [
        message(content=[{"type": "text", "text": "unexpected body"}]),
        message(content=[{"type": "text", "text": " OK "}]),
        message(stop_reason="max_tokens"),
    ],
    ids=["unexpected-text", "extra-whitespace", "output-limit"],
)
def test_unsuccessful_reply_with_valid_usage_is_still_charged(fake_smoke, body):
    run, ledger, events = fake_smoke
    result, connection = run(FakeResponse(json.dumps(body).encode()))

    assert events == ["reserve", "connect", "dispatch"]
    assert connection.closed
    assert ledger.unknown == []
    assert len(ledger.settled) == 1
    assert ledger.settled[0][:2] == (RESERVATION, 15)
    assert result["status"] == "unexpected_output"
    assert "unexpected body" not in repr(result)



def test_expired_price_prevents_credential_access_and_dispatch(fake_smoke):
    run, ledger, events = fake_smoke
    result, _ = run(
        object(),
        key_reader=forbidden,
        now=datetime(2026, 12, 19, tzinfo=timezone.utc),
    )

    assert result["status"] != "passed"
    assert events == []
    assert ledger.reserved == []


def test_failed_reservation_prevents_connecting(fake_smoke):
    run, _, events = fake_smoke

    class ExhaustedLedger:
        def reserve(self, cost):
            raise EvaluationLedgerError(KEY)

    result, connection = run(object(), ledger=ExhaustedLedger())

    assert result["status"] != "passed"
    assert events == []
    assert connection.requests == []
    assert KEY not in repr(result)



def test_smoke_receipt_persists_with_real_budget_ledger(fake_smoke, tmp_path):
    run, _, events = fake_smoke
    directory = tmp_path / "smoke-budget"
    ledger = EvaluationLedger(directory)
    body = message(usage={
        "input_tokens": 10,
        "output_tokens": 1,
        "cache_creation_input_tokens": 1,
        "cache_read_input_tokens": 1,
        "cache_creation": {"ephemeral_5m_input_tokens": 1, "ephemeral_1h_input_tokens": 0},
    })

    response = FakeResponse(json.dumps(body).encode(), request_id="req_fixture")
    result, _ = run(response, ledger=ledger)

    assert result["status"] == "passed"
    assert events == ["connect", "dispatch"]
    reopened = EvaluationLedger(directory).snapshot()
    assert reopened["requests"] == 1
    assert reopened["spent_micro_usd"] == 17
    assert reopened["held_micro_usd"] == 0
    stored_json = (directory / "ledger.json").read_text()
    usage = json.loads(stored_json)["entries"][0]["usage"]
    assert usage["message_id"] == "msg_fixture"
    assert usage["request_id"] == "req_fixture"
    assert KEY not in stored_json


def test_late_completion_keeps_reconciled_cost(fake_smoke):
    run, ledger, _ = fake_smoke
    seconds = 0

    class SlowSettlement:
        reserve = ledger.reserve
        mark_unknown = ledger.mark_unknown

        def settle(self, *args):
            nonlocal seconds
            ledger.settle(*args)
            seconds = 60

    result, connection = run(
        FakeResponse(json.dumps(message()).encode()),
        ledger=SlowSettlement(),
        clock=lambda: seconds,
    )

    assert connection.closed
    assert result["status"] == "late_completion"
    assert result["cost_micro_usd"] == 15
    assert ledger.unknown == []
    assert len(ledger.settled) == 1


def test_truncated_declared_body_retains_unknown(fake_smoke):
    run, ledger, _ = fake_smoke
    response = FakeResponse(json.dumps(message()).encode())
    original = response.getheader
    response.getheader = lambda name, default=None: str(len(response.getvalue()) + 4) if name.lower() == 'content-length' else original(name, default)
    result, _ = run(response)
    assert result['status'] == 'failed'
    assert ledger.unknown == [RESERVATION]
    assert ledger.settled == []


def test_provider_exceeding_output_limit_is_charged_not_passed(fake_smoke):
    run, ledger, _ = fake_smoke
    result, _ = run(FakeResponse(json.dumps(message(usage={'input_tokens': 10, 'output_tokens': 9})).encode()))
    assert result['status'] == 'unexpected_output'
    assert ledger.settled[0][1] == 55


def test_premium_service_tier_is_not_priced_as_standard(fake_smoke):
    run, ledger, _ = fake_smoke
    result, _ = run(FakeResponse(json.dumps(message(service_tier='priority')).encode()))
    assert result['status'] == 'failed'
    assert ledger.unknown == [RESERVATION]


@pytest.mark.parametrize('extra', [{'inference_geo': 'us'}, {'cache_creation': {'ephemeral_1h_input_tokens': False}}])
def test_unpriced_geo_or_invalid_cache_metadata_holds_budget(fake_smoke, extra):
    run, ledger, _ = fake_smoke
    result, _ = run(FakeResponse(json.dumps(message(usage={'input_tokens': 10, 'output_tokens': 1, **extra})).encode()))
    assert result['status'] == 'failed'
    assert ledger.unknown == [RESERVATION]


def test_cache_write_without_duration_is_not_priced_as_five_minutes(fake_smoke):
    run, ledger, _ = fake_smoke
    result, _ = run(FakeResponse(json.dumps(message(usage={'input_tokens': 10, 'output_tokens': 1, 'cache_creation_input_tokens': 1})).encode()))
    assert result['status'] == 'failed'
    assert ledger.unknown == [RESERVATION]
    assert ledger.settled == []


@pytest.mark.parametrize('speed,passed', [('standard', True), ('fast', False)])
def test_speed_tier_is_checked_before_pricing(fake_smoke, speed, passed):
    run, ledger, _ = fake_smoke
    result, _ = run(FakeResponse(json.dumps(message(usage={'input_tokens': 10, 'output_tokens': 1, 'speed': speed})).encode()))
    assert (result['status'] == 'passed') is passed
    assert bool(ledger.settled) is passed


@pytest.mark.parametrize("status", [400, 401, 429])
def test_http_failure_exposes_only_status_and_safe_diagnostics(fake_smoke, status):
    run, ledger, _ = fake_smoke
    response = FakeResponse(KEY.encode(), status=status, request_id=f"req_{KEY}")
    response.getheader = forbidden
    response.getheaders = forbidden
    response.read = forbidden
    response.read1 = forbidden

    result, connection = run(response)

    assert result["status"] == "failed"
    assert result["stage"] == "response_headers"
    assert result["reason"] == "provider_http_error"
    assert result["http_status"] == status
    assert result["billing"] == "unknown"
    assert KEY not in repr(result)
    assert connection.closed
    assert response.closed
    assert ledger.unknown == [RESERVATION]
    assert ledger.settled == []


@pytest.mark.parametrize("status", [True, 700])
def test_invalid_http_status_does_not_appear_in_diagnostics(fake_smoke, status):
    run, ledger, _ = fake_smoke
    response = FakeResponse(KEY.encode(), status=status)
    response.read = forbidden
    response.read1 = forbidden

    result, connection = run(response)

    assert result["status"] == "failed"
    assert result["stage"] == "response_headers"
    assert result["reason"] == "transport_unverified"
    assert "http_status" not in result
    assert connection.closed
    assert ledger.unknown == [RESERVATION]
    assert ledger.settled == []


def test_header_timeout_reports_stage_without_raw_exception(fake_smoke):
    run, ledger, events = fake_smoke

    result, connection = run(TimeoutError(KEY))

    assert events == ["reserve", "connect", "dispatch"]
    assert result["status"] == "failed"
    assert result["stage"] == "response_headers"
    assert result["billing"] == "unknown"
    assert "http_status" not in result
    assert KEY not in repr(result)
    assert connection.closed
    assert ledger.unknown == [RESERVATION]
    assert ledger.settled == []


def test_explicit_retry_preserves_initial_unknown_and_settles_only_new_attempt(fake_smoke, tmp_path):
    run, _, _ = fake_smoke
    ledger = EvaluationLedger(tmp_path / 'retry-ledger')
    first = ledger.reserve(10_000)
    ledger.mark_unknown(first)
    result, _ = run(FakeResponse(json.dumps(message()).encode()), ledger=ledger, retry_unknown=True)
    assert result['status'] == 'passed'
    assert ledger.snapshot()['held_micro_usd'] == 10_000
    assert ledger.snapshot()['spent_micro_usd'] == 15
    assert ledger.snapshot()['requests'] == 2
    assert ledger.snapshot()['blocked']
    with pytest.raises(EvaluationLedgerError):
        ledger.reserve(10_000, diagnostic_retry=True)


@pytest.mark.parametrize("details", [None, {"thinking_tokens": 1}])
def test_output_breakdown_does_not_add_to_total_cost(fake_smoke, details):
    run, ledger, _ = fake_smoke
    body = message(usage={
        "input_tokens": 10,
        "output_tokens": 2,
        "output_tokens_details": details,
    })

    result, _ = run(FakeResponse(json.dumps(body).encode()))

    assert result["status"] == "passed"
    assert result["cost_micro_usd"] == 20
    assert ledger.settled[0][1] == 20
    assert ledger.unknown == []


@pytest.mark.parametrize(
    "details",
    [
        {"thinking_tokens": True},
        {"thinking_tokens": -1},
        {"thinking_tokens": 2},
        {"thinking_tokens": 0, "extra_tokens": 0},
    ],
    ids=["boolean", "negative", "above-total", "extra-field"],
)
def test_unverified_output_breakdown_retains_reservation(fake_smoke, details):
    run, ledger, _ = fake_smoke
    body = message(usage={
        "input_tokens": 10,
        "output_tokens": 1,
        "output_tokens_details": details,
    })

    result, _ = run(FakeResponse(json.dumps(body).encode()))

    assert result["status"] == "failed"
    assert ledger.settled == []
    assert ledger.unknown == [RESERVATION]


@pytest.mark.parametrize("geo", [None, "global", "not_available", "us", ""])
def test_only_standard_pricing_geographies_can_settle(fake_smoke, geo):
    run, ledger, _ = fake_smoke
    body = message(usage={
        "input_tokens": 10, "output_tokens": 1, "inference_geo": geo,
    })

    result, _ = run(FakeResponse(json.dumps(body).encode()))

    if geo in (None, "global", "not_available"):
        assert result["status"] == "passed"
        assert ledger.settled[0][1] == 15
        assert ledger.unknown == []
    else:
        assert result["status"] == "failed"
        assert ledger.settled == []
        assert ledger.unknown == [RESERVATION]


@pytest.mark.parametrize(
    ("metadata", "status"),
    [
        ({"citations": None}, "passed"),
        ({"citations": []}, "passed"),
        ({"citations": [{"type": "synthetic_citation"}]}, "unexpected_output"),
        ({"unexpected_field": None}, "unexpected_output"),
    ],
)
def test_only_empty_citations_are_allowed_and_usage_is_still_settled(
    fake_smoke, metadata, status
):
    run, ledger, _ = fake_smoke
    body = message(content=[{"type": "text", "text": "OK", **metadata}])

    result, _ = run(FakeResponse(json.dumps(body).encode()))

    assert result["status"] == status
    assert ledger.settled[0][1] == 15
    assert ledger.unknown == []


def test_validation_detail_is_fixed_and_never_echoes_unknown_field(fake_smoke):
    run, ledger, _ = fake_smoke
    body = message(usage={'input_tokens': 10, 'output_tokens': 1, KEY: 1})
    result, _ = run(FakeResponse(json.dumps(body).encode()))
    assert result['validation_detail'] == 'unsupported_usage_fields'
    assert result['stage'] == 'usage_validation'
    assert KEY not in repr(result)
    assert ledger.unknown == [RESERVATION]


@pytest.fixture
def verification_ledger(tmp_path):
    directory = tmp_path / "private-receipts"
    ledger = EvaluationLedger(directory)
    first = ledger.reserve(10_000)
    ledger.mark_unknown(first)
    second = ledger.reserve(10_000, diagnostic_retry=True)
    ledger.mark_unknown(second)
    return ledger, directory


def test_final_verification_preserves_prior_holds_and_replays_offline(
    fake_smoke, verification_ledger
):
    run, _, events = fake_smoke
    ledger, directory = verification_ledger
    response = FakeResponse(json.dumps(message()).encode(), request_id="req_final")

    result, _ = run(response, ledger=ledger, final_verification=True)

    assert result["status"] == "passed"
    assert result["private_receipt_saved"] is True
    snapshot = ledger.snapshot()
    assert snapshot["requests"] == 3
    assert snapshot["held_micro_usd"] == 20_000
    assert snapshot["spent_micro_usd"] == 15
    reservation, data = ledger.load_latest_response()
    assert json.loads(data)["reservation"] == reservation
    assert json.loads(data)["request_id"] == "req_final"
    receipt = directory / f".response-{reservation}.json"
    assert receipt.stat().st_mode & 0o777 == 0o600
    assert KEY.encode() not in data
    with pytest.raises(EvaluationLedgerError):
        ledger.save_private_response(reservation, b"replacement")
    before = (directory / "ledger.json").read_bytes()
    assert api_smoke.replay_latest(ledger=ledger) == {
        "status": "replay_validated", "cost_micro_usd": 15,
        "input_tokens": 10, "output_tokens": 1, "ledger_changed": False,
    }
    assert events == ["connect", "dispatch"]
    assert (directory / "ledger.json").read_bytes() == before
    assert ledger.load_latest_response() == (reservation, data)


def test_final_verification_captures_before_usage_validation(fake_smoke, verification_ledger):
    run, _, _ = fake_smoke
    ledger, _ = verification_ledger
    body = message(usage={"input_tokens": 10, "output_tokens": 1, "unverified_tokens": 2})

    result, _ = run(
        FakeResponse(json.dumps(body).encode()), ledger=ledger, final_verification=True
    )

    assert result["status"] == "failed"
    assert result["private_receipt_saved"] is True
    assert result["stage"] == "usage_validation"
    assert ledger.snapshot()["held_micro_usd"] == 30_000
    _, data = ledger.load_latest_response()
    assert json.loads(data)["response"] == body
    assert api_smoke.replay_latest(ledger=ledger)["status"] == "failed"


@pytest.mark.parametrize(
    ("extra", "request_id"),
    [
        ({"metadata": [{"nested": [{"value": f"prefix {KEY} suffix"}]}]}, None),
        ({"metadata": [{f"key_{KEY}": 1}]}, None),
        ({}, f"req_{KEY}"),
    ],
    ids=["nested-value", "nested-key", "request-id"],
)
def test_final_verification_does_not_capture_secret_echo(
    fake_smoke, verification_ledger, extra, request_id
):
    run, _, _ = fake_smoke
    ledger, directory = verification_ledger
    response = FakeResponse(json.dumps(message(**extra)).encode(), request_id=request_id)

    result, _ = run(response, ledger=ledger, final_verification=True)

    assert result["status"] == "failed"
    assert result["private_receipt_saved"] is False
    assert result["stage"] == "private_receipt"
    assert KEY not in repr(result)
    assert ledger.snapshot()["held_micro_usd"] == 30_000
    assert list(directory.glob(".response-*.json")) == []
    assert KEY.encode() not in (directory / "ledger.json").read_bytes()


@pytest.mark.parametrize(
    "tamper",
    [
        {"reservation": "other-reservation"},
        {"model": "other-model"},
        {"response": message(model="other-model")},
    ],
    ids=["reservation", "wrapper-model", "response-model"],
)
def test_replay_rejects_unbound_receipt_without_changing_ledger(verification_ledger, tamper):
    ledger, directory = verification_ledger
    reservation = ledger.reserve(10_000, final_verification=True)
    ledger.save_private_response(reservation, json.dumps({
        "version": 1, "reservation": reservation, "model": MODEL,
        "response": message(), "request_id": None, **tamper,
    }).encode())
    before = (directory / "ledger.json").read_bytes()

    assert api_smoke.replay_latest(ledger=ledger) == {
        "status": "failed", "reason": "private_receipt_unverified", "ledger_changed": False,
    }
    assert (directory / "ledger.json").read_bytes() == before


def test_operator_diagnostic_captures_once_and_preserves_prior_holds(
    fake_smoke, verification_ledger
):
    run, _, events = fake_smoke
    ledger, directory = verification_ledger
    previous = ledger.reserve(10_000, final_verification=True)
    ledger.mark_unknown(previous)
    ledger_path = directory / "ledger.json"
    prior_entries = json.loads(ledger_path.read_bytes())["entries"]

    response = FakeResponse(json.dumps(message()).encode(), request_id="req_diagnostic")
    result, _ = run(response, ledger=ledger, operator_diagnostic=True)

    assert result["status"] == "passed"
    assert result["private_receipt_saved"] is True
    snapshot = ledger.snapshot()
    assert snapshot["requests"] == 4
    assert snapshot["held_micro_usd"] == 30_000
    assert snapshot["spent_micro_usd"] == 15
    saved_state = ledger_path.read_bytes()
    assert json.loads(saved_state)["entries"][:3] == prior_entries
    reservation, data = ledger.load_latest_response()
    assert json.loads(data)["reservation"] == reservation
    assert json.loads(data)["request_id"] == "req_diagnostic"

    repeat, connection = run(object(), ledger=ledger, operator_diagnostic=True)

    assert repeat["status"] == "failed"
    assert repeat["reason"] == "budget_unavailable"
    assert connection.requests == []
    assert events == ["connect", "dispatch"]
    assert ledger_path.read_bytes() == saved_state
    assert ledger.load_latest_response() == (reservation, data)


@pytest.mark.parametrize(
    "flags",
    [
        {"operator_diagnostic": 1},
        {"operator_diagnostic": True, "retry_unknown": True},
        {"operator_diagnostic": True, "final_verification": True},
    ],
)
def test_operator_diagnostic_requires_exclusive_boolean_selection(fake_smoke, flags):
    run, ledger, events = fake_smoke

    result, connection = run(object(), key_reader=forbidden, **flags)

    assert result["status"] == "failed"
    assert events == []
    assert ledger.reserved == []
    assert connection.requests == []
