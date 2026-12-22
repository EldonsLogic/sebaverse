"""Offline fixed-code propagation tests; no browser, server, database or API."""
import importlib.util
import json
from pathlib import Path
import runpy
import subprocess
import sys
from types import SimpleNamespace

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import browser_account_journey as journey
import browser_diagnostics as diagnostics


@pytest.mark.parametrize('raw', [None, '', 'secret', 'combined_account_case:secret:secret',
    'combined_account_case:browser_journey:node_secret',
    'combined_account_case:restart:restart_failed:private',
    'combined_account_case:preflight:io_failure\nprivate'])
def test_unknown_or_data_bearing_diagnostics_are_not_forwarded(raw):
    assert diagnostics.accepted_line(raw) is None


@pytest.mark.parametrize('stage', diagnostics.STAGES)
def test_fixed_stage_and_reason_survive_parent_and_pytest_formatter(stage):
    safe = diagnostics.line(stage, 'io_failure')
    assert diagnostics.accepted_line(safe) == safe
    assert diagnostics.failure_details('private discarded line\n'+safe+'\nother private line') == '/' + stage + ':io_failure'


@pytest.mark.parametrize('reason', diagnostics.NODE_REASONS)
def test_node_allowlisted_error_becomes_fixed_parent_diagnostic(reason):
    frames = SimpleNamespace(read=lambda _: {'type':'error', 'reason':reason, 'cleanup_failed':False})
    with pytest.raises(diagnostics.Diagnostic) as caught:
        journey.message(frames, 0)
    assert caught.value.reason == 'node_'+reason
    assert str(caught.value) == 'bounded test diagnostic'


@pytest.mark.parametrize('value', [{'type':'error', 'reason':'synthetic-private-value'},
    {'type':'error', 'reason':['private']}, {'type':'error', 'reason':None}])
def test_untrusted_node_error_does_not_enter_diagnostic(value):
    frames = SimpleNamespace(read=lambda _: value)
    with pytest.raises(diagnostics.Diagnostic) as caught:
        journey.message(frames, 0)
    assert caught.value.reason == 'ipc_malformed'
    assert 'private' not in str(caught.value)


def test_failure_details_preserves_primary_and_cleanup_only():
    raw = '\n'.join(['combined_account_case:restart:restart_failed',
        'combined_account_case:cleanup:cleanup_failed', 'combined_account_case:private:private'])
    assert diagnostics.failure_details(raw) == '/restart:restart_failed|cleanup:cleanup_failed'
    assert diagnostics.failure_details('untrusted exception text') == ''


def test_python_and_node_share_exact_allowlisted_vocabulary():
    root = HERE.parents[2]
    node = root / 'work/demo-toolchain/24.22.3/node'
    if not node.is_file():
        pytest.skip('Local pinned Node is absent; CI tests Node vocabulary directly.')
    script = "import { REASONS } from './tools/browser/run-combined-account-journey.mjs'; console.log(JSON.stringify(REASONS));"
    result = subprocess.run([str(node), '--input-type=module', '-e', script],
                            cwd=root, capture_output=True, timeout=5, check=True)
    assert set(json.loads(result.stdout)) == set(diagnostics.NODE_REASONS)




def test_coordinator_preserves_primary_failure_and_cleanup_failure(capsys, monkeypatch):
    def preflight(): raise ValueError('synthetic-private-primary')
    def cleanup(): raise OSError('synthetic-private-cleanup')
    monkeypatch.setattr(journey, 'require_gated_test_context', preflight)
    monkeypatch.setattr(journey, 'port_closed', cleanup)
    assert journey.main() == 1
    captured = capsys.readouterr()
    assert captured.out == ''
    assert captured.err.splitlines() == [
        'combined_account_case:preflight:assertion_or_protocol',
        'combined_account_case:cleanup:cleanup_failed']
    assert 'private' not in captured.err
    assert diagnostics.failure_details(captured.err) == '/preflight:assertion_or_protocol|cleanup:cleanup_failed'


def test_node_primary_and_close_failure_are_both_retained():
    frames = SimpleNamespace(read=lambda _: {'type':'error', 'reason':'journey_summary', 'cleanup_failed':True})
    with pytest.raises(diagnostics.Diagnostic) as caught:
        journey.message(frames, 0)
    assert caught.value.reason == 'node_journey_summary'
    assert caught.value.cleanup_failed is True
    raw = '\n'.join([diagnostics.line('browser_journey', caught.value.reason),
        diagnostics.line('cleanup', 'node_cleanup'), diagnostics.line('cleanup', 'cleanup_failed')])
    assert diagnostics.failure_details(raw) == '/browser_journey:node_journey_summary|cleanup:node_cleanup|cleanup:cleanup_failed'


@pytest.mark.parametrize('flag', ['private', 1, None, [], {}])
def test_node_cleanup_flag_must_be_boolean(flag):
    frames = SimpleNamespace(read=lambda _: {'type':'error', 'reason':'journey_summary', 'cleanup_failed':flag})
    with pytest.raises(diagnostics.Diagnostic) as caught:
        journey.message(frames, 0)
    assert caught.value.reason == 'ipc_malformed'
