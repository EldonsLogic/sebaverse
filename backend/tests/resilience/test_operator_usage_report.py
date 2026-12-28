"""Fixture-only operator accounting/report tests; never read real operator files."""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from modules.providers.operator_budget import EvaluationLedger, EvaluationLedgerError


def receipt(index, *, model='fixture-model', price='fixture-price', cache_read=None, cache_write=None):
    value = {'model': model, 'price_version': price, 'message_id': f'msg_fixture_{index}',
             'request_id': f'req_fixture_{index}', 'input_tokens': 10*index, 'output_tokens': index}
    if cache_read is not None:
        value['cache_read_tokens'] = cache_read
    if cache_write is not None:
        value['cache_write_tokens'] = cache_write
    return value


def settled(ledger, index, cost, **kwargs):
    key = ledger.reserve(10_000)
    ledger.settle(key, cost, receipt(index, **kwargs), cache_presence_preserved=True)
    return key


def report_no_write(ledger, directory, monkeypatch):
    path = directory / 'ledger.json'
    before = (path.read_bytes(), path.stat().st_mtime_ns) if path.exists() else None
    budget = ledger.snapshot()
    monkeypatch.setattr(ledger, '_write', lambda *args: pytest.fail('report wrote ledger entries'))
    result = ledger.usage_report()
    assert ledger.snapshot() == budget
    assert bool(result['default_guard_reasons']) is budget['blocked']
    assert ((path.read_bytes(), path.stat().st_mtime_ns) if path.exists() else None) == before
    return result


def test_cold_report_is_explicit_and_does_not_initialize_entries(tmp_path, monkeypatch):
    directory = tmp_path / 'private'
    report = report_no_write(EvaluationLedger(directory), directory, monkeypatch)
    assert report['initialized'] is False
    assert report['default_guard_reasons'] == []
    assert not (directory / 'ledger.json').exists()
    assert report['version'] == 1
    assert report['accounting_scope'] == 'single_host_operator_evaluation'
    assert report['currency'] == 'USD' and report['amount_unit'] == 'micro_usd'
    assert report['limits'] == {'cap_micro_usd': 30_000_000, 'max_requests': 60,
                                'max_reservation_micro_usd': 1_000_000}
    assert report['budget'] == {'spent_micro_usd': 0, 'held_micro_usd': 0,
        'remaining_micro_usd': 30_000_000, 'requests': 0, 'blocked': False}
    assert report['remaining_request_slots'] == 60
    assert report['recorded_usage']['by_model_price_version'] == []
    assert report['provider_attribution'] == 'not_recorded_in_ledger'


def test_actual_recorded_grouping_preserves_tariffs_and_optional_cache_coverage(tmp_path, monkeypatch):
    directory = tmp_path / 'private'
    ledger = EvaluationLedger(directory)
    settled(ledger, 1, 100, cache_read=0)
    settled(ledger, 2, 200, cache_read=7, cache_write=4)
    settled(ledger, 3, 300, price='fixture-price-next', cache_write=0)
    settled(ledger, 4, 400, model='fixture-other')
    report = report_no_write(ledger, directory, monkeypatch)
    assert report['initialized'] is True
    totals = report['recorded_usage']['totals']
    assert totals == {'settled_requests': 4, 'cost_micro_usd': 1000, 'input_tokens': 100,
        'output_tokens': 10,
        'cache_read_tokens': {'tokens': 7, 'receipts_recorded': 2, 'receipts_missing': 2, 'receipts_unverified': 0},
        'cache_write_tokens': {'tokens': 4, 'receipts_recorded': 2, 'receipts_missing': 2, 'receipts_unverified': 0}}
    groups = report['recorded_usage']['by_model_price_version']
    assert len(groups) == 3
    first = next(row for row in groups if (row['model'], row['price_version']) == ('fixture-model', 'fixture-price'))
    assert first['settled_requests'] == 2 and first['cost_micro_usd'] == 300
    assert first['input_tokens'] == 30 and first['output_tokens'] == 3
    assert first['cache_write_tokens'] == {'tokens': 4, 'receipts_recorded': 1, 'receipts_missing': 1, 'receipts_unverified': 0}
    assert report['remaining_request_slots'] == 56
    assert report['states']['settled'] == {'requests': 4, 'cost_micro_usd': 1000}
    assert report['unmeasured_usage_entries'] == 0
    assert report['scope_counts'] == {'scoped': 0, 'unscoped': 4}
    for key in ('input_tokens', 'output_tokens', 'cost_micro_usd', 'settled_requests'):
        assert sum(row[key] for row in groups) == totals[key]


