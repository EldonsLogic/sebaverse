"""Fake-transport checks for the separately bounded Haiku 5.5 comparison."""
from datetime import datetime, timezone
import json

import pytest

from modules.providers import grounded_live as live

from .test_grounded_live import KEY, ROOT, forbid_network, rig
from .test_grounded_prompt_v3 import PACK


GRANT = ROOT / "evals/providers/grounded_v4/external-evaluation-grant.json"
NOW = datetime(2026, 12, 16, 12, tzinfo=timezone.utc)


def forbidden(*args, **kwargs):
    pytest.fail("This path must not access live dependencies")


@pytest.fixture
def v4(rig):
    ledger, connections, override, run = rig
    cases = json.loads(PACK.read_bytes())["cases"]

    class Connection(run.Connection):
        def request(self, method, path, body, headers):
            assert (method, path) == ("POST", "/v1/messages")
            self.wire = body
            super().request(method, path, body, headers)

    def factory(host, timeout):
        assert host == "api.anthropic.com" and 0 < timeout <= 30
        connection = Connection(len(connections))
        connections.append(connection)
        return connection

    for index, case in enumerate(cases):
        def synthetic_candidate(payload, *, case=case, index=index):
            source = next(iter(case["sources"]), None)
            action = case["expected_action"]
            candidate = {
                "action": action,
                "text": "What should you check first?",
                "citations": [] if action == "refuse" else [{
                    "source_id": source["id"], "version": source["version"],
                }],
            }
            payload["model"] = "claude-haiku-5-5"
            payload["id"] = f"msg_fixture_haiku55_{index}"
            payload["usage"] = {"input_tokens": 100, "output_tokens": 20}
            payload["content"][0]["text"] = json.dumps(candidate)
        override[index] = synthetic_candidate

    def run_v4(**kwargs):
        options = {"version": "v4", "now": NOW, "connection_factory": factory}
        options.update(kwargs)
        return run(**options)

    return ledger, connections, override, run_v4


def test_v4_dry_run_never_reads_credentials_ledger_or_network(monkeypatch):
    monkeypatch.setattr(live, "_default_ledger", forbidden)

    report = live.run_evaluation(
        version="v4", key_reader=forbidden, connection_factory=forbidden,
    )

    assert report["status"] == "dry_run"
    assert report["total"] == report["not_run"] == 8
    assert report["attempted"] == 0


def test_v4_dispatch_is_exact_bounded_and_preserves_legacy_holds(v4):
    ledger, connections, _, run = v4
    ledger_path = ledger._directory / "ledger.json"
    old_entries = json.loads(ledger_path.read_bytes())["entries"]
    grant = json.loads(GRANT.read_bytes())
    scope = grant["grant_id"]

    report = run()

    assert report["status"] == "completed"
    assert report["attempted"] == report["mechanical_passed"] == 8
    assert report["not_run"] == report["billing_unknown"] == 0
    assert report["semantic_review"] == "required"
    assert report["cost_micro_usd"] == 160
    assert report["scope"]["attempts"] == 8
    assert report["scope"]["remaining_micro_usd"] == grant["max_cost_micro_usd"] - 160
    assert KEY not in json.dumps(report)
    snapshot = ledger.snapshot()
    assert snapshot["held_micro_usd"] == 30_000
    assert json.loads(ledger_path.read_bytes())["entries"][:len(old_entries)] == old_entries

    entries = ledger.scope_entries(scope)
    assert len(entries) == 8
    for row, connection, entry in zip(report["cases"], connections, entries, strict=True):
        body = connection.wire
        assert connection.closed and len(connection.requests) == 1
        assert json.loads(body)["model"] == grant["model"] == "claude-haiku-5-5"
        assert json.loads(body)["max_tokens"] == grant["max_output_tokens"] == 384
        assert json.loads(body)["thinking"] == {"type": "disabled"}
        assert json.loads(body)["inference_geo"] == "global"
        assert entry["reserved"] == grant["per_request_hold_micro_usd"]
    before = ledger_path.read_bytes()
    again = run()
    assert again["status"] == "failed"
    assert len(connections) == 8
    assert ledger_path.read_bytes() == before


def test_v4_expiry_boundary_refuses_before_credentials_or_ledger(monkeypatch):
    grant = json.loads(GRANT.read_bytes())
    from datetime import datetime
    expires = datetime.fromisoformat(grant["expires_utc"].replace("Z", "+00:00"))
    monkeypatch.setattr(live, "_default_ledger", forbidden)

    assert live.preflight_evaluation(
        version="v4", now=expires.replace(microsecond=0),
    )["status"] == "failed"
    report = live.run_evaluation(
        version="v4", live=True, now=expires, key_reader=forbidden,
        connection_factory=forbidden,
    )
    assert report["status"] == "failed"
    assert report["reason"] == "grant_expired_or_price_unreviewed"
    assert report["attempted"] == 0 and report["not_run"] == 8


def test_v4_replay_is_offline_and_does_not_change_reservations(v4, monkeypatch):
    ledger, connections, _, run = v4
    assert run()["status"] == "completed"
    ledger_path = ledger._directory / "ledger.json"
    before = ledger_path.read_bytes()
    monkeypatch.setattr(live, "make_authenticated_factory", forbidden)
    monkeypatch.setattr(ledger, "reserve_scoped", forbidden)
    monkeypatch.setattr(ledger, "settle", forbidden)

    replay = live.replay_evaluation(version="v4", ledger=ledger)

    assert replay["status"] == "replay_completed"
    assert replay["content_only"] is True and replay["ledger_changed"] is False
    assert replay["mechanical_passed"] == 8
    assert len(connections) == 8
    assert ledger_path.read_bytes() == before


