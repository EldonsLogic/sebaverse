"""Sonnet comparison uses fake transport and the exact frozen V5 policy."""
from datetime import datetime, timezone
from hashlib import sha256
import json

import pytest

from modules.providers import grounded_live as live
from modules.providers.grounded_policy_candidate import prepare_preview as v5_preview
from modules.providers.grounded_sonnet55 import prepare_preview
from .test_grounded_live import KEY, ROOT, forbid_network, rig
from .test_grounded_live_v4 import forbidden
from .test_grounded_live_v5 import PACK, v5

GRANT = ROOT / 'evals/providers/grounded_v6/external-evaluation-grant.json'
NOW = datetime(2026, 12, 17, 12, tzinfo=timezone.utc)


@pytest.fixture
def v6(v5, rig):
    ledger, connections, override, _ = v5
    # Reuse the existing fake fixture, with only the response model changed.
    for index, candidate in list(override.items()):
        def sonnet(payload, candidate=candidate):
            candidate(payload)
            payload['model'] = 'claude-sonnet-5-5'
        override[index] = sonnet

    def run(**kwargs):
        def factory(host, timeout):
            assert host == 'api.anthropic.com' and 0 < timeout <= 30
            connection = rig[3].Connection(len(connections))
            connections.append(connection)
            return connection
        return rig[3](version='v6', now=NOW, connection_factory=factory, **kwargs)
    return ledger, connections, override, run


def test_v6_preview_changes_only_model_and_thinking_and_binds_grant(monkeypatch):
    monkeypatch.setattr(live, '_default_ledger', forbidden)
    previous, preview = v5_preview(PACK), prepare_preview(PACK)
    grant = json.loads(GRANT.read_bytes())
    assert preview['dispatch_authorized'] is False
    assert preview['snapshot_sha256'] == grant['snapshot_sha256']
    assert sha256((GRANT.parent / 'execution-manifest.json').read_bytes()).hexdigest() == grant['manifest_sha256']
    manifest = json.loads((GRANT.parent / 'execution-manifest.json').read_bytes())
    for relative, digest in manifest['files'].items():
        assert sha256((ROOT / relative).read_bytes()).hexdigest() == digest
    assert grant['max_calls'] == 8 and grant['max_cost_micro_usd'] == 250_000
    assert grant['per_request_hold_micro_usd'] == 20_000
    assert set(preview['requests']) == set(previous['requests'])
    for case_id, request in preview['requests'].items():
        expected = dict(previous['requests'][case_id], model='claude-sonnet-5-5',
                        thinking={'type': 'between_tools'})
        assert request == expected
    report = live.run_evaluation(version='v6', key_reader=forbidden, connection_factory=forbidden)
    assert report['status'] == 'dry_run' and report['not_run'] == 8
    assert report['evaluation_grant_sha256'] == sha256(GRANT.read_bytes()).hexdigest()


def test_v6_settles_exact_request_receipts_and_consumes_scope(v6, monkeypatch):
    ledger, connections, _, run = v6
    grant = json.loads(GRANT.read_bytes())
    report = run()
    assert report['status'] == 'completed'
    assert report['attempted'] == report['mechanical_passed'] == 8
    assert report['cost_micro_usd'] == 3200 and report['billing_unknown'] == 0
    assert ledger.snapshot()['held_micro_usd'] == 30_000
    assert ledger.snapshot()['spent_micro_usd'] == 3236
    assert KEY not in json.dumps(report)
    for row, connection, entry in zip(report['cases'], connections,
                                    ledger.scope_entries(grant['grant_id']), strict=True):
        assert connection.closed and len(connection.requests) == 1
        method, path, body, _ = connection.requests[0]
        assert (method, path) == ('POST', '/v1/messages')
        wire = json.dumps(body, ensure_ascii=False, sort_keys=True,
                          separators=(',', ':'), allow_nan=False).encode()
        receipt = json.loads(ledger.load_private_response(entry['id']))
        assert receipt['request_sha256'] == sha256(wire).hexdigest() == grant['request_sha256'][row['case_id']]
        assert receipt['snapshot_sha256'] == grant['snapshot_sha256']
        assert receipt['grant_id'] == grant['grant_id'] and entry['status'] == 'settled'
    ledger_path = ledger._directory / 'ledger.json'
    before = ledger_path.read_bytes()
    assert run()['status'] == 'failed' and len(connections) == 8
    monkeypatch.setattr(live, 'make_authenticated_factory', forbidden)
    monkeypatch.setattr(ledger, 'reserve_scoped', forbidden)
    monkeypatch.setattr(ledger, 'settle', forbidden)
    replay = live.replay_evaluation(version='v6', ledger=ledger)
    assert replay['status'] == 'replay_completed' and replay['mechanical_passed'] == 8
    assert replay['ledger_changed'] is False and ledger_path.read_bytes() == before


