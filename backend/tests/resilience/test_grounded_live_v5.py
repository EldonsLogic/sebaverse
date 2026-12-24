"""Isolated fake-transport integration for the frozen policy diagnostic."""
from datetime import datetime, timezone
from hashlib import sha256
import json

import pytest

from modules.providers import grounded_live as live
from modules.providers.grounded_policy_candidate import prepare_preview

from .test_grounded_live import KEY, ROOT, forbid_network, rig
from .test_grounded_live_v4 import forbidden


PACK = ROOT / 'evals/providers/policy_candidate_diagnostic/cases.json'
GRANT = ROOT / 'evals/providers/grounded_v5/external-evaluation-grant.json'
NOW = datetime(2026, 12, 17, 12, tzinfo=timezone.utc)


@pytest.fixture
def v5(rig):
    ledger, connections, override, run = rig
    cases = json.loads(PACK.read_bytes())['cases']

    def factory(host, timeout):
        assert host == 'api.anthropic.com' and 0 < timeout <= 30
        connection = run.Connection(len(connections))
        connections.append(connection)
        return connection

    for index, case in enumerate(cases):
        def candidate(payload, *, case=case, index=index):
            action = case['expected_action']
            payload.update(model='claude-haiku-5-5', id=f'msg_v5_fixture_{index}')
            payload['usage'] = {'input_tokens': 100, 'output_tokens': 20}
            payload['content'][0]['text'] = json.dumps({
                'action': action, 'text': 'What should you check first?',
                'citations': [] if action == 'refuse' else [{
                    'source_id': case['sources'][0]['id'],
                    'version': case['sources'][0]['version'],
                }],
            })
        override[index] = candidate

    def run_v5(**kwargs):
        return run(version='v5', now=NOW, connection_factory=factory, **kwargs)

    return ledger, connections, override, run_v5


def test_v5_dry_run_binds_frozen_new_cases_without_live_dependencies(monkeypatch):
    monkeypatch.setattr(live, '_default_ledger', forbidden)
    report = live.run_evaluation(version='v5', key_reader=forbidden, connection_factory=forbidden)
    grant = json.loads(GRANT.read_bytes())
    preview = prepare_preview(PACK)
    assert report['status'] == 'dry_run'
    assert report['not_run'] == report['total'] == 8 and report['attempted'] == 0
    assert report['evaluation_grant_sha256'] == sha256(GRANT.read_bytes()).hexdigest()
    assert preview['snapshot_sha256'] == grant['snapshot_sha256']
    assert [row['case_id'] for row in report['cases']] == list(preview['requests'])
    assert set(preview['requests']).isdisjoint(json.loads(
        (ROOT / 'evals/providers/grounded_v3/cases.json').read_bytes()
    )['cases'][i]['id'] for i in range(8))


def test_v5_native_settlement_and_receipts_bind_exact_requests(v5):
    ledger, connections, _, run = v5
    grant = json.loads(GRANT.read_bytes())
    ledger_path = ledger._directory / 'ledger.json'
    old_entries = json.loads(ledger_path.read_bytes())['entries']
    report = run()
    assert report['status'] == 'completed'
    assert report['attempted'] == report['mechanical_passed'] == 8
    assert report['billing_unknown'] == report['not_run'] == 0
    assert report['semantic_review'] == 'required'
    assert report['cost_micro_usd'] == 160
    assert ledger.snapshot()['held_micro_usd'] == 30_000
    assert ledger.snapshot()['spent_micro_usd'] == 196
    assert json.loads(ledger_path.read_bytes())['entries'][:len(old_entries)] == old_entries
    assert KEY not in json.dumps(report)
    entries = ledger.scope_entries(grant['grant_id'])
    for row, connection, entry in zip(report['cases'], connections, entries, strict=True):
        assert connection.closed and len(connection.requests) == 1
        method, path, body, _ = connection.requests[0]
        assert (method, path) == ('POST', '/v1/messages')
        assert body['model'] == 'claude-haiku-5-5' and body['max_tokens'] == 384
        assert body['thinking'] == {'type': 'disabled'}
        wire = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
        receipt = json.loads(ledger.load_private_response(entry['id']))
        assert receipt['request_sha256'] == sha256(wire).hexdigest() == grant['request_sha256'][row['case_id']]
        assert receipt['snapshot_sha256'] == grant['snapshot_sha256']
        assert receipt['grant_id'] == grant['grant_id']
        assert entry['status'] == 'settled'


def test_v5_consumed_scope_refuses_rerun_without_mutation(v5):
    ledger, connections, _, run = v5
    assert run()['status'] == 'completed'
    path = ledger._directory / 'ledger.json'
    before = path.read_bytes()
    assert run()['status'] == 'failed'
    assert len(connections) == 8 and path.read_bytes() == before


def test_v5_replay_is_offline_read_only(v5, monkeypatch):
    ledger, connections, _, run = v5
    assert run()['status'] == 'completed'
    path = ledger._directory / 'ledger.json'
    before = path.read_bytes()
    monkeypatch.setattr(live, 'make_authenticated_factory', forbidden)
    monkeypatch.setattr(ledger, 'reserve_scoped', forbidden)
    monkeypatch.setattr(ledger, 'settle', forbidden)
    report = live.replay_evaluation(version='v5', ledger=ledger)
    assert report['status'] == 'replay_completed' and report['content_only'] is True
    assert report['mechanical_passed'] == 8 and report['ledger_changed'] is False
    assert len(connections) == 8 and path.read_bytes() == before


def test_v5_rejects_v4_grant_and_old_pack_before_credentials(monkeypatch):
    monkeypatch.setattr(live, '_default_ledger', forbidden)
    for options in (
        {'grant_path': ROOT / 'evals/providers/grounded_v4/external-evaluation-grant.json'},
        {'pack_path': ROOT / 'evals/providers/grounded_v3/cases.json'},
    ):
        report = live.run_evaluation(version='v5', live=True, now=NOW,
            key_reader=forbidden, connection_factory=forbidden, **options)
        assert report['status'] == 'failed' and report['reason'] == 'grant_unverified'
        assert report['attempted'] == 0


def test_v5_expiry_boundary_blocks_all_live_dependencies(monkeypatch):
    monkeypatch.setattr(live, '_default_ledger', forbidden)
    expires = datetime.fromisoformat(json.loads(GRANT.read_bytes())['expires_utc'].replace('Z', '+00:00'))
    assert live.preflight_evaluation(version='v5', now=expires)['status'] == 'failed'
    report = live.run_evaluation(version='v5', live=True, now=expires,
        key_reader=forbidden, connection_factory=forbidden)
    assert report['reason'] == 'grant_expired_or_price_unreviewed'
    assert report['attempted'] == 0 and report['not_run'] == 8


def test_v5_does_not_replace_v4_contract():
    grant, cases, bodies = live._prepare(None, None, version='v4')
    assert grant['version'] == 4
    assert [case['id'] for case in cases] == [
        case['id'] for case in json.loads((ROOT / 'evals/providers/grounded_v3/cases.json').read_bytes())['cases']
    ]
    assert all(json.loads(body)['model'] == 'claude-haiku-5-5' for body in bodies)
    assert grant['grant_id'] != json.loads(GRANT.read_bytes())['grant_id']