def test_v4_billed_mechanical_failure_is_charged(v4):
    ledger, connections, override, run = v4
    original = override[0]

    def invalid_json(payload):
        original(payload)
        payload["content"][0]["text"] = "not JSON"

    override[0] = invalid_json
    report = run()

    assert report["status"] == "completed"
    assert report["mechanical_failed"] == 1
    assert report["mechanical_passed"] == 7
    assert report["billing_unknown"] == 0
    assert report["cost_micro_usd"] == 160
    assert ledger.snapshot()["spent_micro_usd"] == 160 + 36
    assert len(connections) == 8


@pytest.mark.parametrize("block_type", [[], {}], ids=["list-type", "object-type"])
def test_v4_unhashable_content_type_is_charged_and_replays_as_mechanical_failure(v4, block_type):
    ledger, connections, override, run = v4
    original = override[0]

    def malformed_block(payload):
        original(payload)
        payload["content"][0] = {"type": block_type, "text": "fixture"}

    override[0] = malformed_block
    report = run()

    assert report["status"] == "completed"
    assert report["attempted"] == 8
    assert report["mechanical_failed"] == 1
    assert report["mechanical_passed"] == 7
    assert report["billing_unknown"] == 0
    assert report["cost_micro_usd"] == 160
    assert ledger.snapshot()["spent_micro_usd"] == 160 + 36
    assert len(connections) == 8

    replay = live.replay_evaluation(version="v4", ledger=ledger)
    assert replay["status"] == "replay_completed"
    assert replay["mechanical_failed"] == 1
    assert replay["mechanical_passed"] == 7
    assert replay["billing_unknown"] == 0


def test_v4_unpriced_server_tool_use_stops_with_hold_and_offline_replay(v4, monkeypatch):
    ledger, connections, override, run = v4
    ledger_path = ledger._directory / "ledger.json"
    old_entries = json.loads(ledger_path.read_bytes())["entries"]
    original = override[0]

    def unsupported_tool(payload):
        original(payload)
        payload["usage"]["server_tool_use"] = {"web_search_requests": 1}

    override[0] = unsupported_tool
    report = run()

    assert report["status"] == "stopped"
    assert report["attempted"] == report["billing_unknown"] == 1
    assert report["not_run"] == 7
    assert report["mechanical_passed"] == 0
    assert report["cost_micro_usd"] == 0
    assert report["held_micro_usd"] == 20_000
    assert ledger.snapshot()["held_micro_usd"] == 50_000
    assert json.loads(ledger_path.read_bytes())["entries"][:len(old_entries)] == old_entries
    assert len(connections) == 1
    assert KEY not in json.dumps(report)

    before = ledger_path.read_bytes()
    monkeypatch.setattr(live, "make_authenticated_factory", forbidden)
    monkeypatch.setattr(ledger, "reserve_scoped", forbidden)
    monkeypatch.setattr(ledger, "settle", forbidden)
    replay = live.replay_evaluation(version="v4", ledger=ledger)
    assert replay["status"] == "replay_completed"
    assert replay["billing_unknown"] == 1
    assert replay["mechanical_passed"] == 0
    assert replay["ledger_changed"] is False
    assert len(connections) == 1
    assert ledger_path.read_bytes() == before


def test_v4_unexpected_thinking_is_priced_then_stops(v4):
    ledger, connections, override, run = v4
    original = override[0]

    def unexpected_thinking(payload):
        original(payload)
        payload["usage"]["output_tokens_details"] = {"thinking_tokens": 3}

    override[0] = unexpected_thinking
    report = run()

    assert report["status"] == "stopped"
    assert report["attempted"] == 1 and report["not_run"] == 7
    assert report["billing_unknown"] == 0
    assert report["cost_micro_usd"] == 20
    assert report["operational_failed"] == 1
    assert report["cases"][0]["reason"] == "unexpected_thinking"
    assert ledger.snapshot()["spent_micro_usd"] == 20 + 36
    assert ledger.snapshot()["held_micro_usd"] == 30_000
    assert len(connections) == 1


def test_v4_refuses_v3_grant_without_reading_key_or_connecting(monkeypatch):
    report = live.run_evaluation(
        version="v4", grant_path=ROOT / "evals/providers/grounded_v3/external-evaluation-grant.json",
        live=True, now=NOW, key_reader=forbidden, connection_factory=forbidden,
    )
    assert report["status"] == "failed"
    assert report["reason"] == "grant_unverified"
    assert report["attempted"] == 0



def test_v4_expired_original_cannot_replace_renewed_grant(monkeypatch):
    monkeypatch.setattr(live, "_default_ledger", forbidden)
    report = live.run_evaluation(
        version="v4", live=True,
        grant_path=GRANT.with_name("expired-grant-20261216.json"),
        now=datetime(2026, 12, 17, 12, tzinfo=timezone.utc),
        key_reader=forbidden, connection_factory=forbidden,
    )
    assert report["status"] == "failed"
    assert report["reason"] == "grant_unverified"
    assert report["attempted"] == 0