def test_unknown_and_held_are_distinct_and_not_assumed_token_zero(tmp_path, monkeypatch):
    directory = tmp_path / 'private'
    ledger = EvaluationLedger(directory)
    first = ledger.reserve(10_000)
    ledger.mark_unknown(first)
    ledger.reserve(10_000, diagnostic_retry=True)
    report = report_no_write(ledger, directory, monkeypatch)
    assert report['states'] == {'settled': {'requests': 0, 'cost_micro_usd': 0},
        'held': {'requests': 1, 'reserved_micro_usd': 10_000},
        'unknown': {'requests': 1, 'reserved_micro_usd': 10_000}}
    assert report['budget']['held_micro_usd'] == 20_000
    assert report['budget']['remaining_micro_usd'] == 29_980_000
    assert report['budget']['blocked'] is True
    assert report['default_guard_reasons'] == ['outstanding_reservations']
    assert report['unmeasured_usage_entries'] == 2
    assert report['recorded_usage']['totals']['settled_requests'] == 0


def test_overage_remains_blocked_without_repricing_or_reservation_changes(tmp_path, monkeypatch):
    directory = tmp_path / 'private'
    ledger = EvaluationLedger(directory)
    settled(ledger, 1, 12_000)
    report = report_no_write(ledger, directory, monkeypatch)
    assert report['budget']['spent_micro_usd'] == 12_000
    assert report['budget']['blocked'] is True
    assert report['states']['settled']['cost_micro_usd'] == 12_000
    assert report['default_guard_reasons'] == ['settlement_above_reservation']


def test_report_never_reads_scopes_responses_or_exposes_private_identifiers(tmp_path, monkeypatch):
    from modules.providers import operator_budget
    directory = tmp_path / 'private'
    ledger = EvaluationLedger(directory)
    message_key = settled(ledger, 1, 100)
    scope = 'fixture-private-scope'
    ledger.open_scope(scope)
    scope_key = ledger.reserve_scoped(1000, scope)
    ledger.save_private_response(scope_key, b'private-response-marker')
    original_open = operator_budget.os.open
    def guarded_open(path, *args, **kwargs):
        assert not str(path).startswith('scope-'), 'report opened a scope grant'
        assert 'response' not in str(path), 'report opened saved response'
        return original_open(path, *args, **kwargs)
    with patch.object(operator_budget.os, 'open', guarded_open):
        report = report_no_write(ledger, directory, monkeypatch)
    assert report['scope_counts'] == {'scoped': 1, 'unscoped': 1}
    wire = json.dumps(report)
    for forbidden in (message_key, scope_key, scope, 'msg_fixture_1', 'req_fixture_1',
                      'private-response-marker', str(directory)):
        assert forbidden not in wire


def test_corrupt_ledger_refuses_without_changing_bytes(tmp_path):
    directory = tmp_path / 'private'
    ledger = EvaluationLedger(directory)
    settled(ledger, 1, 100)
    path = directory / 'ledger.json'
    path.write_bytes(b'{corrupt-private-marker')
    before = path.read_bytes(), path.stat().st_mtime_ns
    with pytest.raises(EvaluationLedgerError):
        ledger.usage_report()
    assert (path.read_bytes(), path.stat().st_mtime_ns) == before


