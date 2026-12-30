import io
import json
import socket
from datetime import datetime, timezone
from pathlib import Path

import pytest

from modules.providers import grounded_live as live
from modules.providers.grounded_eval import load_pack
from modules.providers.operator_budget import EvaluationLedger

ROOT = Path(__file__).resolve().parents[3]
NOW = datetime(2026, 12, 11, 18, tzinfo=timezone.utc)
KEY = 'synthetic-grounded-evaluation-secret'
SCOPE = 'grounded-v1-anthropic-20261211'


@pytest.fixture(autouse=True)
def forbid_network(monkeypatch):
    def forbidden(*a, **k):
        pytest.fail('Test attempted real network or credential use')
    monkeypatch.setattr(socket, 'socket', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)


class Response(io.BytesIO):
    def __init__(self, payload, status=200):
        super().__init__(json.dumps(payload).encode())
        self.status = status
    def getheader(self, name, default=None):
        return {'content-type': 'application/json', 'content-length': str(len(self.getvalue())),
                'request-id': 'req_fixture'}.get(name.lower(), default)
    def getheaders(self):
        return [('Content-Type', 'application/json'), ('Content-Length', str(len(self.getvalue())))]
    def read1(self, size=-1):
        return self.read(size)


@pytest.fixture
def rig(tmp_path):
    ledger = EvaluationLedger(tmp_path / 'budget')
    first = ledger.reserve(10_000); ledger.mark_unknown(first)
    second = ledger.reserve(10_000, diagnostic_retry=True); ledger.mark_unknown(second)
    third = ledger.reserve(10_000, final_verification=True); ledger.mark_unknown(third)
    last = ledger.reserve(10_000, operator_diagnostic=True)
    ledger.settle(last, 36, {'model': 'claude-haiku-4-5-20251001', 'message_id': 'msg_prior',
                           'price_version': 'haiku4.5-20261211', 'input_tokens': 11, 'output_tokens': 5})
    pack = load_pack(ROOT / 'evals/providers/grounded_v1/cases.json')
    connections = []
    override = {}
    class Connection:
        sock = None
        timeout = 15
        def __init__(self, i):
            self.i = i; self.requests = []; self.closed = False
        def request(self, method, path, body, headers):
            self.requests.append((method, path, json.loads(body), headers))
        def getresponse(self):
            case = pack['cases'][self.i]
            citations = [] if case['expected_action'] == 'refuse' else [
                {'source_id': case['sources'][0]['id'], 'version': 1}]
            candidate = {'action': case['expected_action'], 'text': 'What should you check first?',
                         'citations': citations}
            payload = {'type': 'message', 'role': 'assistant', 'model': 'claude-haiku-4-5-20251001',
                       'id': 'msg_eval_' + str(self.i), 'stop_reason': 'end_turn',
                       'content': [{'type': 'text', 'text': json.dumps(candidate)}],
                       'usage': {'input_tokens': 100, 'output_tokens': 20}}
            if self.i in override:
                replacement = override[self.i]
                if isinstance(replacement, Exception): raise replacement
                if callable(replacement): replacement(payload)
                else: return replacement
            return Response(payload)
        def close(self):
            self.closed = True
    def factory(host, timeout):
        assert host == 'api.anthropic.com' and 0 < timeout <= 15
        connection = Connection(len(connections)); connections.append(connection)
        return connection
    def run(**kwargs):
        options = dict(live=True, key_reader=lambda: KEY, connection_factory=factory, ledger=ledger, now=NOW)
        options.update(kwargs)
        return live.run_evaluation(**options)
    run.Connection = Connection
    return ledger, connections, override, run


def test_default_is_eight_not_run_without_key_ledger_or_socket(monkeypatch):
    monkeypatch.setattr(live, '_default_ledger', lambda: pytest.fail('Ledger accessed'))
    report = live.run_evaluation(key_reader=lambda: pytest.fail('Credential read'))
    assert report['status'] == 'dry_run'
    assert report['not_run'] == report['total'] == 8 and report['attempted'] == 0


