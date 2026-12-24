"""Verify the separately authorized v3 execution path with fake transport."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json

import pytest

from modules.providers import grounded_live as live
from modules.providers.grounded_eval import load_pack

from .test_grounded_live import KEY, ROOT, forbid_network, rig
from .test_grounded_prompt_v3 import PACK, canonical

GRANT = PACK.with_name("external-evaluation-grant.json")
NOW = datetime(2026, 12, 15, 18, tzinfo=timezone.utc)


def forbidden(*args, **kwargs):
    pytest.fail("This path must not access live dependencies")


@pytest.fixture
def v3(rig):
    ledger, connections, override, run = rig
    cases = load_pack(PACK)["cases"]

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

    def synthetic_candidate(case, index):
        def rewrite(payload):
            source = next(iter(case["sources"]), None)
            action = case["expected_action"]
            candidate = {
                "action": action,
                "text": "What should you check first?",
                "citations": [] if action == "refuse" else [{
                    "source_id": source["id"], "version": source["version"],
                }],
            }
            payload["id"] = f"msg_fixture_grounded_v3_{index}"
            payload["content"][0]["text"] = json.dumps(candidate)
        return rewrite

    for index, case in enumerate(cases):
        override[index] = synthetic_candidate(case, index)

    def run_v3(**kwargs):
        options = {"version": "v3", "now": NOW, "connection_factory": factory}
        options.update(kwargs)
        return run(**options)

    return ledger, connections, override, run_v3


def test_v3_dry_run_is_inert(monkeypatch):
    monkeypatch.setattr(live, "_default_ledger", forbidden)

    report = live.run_evaluation(version="v3", key_reader=forbidden, connection_factory=forbidden)

    assert report["status"] == "dry_run"
    assert report["total"] == report["not_run"] == 8
    assert report["attempted"] == 0


def test_v3_exact_dispatch_preserves_legacy_holds_and_consumes_scope(v3):
    ledger, connections, _, run = v3
    ledger_path = ledger._directory / "ledger.json"
    legacy = json.loads(ledger_path.read_bytes())["entries"]
    grant = json.loads(GRANT.read_bytes())
    scope = grant["grant_id"]

    report = run()

    assert report["status"] == "completed"
    assert report["attempted"] == report["mechanical_passed"] == 8
    assert report["semantic_review"] == "required"
    assert report["evaluation_grant_sha256"] == sha256(GRANT.read_bytes()).hexdigest()
    assert report["scope"]["remaining_micro_usd"] == 250_000 - report["cost_micro_usd"]
    assert KEY not in json.dumps(report)
    assert ledger.snapshot()["held_micro_usd"] == 30_000
    assert json.loads(ledger_path.read_bytes())["entries"][:len(legacy)] == legacy

    for row, connection, entry in zip(report["cases"], connections, ledger.scope_entries(scope), strict=True):
        body = connection.wire
        assert connection.closed and len(connection.requests) == 1
        assert body == canonical(json.loads(body))
        assert sha256(body).hexdigest() == grant["request_sha256"][row["case_id"]]
        assert json.loads(body)["max_tokens"] == 384
        assert entry["reserved"] == 20_000

    before = ledger_path.read_bytes()
    again = run()
    assert again["status"] == "failed"
    assert len(connections) == 8
    assert ledger_path.read_bytes() == before


@pytest.mark.parametrize("other_pack", ["grounded_v1", "grounded_v2"])
def test_v3_refuses_other_grant_before_key_or_connection(other_pack):
    grant_path = ROOT / f"evals/providers/{other_pack}/external-evaluation-grant.json"

    report = live.run_evaluation(
        version="v3", grant_path=grant_path, live=True, now=NOW,
        key_reader=forbidden, connection_factory=forbidden,
    )

    assert report["status"] == "failed"
    assert report["reason"] == "grant_unverified"


def test_v3_expiry_boundary_refuses_before_key_or_ledger(monkeypatch):
    expires = datetime(2026, 12, 17, tzinfo=timezone.utc)
    monkeypatch.setattr(live, "_default_ledger", forbidden)
    assert live.preflight_evaluation(
        version="v3", now=expires - timedelta(microseconds=1),
    ) == {"status": "ready"}

    report = live.run_evaluation(
        version="v3", live=True, now=expires, key_reader=forbidden,
        connection_factory=forbidden,
    )

    assert report["status"] == "failed"
    assert report["reason"] == "grant_expired_or_price_unreviewed"
    assert report["not_run"] == 8
    assert report["attempted"] == 0


def test_v3_keeps_fenced_reply_as_paid_mechanical_failure(v3):
    ledger, connections, override, run = v3
    rewrite = override[0]

    def fenced(payload):
        rewrite(payload)
        text_block = payload["content"][0]
        text_block["text"] = "```json\n" + text_block["text"] + "\n```"

    override[0] = fenced
    report = run()

    assert report["attempted"] == 8
    assert report["mechanical_failed"] == 1
    assert report["mechanical_passed"] == 7
    assert report["billing_unknown"] == 0
    assert report["cost_micro_usd"] == 1600
    assert ledger.snapshot()["held_micro_usd"] == 30_000
    assert len(connections) == 8


def test_v3_replay_is_offline_and_leaves_reservations_untouched(v3, monkeypatch):
    ledger, connections, _, run = v3
    assert run()["status"] == "completed"
    ledger_path = ledger._directory / "ledger.json"
    before = ledger_path.read_bytes()
    monkeypatch.setattr(live, "make_authenticated_factory", forbidden)
    monkeypatch.setattr(ledger, "reserve_scoped", forbidden)
    monkeypatch.setattr(ledger, "settle", forbidden)

    replay = live.replay_evaluation(version="v3", ledger=ledger)

    assert replay["status"] == "replay_completed"
    assert replay["content_only"] is True
    assert replay["ledger_changed"] is False
    assert replay["mechanical_passed"] == 8
    assert len(connections) == 8
    assert ledger_path.read_bytes() == before
