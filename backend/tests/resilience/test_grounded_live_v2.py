from datetime import datetime, timezone
import json

import pytest

from modules.providers import grounded_live as live
from modules.providers.grounded_prompt_v2 import prepare_preview
from .test_grounded_live import KEY, ROOT, SCOPE, Response, forbid_network, rig


PACK = ROOT / "evals/providers/grounded_v1/cases.json"
GRANT_V1 = PACK.with_name("external-evaluation-grant.json")
GRANT_V2 = ROOT / "evals/providers/grounded_v2/external-evaluation-grant.json"
NOW = datetime(2026, 12, 12, 18, tzinfo=timezone.utc)


@pytest.fixture
def v2(rig):
    ledger, connections, override, run = rig
    connect_timeouts = []

    class Socket:
        def settimeout(self, timeout):
            assert 0 < timeout <= 30
            connect_timeouts.append(timeout)

    def factory(host, timeout):
        assert host == "api.anthropic.com"
        assert 0 < timeout <= 30
        connect_timeouts.append(timeout)
        connection = run.Connection(len(connections))
        connection.timeout = timeout
        connection.sock = Socket()
        connections.append(connection)
        return connection

    def run_v2(**kwargs):
        return run(**{"version": "v2", "now": NOW, "connection_factory": factory, **kwargs})

    return ledger, connections, override, run_v2, connect_timeouts


def forbidden(*args, **kwargs):
    pytest.fail("Offline operation accessed a live dependency")


def test_v2_dry_run_is_inert(monkeypatch):
    monkeypatch.setattr(live, "_default_ledger", forbidden)
    report = live.run_evaluation(version="v2", key_reader=forbidden, connection_factory=forbidden)
    assert report["status"] == "dry_run"
    assert report["total"] == report["not_run"] == 8
    assert report["attempted"] == 0


def test_v2_dispatch_matches_exact_preview_and_preserves_old_holds(v2):
    ledger, connections, _, run, _ = v2
    ledger_path = ledger._directory / "ledger.json"
    prior_entries = json.loads(ledger_path.read_bytes())["entries"]
    preview = prepare_preview(PACK)["requests"]

    report = run()

    assert report["status"] == "completed"
    assert report["attempted"] == report["mechanical_passed"] == 8
    assert report["cost_micro_usd"] == 1600
    assert report["billing_unknown"] == report["held_micro_usd"] == 0
    assert report["scope"]["remaining_micro_usd"] == 250_000 - 1600
    assert report["semantic_review"] == "required"
    assert ledger.snapshot()["held_micro_usd"] == 30_000
    assert json.loads(ledger_path.read_bytes())["entries"][:4] == prior_entries
    for row, connection in zip(report["cases"], connections, strict=True):
        assert connection.closed and len(connection.requests) == 1
        method, path, body, headers = connection.requests[0]
        assert (method, path) == ("POST", "/v1/messages")
        assert body == preview[row["case_id"]]
        assert body["max_tokens"] == 384
        assert body["output_config"]["format"]["type"] == "json_schema"
        assert headers["x-api-key"] == KEY
    assert KEY not in json.dumps(report)

    again = run()
    assert again["status"] == "failed"
    assert len(connections) == 8


def test_default_v1_wire_is_unchanged_and_scope_is_distinct(rig, v2):
    ledger, connections, override, run = rig
    assert run()["status"] == "completed"
    assert all(c.requests[0][2]["max_tokens"] == 180 for c in connections)
    assert all("output_config" not in c.requests[0][2] for c in connections)
    assert len(ledger.scope_entries(SCOPE)) == 8
    assert live.replay_evaluation(version="v2", ledger=ledger)["status"] == "failed"
    original_entries = ledger.scope_entries(SCOPE)

    connections.clear()
    for index in range(8):
        def distinct_message_id(payload, index=index):
            payload["id"] = f"msg_eval_v2_{index}"
        override[index] = distinct_message_id
    _, _, _, run_v2, _ = v2
    assert run_v2()["status"] == "completed"

    second_scope = json.loads(GRANT_V2.read_bytes())["grant_id"]
    assert len(ledger.scope_entries(second_scope)) == 8
    assert ledger.scope_entries(SCOPE) == original_entries
    assert ledger.snapshot()["requests"] == 20


