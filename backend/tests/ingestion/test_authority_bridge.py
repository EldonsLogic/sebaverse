"""Portable gate compatibility and bridge entry guards; no DB race proof here."""
from types import SimpleNamespace

import pytest

from tests.ingestion.test_release_gate import (
    DISPATCH_A, DISPATCH_B, OWNER_A, make_expected, make_source_identity,
    register, reject, ReleaseGate,
)
from workers.parser.digital_pdf import _validated_expected
from workers.parser.keyless_transport import _snapshot_expected
from workers.parser.release_gate import ReleaseGateError


def test_all_dispatches_invalidates_unrelated_registered_objects_and_preserves_default():
    gate = ReleaseGate(supervisor_epoch=1)
    register(gate)
    register(gate, expected=make_expected(dispatch_id=DISPATCH_B))
    reject('invalid_argument', gate.invalidate, supervisor_epoch=1)
    assert not gate.is_invalidated(DISPATCH_A)
    assert gate.invalidate(supervisor_epoch=1, all_dispatches=True) == (DISPATCH_A, DISPATCH_B)
    assert gate.is_invalidated(DISPATCH_A) and gate.is_invalidated(DISPATCH_B)


@pytest.mark.parametrize('value', [None, 0, 1, 'true', [], object()])
def test_all_dispatches_requires_exact_boolean(value):
    gate = ReleaseGate(supervisor_epoch=1)
    register(gate)
    reject('invalid_argument', gate.invalidate, supervisor_epoch=1,
           dispatch_id=DISPATCH_A, all_dispatches=value)
    assert not gate.is_invalidated(DISPATCH_A)


@pytest.mark.parametrize('selector,value', [
    ('dispatch_id', DISPATCH_A), ('object_id', 'object'),
    ('scope_digest', 'a' * 64), ('owner_id', OWNER_A),
])
def test_all_dispatches_cannot_combine_selectors(selector, value):
    gate = ReleaseGate(supervisor_epoch=1)
    register(gate)
    reject('invalid_argument', gate.invalidate, supervisor_epoch=1,
           all_dispatches=True, **{selector: value})
    assert not gate.is_invalidated(DISPATCH_A)


def test_false_all_dispatches_preserves_original_selective_behavior():
    gate = ReleaseGate(supervisor_epoch=1)
    register(gate)
    register(gate, expected=make_expected(dispatch_id=DISPATCH_B))
    assert gate.invalidate(supervisor_epoch=1, dispatch_id=DISPATCH_A,
                           all_dispatches=False) == (DISPATCH_A,)
    assert not gate.is_invalidated(DISPATCH_B)


def test_gate_fixture_parser_provenance_does_not_weaken_native_validators():
    expected = make_expected(parser_id='fixture-parser.v1')
    gate = ReleaseGate(supervisor_epoch=1)
    register(gate, expected=expected, source_identity=make_source_identity(expected))
    for validator in (_validated_expected, _snapshot_expected):
        with pytest.raises(ValueError):
            validator(expected)


@pytest.mark.parametrize('parser_id', ['', 'x' * 97, 'has space', 'slash/name', '\u0639', True])
def test_gate_parser_provenance_is_bounded_ascii_token(parser_id):
    gate = ReleaseGate(supervisor_epoch=1)
    reject('invalid_argument', register, gate, expected=make_expected(parser_id=parser_id))


@pytest.mark.parametrize('manual', [False, True])
def test_all_bridge_public_entries_reject_caller_transactions_before_database(monkeypatch, manual):
    from modules.ingestion import authority_bridge as module
    bridge = module.SyntheticAuthorityBridge(ReleaseGate(supervisor_epoch=1), 1)
    monkeypatch.setattr(module, 'connection', SimpleNamespace(in_atomic_block=not manual))
    monkeypatch.setattr(module.transaction, 'get_autocommit', lambda: not manual)
    operations = [
        lambda: bridge.register_claim(1, 'fixture-parser.v1', None, None, None),
        lambda: bridge.release_stage(1, None, lambda: True),
        lambda: bridge.record_clean_scan(1, {}, None),
        lambda: bridge.withdraw_consent(None, None),
    ]
    for operation in operations:
        with pytest.raises(ReleaseGateError) as caught:
            operation()
        assert caught.value.code == 'invalid_argument'


def test_bridge_database_failure_is_content_free_and_unchained(monkeypatch):
    import traceback
    from modules.ingestion import authority_bridge as module
    bridge = module.SyntheticAuthorityBridge(ReleaseGate(supervisor_epoch=1), 1)
    monkeypatch.setattr(module, 'connection', SimpleNamespace(in_atomic_block=False))
    monkeypatch.setattr(module.transaction, 'get_autocommit', lambda: True)
    def private_failure(*args, **kwargs):
        raise RuntimeError('authored-private-database-sentinel')
    monkeypatch.setattr(module.DispatchStageClaim.objects, 'filter', private_failure)
    for operation in [
        lambda: bridge.register_claim(1, 'fixture-parser.v1', None, None, None),
        lambda: bridge.release_stage(1, None, lambda: True),
        lambda: bridge.record_clean_scan(1, {'asset_id': 'fixture', 'sha256': 'a' * 64, 'status': 'clean'}, None),
    ]:
        with pytest.raises(ReleaseGateError) as caught:
            operation()
        assert caught.value.code == 'authority_denied'
        assert caught.value.__cause__ is None and caught.value.__context__ is None
        assert 'authored-private-database-sentinel' not in ''.join(traceback.format_exception(caught.value))


def test_direct_script_probe_bootstrap_imports_bridge_without_database(tmp_path):
    """Reproduce isolated child-script imports; never invoke the real probe main."""
    import os
    from pathlib import Path
    import subprocess
    import sys

    probe = Path(__file__).with_name('postgres_probe.py').resolve()
    environment = {key: value for key, value in os.environ.items()
                   if not key.startswith('POSTGRES_') and key != 'SEBAVERSE_TEST_POSTGRES'}
    environment.update(SEBAVERSE_ENV='local', DJANGO_DEBUG='1',
                       DJANGO_ALLOWED_HOSTS='localhost,127.0.0.1,[::1]')
    result = subprocess.run([
        sys.executable, '-I', '-c',
        "import runpy, sys; runpy.run_path(sys.argv[1], run_name='import_only'); "
        "from modules.ingestion.authority_bridge import SyntheticAuthorityBridge; "
        "from django.db import connections; "
        "assert not any(c.connection is not None for c in connections.all(initialized_only=True))",
        str(probe),
    ], cwd=tmp_path, env=environment, capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert result.stdout == result.stderr == ''