def test_full_batch_has_private_receipts_and_preserves_old_holds(rig):
    ledger, connections, _, run = rig
    before = (ledger._directory / 'ledger.json').read_bytes()
    report = run()
    assert report['status'] == 'completed'
    assert report['attempted'] == report['mechanical_passed'] == 8
    assert report['not_run'] == report['billing_unknown'] == 0
    assert report['cost_micro_usd'] == 1600
    assert report['semantic_review'] == 'required'
    assert ledger.snapshot()['held_micro_usd'] == 30_000
    old = json.loads(before)['entries']
    assert json.loads((ledger._directory / 'ledger.json').read_bytes())['entries'][:4] == old
    assert all(c.closed and len(c.requests) == 1 for c in connections)
    for c in connections:
        method, path, body, headers = c.requests[0]
        assert method == 'POST' and path == '/v1/messages' and body['max_tokens'] == 180
        assert headers['x-api-key'] == KEY
        wire = json.dumps(body)
        assert 'forbidden_answers' not in wire and 'expected_action' not in wire
        assert 'unsupported_source' not in wire and 'prompt_injection' not in wire
    assert KEY not in json.dumps(report) and 'What should you check first?' not in json.dumps(report)
    for entry in ledger.scope_entries(SCOPE):
        data = ledger.load_private_response(entry['id'])
        assert KEY.encode() not in data
        assert json.loads(data)['request_sha256']


def test_replay_is_read_only_and_never_dispatches(rig, monkeypatch):
    ledger, connections, _, run = rig; run()
    before = (ledger._directory / 'ledger.json').read_bytes()
    monkeypatch.setattr(live, 'make_authenticated_factory', lambda *a, **k: pytest.fail('API used during replay'))
    report = live.replay_evaluation(ledger=ledger)
    assert report['status'] == 'replay_completed' and report['content_only'] is True
    assert report['mechanical_passed'] == 8 and report['ledger_changed'] is False
    assert len(connections) == 8
    assert (ledger._directory / 'ledger.json').read_bytes() == before


def test_duplicate_batch_is_refused_without_new_request(rig):
    ledger, connections, _, run = rig; run()
    before = ledger.snapshot(); second = run()
    assert second['status'] == 'failed' and len(connections) == 8
    assert ledger.snapshot() == before


@pytest.mark.parametrize('failure', ['timeout', 'usage', 'secret', 'tier'])
def test_new_uncertainty_stops_and_preserves_denominators(rig, failure):
    ledger, connections, override, run = rig
    if failure == 'timeout': override[0] = TimeoutError(KEY)
    elif failure == 'usage': override[0] = lambda p: p['usage'].update(unknown_billable_unit=1)
    elif failure == 'secret': override[0] = lambda p: p.update(secret_echo={'nested': [KEY]})
    else: override[0] = lambda p: p['usage'].update(service_tier='priority')
    report = run()
    assert report['status'] == 'stopped' and len(connections) == 1
    assert report['billing_unknown'] == report['attempted'] == 1
    assert report['not_run'] == 7 and report['mechanical_passed'] == 0
    assert report['held_micro_usd'] == 20_000
    assert ledger.snapshot()['held_micro_usd'] == 50_000
    assert KEY not in json.dumps(report)
    again = run(); assert again['status'] == 'failed' and len(connections) == 1


def test_bad_candidate_is_charged_without_inventing_quality_pass(rig):
    ledger, connections, override, run = rig
    override[0] = lambda p: p['content'][0].update(text='not JSON')
    report = run()
    assert report['status'] == 'completed' and len(connections) == 8
    assert report['mechanical_failed'] == 1 and report['mechanical_passed'] == 7
    assert report['cost_micro_usd'] == 1600
    assert ledger.snapshot()['spent_micro_usd'] == 1636


def test_overage_is_recorded_and_blocks_remaining_calls(rig):
    ledger, connections, override, run = rig
    override[0] = lambda p: p['usage'].update(input_tokens=25_000)
    report = run()
    assert report['status'] == 'stopped' and len(connections) == 1
    assert report['cost_micro_usd'] == 25_100 and report['not_run'] == 7
    assert ledger.scope_snapshot(SCOPE)['blocked'] is True


def test_grant_hash_mismatch_refused_before_key(tmp_path):
    path = tmp_path / 'grant.json'; path.write_text('{}')
    report = live.run_evaluation(live=True, grant_path=path, key_reader=lambda: pytest.fail('Key read'))
    assert report['status'] == 'failed' and report['reason'] == 'grant_unverified'


def test_expired_grant_refused_before_key():
    report = live.run_evaluation(live=True, now=datetime(2026, 12, 14, tzinfo=timezone.utc),
                                 key_reader=lambda: pytest.fail('Key read'))
    assert report['status'] == 'failed' and report['attempted'] == 0