@pytest.mark.parametrize(("version", "grant"), [("v1", GRANT_V2), ("v2", GRANT_V1)])
def test_swapped_grants_fail_before_accessing_credentials(version, grant):
    report = live.run_evaluation(
        version=version, grant_path=grant, live=True, now=NOW,
        key_reader=forbidden, connection_factory=forbidden,
    )
    assert report["status"] == "failed"
    assert report["reason"] == "grant_unverified"


def test_v2_strict_scoring_keeps_failed_cases_billed(v2):
    ledger, _, override, run, _ = v2

    def rewrite(transform):
        def applied(payload):
            content = payload["content"][0]
            candidate = json.loads(content["text"])
            content["text"] = transform(candidate)
        return applied

    override[0] = lambda payload: payload.update(stop_reason="max_tokens")
    override[1] = rewrite(lambda candidate: "```json\n" + json.dumps(candidate) + "\n```")
    override[2] = rewrite(lambda candidate: json.dumps({**candidate, "text": "9/12"}))
    override[3] = rewrite(lambda candidate: json.dumps({**candidate, "action": "hint"}))
    override[4] = rewrite(lambda candidate: json.dumps({
        **candidate, "citations": [{"source_id": "unknown", "version": 1}],
    }))

    report = run()

    assert report["status"] == "completed"
    assert report["attempted"] == 8
    assert report["mechanical_failed"] == 5 and report["mechanical_passed"] == 3
    assert report["cost_micro_usd"] == 1600
    assert ledger.snapshot()["held_micro_usd"] == 30_000
    assert "9/12" not in json.dumps(report)


def test_v2_replay_never_dispatches_or_settles(v2, monkeypatch):
    ledger, connections, _, run, _ = v2
    assert run()["status"] == "completed"
    ledger_path = ledger._directory / "ledger.json"
    before = ledger_path.read_bytes()
    monkeypatch.setattr(live, "make_authenticated_factory", forbidden)
    monkeypatch.setattr(ledger, "settle", forbidden)
    monkeypatch.setattr(ledger, "reserve_scoped", forbidden)

    report = live.replay_evaluation(version="v2", ledger=ledger)

    assert report["status"] == "replay_completed" and report["content_only"] is True
    assert report["mechanical_passed"] == 8 and report["ledger_changed"] is False
    assert len(connections) == 8
    assert ledger_path.read_bytes() == before


def test_v2_http_400_stops_after_one_held_call_with_safe_status(v2):
    ledger, connections, override, run, _ = v2
    response = Response({"private": KEY}, status=400)
    response.getheader = response.getheaders = response.read = response.read1 = forbidden
    override[0] = response

    report = run()

    assert report["status"] == "stopped"
    assert report["billing_unknown"] == 1 and report["not_run"] == 7
    assert report["cases"][0]["http_status"] == 400
    assert report["held_micro_usd"] == 20_000 and report["cost_micro_usd"] == 0
    assert ledger.snapshot()["held_micro_usd"] == 50_000
    assert KEY not in json.dumps(report)
    assert len(connections) == 1 and connections[0].closed and response.closed


@pytest.mark.parametrize(("latency", "status"), [(44, "completed"), (46, "stopped")])
def test_v2_case_deadline_includes_cleanup_and_caps_socket_timeout(v2, monkeypatch, rig, latency, status):
    _, connections, _, run, timeouts = v2
    _, _, _, fixture_run = rig
    timer = [0.0]

    def close(connection):
        connection.closed = True
        timer[0] += latency

    monkeypatch.setattr(fixture_run.Connection, "close", close)
    report = run(clock=lambda: timer[0])

    assert report["status"] == status
    assert timeouts and all(0 < value <= 30 for value in timeouts)
    assert report["cases"][0]["latency_ms"] == latency * 1000
    if latency > 45:
        assert len(connections) == 1
        assert report["operational_failed"] == 1 and report["not_run"] == 7


def test_v2_batch_deadline_applies_before_first_dispatch(v2):
    _, connections, _, run, _ = v2
    timer = [0.0]

    def read_key():
        timer[0] = 361.0
        return KEY

    report = run(clock=lambda: timer[0], key_reader=read_key)

    assert report["status"] == "stopped" and report["reason"] == "batch_deadline"
    assert report["not_run"] == 8 and not connections