@pytest.mark.parametrize('failure', ['native_unknown', 'thinking'])
def test_v6_stops_without_retry_on_unknown_usage_or_unexpected_thinking(v6, failure):
    ledger, connections, override, run = v6
    candidate = override[0]
    def response(payload):
        candidate(payload)
        if failure == 'native_unknown':
            payload['usage']['unreviewed_unit'] = 1
        else:
            payload['usage']['output_tokens_details'] = {'thinking_tokens': 1}
    override[0] = response
    report = run()
    assert report['status'] == 'stopped' and report['attempted'] == 1
    assert report['not_run'] == 7 and report['mechanical_passed'] == 0
    assert len(connections) == 1 and connections[0].closed
    assert report['billing_unknown'] == (1 if failure == 'native_unknown' else 0)
    if failure == 'thinking':
        assert report['cases'][0]['reason'] == 'unexpected_thinking'
        assert report['cost_micro_usd'] == 400
    assert run()['status'] == 'failed' and len(connections) == 1


def test_v6_expiry_and_foreign_grant_fail_before_credentials(monkeypatch):
    monkeypatch.setattr(live, '_default_ledger', forbidden)
    for options in ({'now': datetime(2026, 12, 18, tzinfo=timezone.utc)},
                    {'now': NOW, 'grant_path': ROOT / 'evals/providers/grounded_v5/external-evaluation-grant.json'}):
        report = live.run_evaluation(version='v6', live=True, key_reader=forbidden,
                                     connection_factory=forbidden, **options)
        assert report['status'] == 'failed' and report['attempted'] == 0


def test_v5_contract_remains_haiku_with_disabled_thinking():
    grant, _, bodies = live._prepare(None, None, version='v5')
    assert grant['version'] == 5 and grant['model'] == 'claude-haiku-5-5'
    assert all(json.loads(body)['thinking'] == {'type': 'disabled'} for body in bodies)


def test_v6_auth_rejects_invalid_keys_origin_and_timeout_before_connection():
    from modules.providers.sonnet55_authentication import make_authenticated_factory
    for key in (None, '', 'short', 'x' * 513, 'bad\ncredential-that-is-long'):
        with pytest.raises(ValueError):
            make_authenticated_factory('anthropic', 'claude-sonnet-5-5', enabled=True,
                environ={'ANTHROPIC_API_KEY': key}, connection_type=forbidden)
    factory = make_authenticated_factory('anthropic', 'claude-sonnet-5-5', enabled=True,
        environ={'ANTHROPIC_API_KEY': KEY}, connection_type=forbidden)
    for host, timeout in [('evil.example', 15), ('api.anthropic.com', 0),
                          ('api.anthropic.com', True), ('api.anthropic.com', float('nan'))]:
        with pytest.raises(ValueError):
            factory(host, timeout)


def test_v6_auth_uses_verified_tls_and_injects_credentials_only_at_dispatch():
    import ssl
    from modules.providers.sonnet55_authentication import make_authenticated_factory
    calls = []
    class Connection:
        def __init__(self, host, *, timeout, context):
            assert host == 'api.anthropic.com' and timeout == 15
            assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
        def request(self, method, path, body=None, headers=None, **kwargs):
            calls.append((method, path, body, headers))
    factory = make_authenticated_factory('anthropic', 'claude-sonnet-5-5', enabled=True,
        environ={'ANTHROPIC_API_KEY': KEY}, connection_type=Connection)
    connection = factory('api.anthropic.com', 15)
    assert calls == []
    connection.request('POST', '/v1/messages', body=b'{}', headers={'content-type': 'application/json'})
    assert calls[0][3]['x-api-key'] == KEY
    assert calls[0][3]['anthropic-version'] == '2023-06-01'