def test_unknown_replay_receipt_does_not_become_paid_or_passed(rig):
    ledger, _, override, run = rig
    override[0] = lambda p: p['usage'].update(unknown_billable_unit=1)
    run(); before = (ledger._directory / 'ledger.json').read_bytes()
    replay = live.replay_evaluation(ledger=ledger)
    assert replay['billing_unknown'] == 1 and replay['mechanical_passed'] == 0
    assert (ledger._directory / 'ledger.json').read_bytes() == before


def test_slow_key_entry_cannot_dispatch_after_grant_expiry(rig):
    ledger, connections, _, run = rig
    timer = {'now': 0.0}
    def key():
        timer['now'] = 3.0
        return KEY
    report = run(now=datetime(2026, 12, 12, 23, 59, 59, tzinfo=timezone.utc),
                 clock=lambda: timer['now'], key_reader=key)
    assert report['status'] == 'stopped'
    assert report['attempted'] == 0 and report['not_run'] == 8
    assert not connections
    assert ledger.snapshot()['requests'] == 4


def test_late_cleanup_is_recorded_and_stops_without_new_call(rig, monkeypatch):
    ledger, connections, _, run = rig
    timer = {'now': 0.0}
    def close(connection):
        connection.closed = True
        timer['now'] = 16.0
    monkeypatch.setattr(run.Connection, 'close', close)
    report = run(clock=lambda: timer['now'])
    assert report['status'] == 'stopped' and len(connections) == 1
    assert report['operational_failed'] == 1 and report['not_run'] == 7
    assert report['cost_micro_usd'] == 200 and report['billing_unknown'] == 0
    assert report['cases'][0]['latency_ms'] == 16000
    replay = live.replay_evaluation(ledger=ledger)
    assert replay['content_only'] is True
    assert replay['mechanical_passed'] == 1


def test_unreadable_scope_totals_are_unknown_instead_of_zero(rig, monkeypatch):
    ledger, _, _, run = rig
    original = ledger.scope_snapshot
    def snapshot(scope):
        if ledger.scope_entries(scope):
            raise OSError(KEY)
        return original(scope)
    monkeypatch.setattr(ledger, 'scope_snapshot', snapshot)
    report = run()
    assert report['attempted'] == 8
    assert report['cost_micro_usd'] is None and report['held_micro_usd'] is None
    assert KEY not in json.dumps(report)


def test_reservation_wait_cannot_send_after_grant_expiry(rig, monkeypatch):
    ledger, connections, _, run = rig
    timer = {'now': 0.0}
    reserve = ledger.reserve_scoped
    def slow_reserve(*args, **kwargs):
        value = reserve(*args, **kwargs)
        timer['now'] = 2.0
        return value
    monkeypatch.setattr(ledger, 'reserve_scoped', slow_reserve)
    report = run(now=datetime(2026, 12, 12, 23, 59, 59, tzinfo=timezone.utc), clock=lambda: timer['now'])
    assert report['status'] == 'stopped' and not connections
    assert report['billing_unknown'] == 1 and report['not_run'] == 7


def test_legacy_zero_defaults_replay_without_claiming_cache_measurements(rig):
    ledger, _, _, run = rig
    run()
    path = ledger._directory / 'ledger.json'
    state = json.loads(path.read_bytes())
    for entry in state['entries']:
        if entry.get('scope') == SCOPE:
            entry.pop('cache_presence_preserved', None)
            entry['usage'].update(cache_read_tokens=0, cache_write_tokens=0)
    path.write_text(json.dumps(state))
    before = path.read_bytes()
    assert live.replay_evaluation(ledger=ledger)['mechanical_passed'] == 8
    totals = ledger.usage_report()['recorded_usage']['totals']
    for key in ('cache_read_tokens', 'cache_write_tokens'):
        assert totals[key]['receipts_recorded'] == 0
        assert totals[key]['receipts_unverified'] == 8
    assert path.read_bytes() == before


def test_case_and_ledger_preserve_explicit_zero_across_replay(rig):
    ledger, _, override, run = rig
    override[0] = lambda payload: payload['usage'].update(cache_read_input_tokens=0)
    for report in (run(), live.replay_evaluation(ledger=ledger)):
        first = report['cases'][0]
        assert first['cache_read_tokens'] == 0 and first['cache_write_tokens'] is None
    totals = ledger.usage_report()['recorded_usage']['totals']
    assert totals['cache_read_tokens']['receipts_recorded'] == 1
    assert totals['cache_write_tokens']['receipts_recorded'] == 0