@pytest.fixture
def command():
    path = Path(__file__).resolve().parents[3] / 'tools/provider_usage_report.py'
    spec = importlib.util.spec_from_file_location('operator_usage_report_tests', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_cli_json_default_reports_injected_ledger_without_key_or_network(command, tmp_path, monkeypatch, capsys):
    import getpass
    import socket
    ledger = EvaluationLedger(tmp_path / 'private')
    settled(ledger, 1, 100)
    monkeypatch.setattr(getpass, 'getpass', lambda *args: pytest.fail('key collection forbidden'))
    monkeypatch.setattr(socket, 'socket', lambda *args, **kwargs: pytest.fail('network forbidden'))
    assert command.main([], ledger=ledger) == 0
    assert json.loads(capsys.readouterr().out) == ledger.usage_report()


def test_cli_markdown_labels_scope_and_missing_cache_measurements(command, tmp_path, capsys):
    ledger = EvaluationLedger(tmp_path / 'private')
    settled(ledger, 1, 100)
    assert command.main(['--format', 'markdown'], ledger=ledger) == 0
    wire = capsys.readouterr().out.lower()
    assert 'operator' in wire and 'model' in wire
    assert 'cache' in wire and 'missing' in wire
    assert 'fixture-model' in wire and 'fixture-price' in wire
    assert 'msg_fixture_1' not in wire


@pytest.mark.parametrize('arguments', [['--key', 'private-argument-marker'],
    ['--format', 'private-argument-marker'], ['--for', 'json']])
def test_cli_bad_arguments_are_redacted_and_do_not_touch_ledger(command, capsys, arguments):
    ledger = SimpleNamespace(usage_report=lambda: pytest.fail('bad options accessed ledger'))
    with pytest.raises(SystemExit) as caught:
        command.main(arguments, ledger=ledger)
    assert caught.value.code == 2
    captured = capsys.readouterr()
    assert 'private-argument-marker' not in captured.out + captured.err


def test_cli_storage_errors_have_fixed_public_reason(command, capsys):
    def fail():
        raise EvaluationLedgerError('private-ledger-path-and-value-marker')
    assert command.main([], ledger=SimpleNamespace(usage_report=fail)) == 1
    wire = capsys.readouterr().out
    assert 'private-ledger-path-and-value-marker' not in wire
    value = json.loads(wire)
    assert value == {'status': 'failed', 'reason': 'ledger_unavailable'}


def test_report_uses_one_validated_transaction(tmp_path, monkeypatch):
    from contextlib import contextmanager
    ledger = EvaluationLedger(tmp_path / 'private')
    settled(ledger, 1, 100)
    original = ledger._transaction
    calls = []
    @contextmanager
    def counted():
        calls.append('transaction')
        with original() as values:
            yield values
    monkeypatch.setattr(ledger, '_transaction', counted)
    ledger.usage_report()
    assert calls == ['transaction']


def test_initialized_zero_entry_report_differs_from_cold_storage(tmp_path, monkeypatch):
    directory = tmp_path / 'private'
    ledger = EvaluationLedger(directory)
    ledger.open_scope('fixture-empty-scope')
    report = report_no_write(ledger, directory, monkeypatch)
    assert report['initialized'] is True
    assert report['budget']['requests'] == 0
    assert report['scope_counts'] == {'scoped': 0, 'unscoped': 0}
    assert report['recorded_usage']['totals']['cache_read_tokens'] == {
        'tokens': 0, 'receipts_recorded': 0, 'receipts_missing': 0, 'receipts_unverified': 0}


def test_request_slots_zero_preserves_existing_blocked_cap(tmp_path, monkeypatch):
    directory = tmp_path / 'private'
    ledger = EvaluationLedger(directory)
    for index in range(1, 61):
        settled(ledger, index, 1)
    report = report_no_write(ledger, directory, monkeypatch)
    assert report['remaining_request_slots'] == 0
    assert report['default_guard_reasons'] == ['request_limit_reached']
    assert report['budget']['requests'] == 60
    assert report['budget']['blocked'] is True
    assert report['recorded_usage']['totals']['settled_requests'] == 60



def test_mutable_report_is_detached_from_recorded_ledger_state(tmp_path):
    from copy import deepcopy
    directory = tmp_path / 'private'
    ledger = EvaluationLedger(directory)
    settled(ledger, 1, 100, cache_read=3)
    original = ledger.usage_report()
    baseline = deepcopy(original)
    before = (directory / 'ledger.json').read_bytes()
    original['budget']['spent_micro_usd'] = 999999
    original['states']['settled']['requests'] = 999
    original['recorded_usage']['totals']['cache_read_tokens']['tokens'] = 999
    original['recorded_usage']['by_model_price_version'][0]['model'] = 'changed-client-copy'
    assert ledger.usage_report() == baseline
    assert (directory / 'ledger.json').read_bytes() == before


def test_cli_injected_ledger_never_calls_default_factory(command, tmp_path, monkeypatch, capsys):
    ledger = EvaluationLedger(tmp_path / 'private')
    monkeypatch.setattr(command, '_default_ledger', lambda: pytest.fail('injected report used real operator factory'))
    assert command.main([], ledger=ledger) == 0
    assert json.loads(capsys.readouterr().out)['initialized'] is False


def test_cli_default_factory_is_used_once_without_real_operator_access(command, tmp_path, monkeypatch, capsys):
    ledger = EvaluationLedger(tmp_path / 'private')
    calls = []
    def factory():
        calls.append('factory')
        return ledger
    monkeypatch.setattr(command, '_default_ledger', factory)
    assert command.main([]) == 0
    assert calls == ['factory']
    assert json.loads(capsys.readouterr().out) == ledger.usage_report()


def test_cli_failed_corrupt_report_preserves_fixture_bytes_and_timestamp(command, tmp_path, capsys):
    directory = tmp_path / 'private'
    ledger = EvaluationLedger(directory)
    settled(ledger, 1, 100)
    path = directory / 'ledger.json'
    path.write_bytes(b'private-corrupt-value-marker')
    before = path.read_bytes(), path.stat().st_mtime_ns
    assert command.main([], ledger=ledger) == 1
    assert json.loads(capsys.readouterr().out) == {'status': 'failed', 'reason': 'ledger_unavailable'}
    assert (path.read_bytes(), path.stat().st_mtime_ns) == before



def test_exhausted_allowance_reason_without_overage(tmp_path, monkeypatch):
    directory = tmp_path / 'private'
    ledger = EvaluationLedger(directory)
    for index in range(1, 31):
        key = ledger.reserve(1_000_000)
        ledger.settle(key, 1_000_000, receipt(index))
    report = report_no_write(ledger, directory, monkeypatch)
    assert report['budget']['remaining_micro_usd'] == 0
    assert report['default_guard_reasons'] == ['allowance_exhausted']


def test_multiple_outstanding_and_overage_reasons_have_fixed_order(tmp_path, monkeypatch):
    directory = tmp_path / 'private'
    ledger = EvaluationLedger(directory)
    first = ledger.reserve(10_000)
    ledger.mark_unknown(first)
    ledger.reserve(10_000, diagnostic_retry=True)
    ledger.settle(first, 10_001, receipt(1))
    report = report_no_write(ledger, directory, monkeypatch)
    assert report['budget']['remaining_micro_usd'] > 0
    assert report['default_guard_reasons'] == ['outstanding_reservations', 'settlement_above_reservation']


def test_multiple_overage_exhaustion_and_request_limit_reasons_have_fixed_order(tmp_path, monkeypatch):
    directory = tmp_path / 'private'
    ledger = EvaluationLedger(directory)
    for index in range(1, 60):
        settled(ledger, index, 1)
    key = ledger.reserve(10_000)
    ledger.settle(key, 30_000_000, receipt(60))
    report = report_no_write(ledger, directory, monkeypatch)
    assert report['budget']['remaining_micro_usd'] == 0
    assert report['default_guard_reasons'] == [
        'settlement_above_reservation', 'allowance_exhausted', 'request_limit_reached']


def test_cli_json_and_markdown_explain_guard_without_exposing_reservation(command, tmp_path, capsys):
    ledger = EvaluationLedger(tmp_path / 'private')
    key = ledger.reserve(10_000)
    ledger.mark_unknown(key)
    assert command.main([], ledger=ledger) == 0
    json_wire = capsys.readouterr().out
    assert json.loads(json_wire)['default_guard_reasons'] == ['outstanding_reservations']
    assert key not in json_wire
    assert command.main(['--format', 'markdown'], ledger=ledger) == 0
    markdown_wire = capsys.readouterr().out
    assert 'outstanding reservations' in markdown_wire.lower()
    assert key not in markdown_wire


def test_native_receipts_preserve_absent_partial_and_explicit_zero_counts(tmp_path):
    from modules.providers.api_smoke import MODEL
    from modules.providers.grounded_live import _native_receipt
    ledger = EvaluationLedger(tmp_path / 'private')
    for index, extra in enumerate(({}, {'cache_read_input_tokens': 0},
                                   {'cache_read_input_tokens': 10, 'cache_creation_input_tokens': 0})):
        usage, cost = _native_receipt({
            'type': 'message', 'role': 'assistant', 'id': f'msg_native_{index}', 'model': MODEL,
            'usage': {'input_tokens': 10, 'output_tokens': 1, **extra},
        }, None, {"model": MODEL})
        assert cost == (15, 15, 16)[index]
        ledger.settle(ledger.reserve(100), cost, usage, cache_presence_preserved=True)
    report = ledger.usage_report()['recorded_usage']
    for row in (report['totals'], report['by_model_price_version'][0]):
        assert row['cost_micro_usd'] == 46
        assert row['cache_read_tokens'] == {'tokens': 10, 'receipts_recorded': 2, 'receipts_missing': 1, 'receipts_unverified': 0}
        assert row['cache_write_tokens'] == {'tokens': 0, 'receipts_recorded': 1, 'receipts_missing': 2, 'receipts_unverified': 0}


def test_frozen_smoke_zeros_remain_unverified_in_json_and_markdown(command, tmp_path, capsys):
    from modules.providers.api_smoke import MODEL, _usage
    ledger = EvaluationLedger(tmp_path / 'private')
    usage, cost = _usage({
        'type': 'message', 'role': 'assistant', 'id': 'msg_smoke', 'model': MODEL,
        'usage': {'input_tokens': 10, 'output_tokens': 1},
    })
    ledger.settle(ledger.reserve(100), cost, usage)
    row = ledger.usage_report()['recorded_usage']['totals']
    assert row['cost_micro_usd'] == 15
    for key in ('cache_read_tokens', 'cache_write_tokens'):
        assert row[key]['receipts_recorded'] == 0
        assert row[key]['receipts_unverified'] == 1
    assert command.main(['--format', 'markdown'], ledger=ledger) == 0
    assert capsys.readouterr().out.count('unrecorded (1 unverified)') == 2


@pytest.mark.parametrize('preserved', [True, False])
def test_settlement_retry_requires_identical_cache_provenance(tmp_path, preserved):
    ledger = EvaluationLedger(tmp_path / 'private')
    key = ledger.reserve(10_000)
    usage = receipt(1, cache_read=0)
    ledger.settle(key, 100, usage, cache_presence_preserved=preserved)
    original = ledger.usage_report()
    ledger.settle(key, 100, usage, cache_presence_preserved=preserved)
    with pytest.raises(EvaluationLedgerError, match='Conflicting evaluation settlement'):
        ledger.settle(key, 100, usage, cache_presence_preserved=not preserved)
    assert ledger.usage_report() == original
