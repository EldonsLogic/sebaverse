"""Portable broker gate admission/guard tests; PostgreSQL races live in the probe."""
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from tests.ingestion.test_release_gate import (
    DISPATCH_A, DISPATCH_B, OBJECT_A, OBJECT_B, OWNER_A,
    make_expected, make_attestation, register, reject, wall, monotonic,
)
from workers.parser.release_gate import BrokerCommitOutcome, ReleaseGate, ReleaseGateError


def commit(gate, callback, **kwargs):
    return gate.commit_broker_transition(
        supervisor_epoch=1, object_id=OBJECT_A, commit_check=callback, **kwargs,
    )


def positive(gate, callback, *, stage='scanner', clock=None, **kwargs):
    return commit(gate, callback, dispatch_id=DISPATCH_A, owner_id=OWNER_A,
        required_stage=stage, clock=clock or (lambda: (wall(3), monotonic(3))), **kwargs)


def ready_gate():
    gate = ReleaseGate(supervisor_epoch=1)
    expected, source, _ = register(gate)
    gate.release_stage(supervisor_epoch=1, owner_id=OWNER_A, dispatch_id=DISPATCH_A,
        stage='scanner', source_identity=source, now=wall(1), now_monotonic_ns=monotonic(1),
        authority_check=lambda: True, transfer=lambda: True)
    gate.record_clean_scan(supervisor_epoch=1, attestation=make_attestation(expected, source),
        now=wall(2), now_monotonic_ns=monotonic(2))
    return gate, source


@pytest.mark.parametrize('outcome', [BrokerCommitOutcome.COMMITTED, BrokerCommitOutcome.NO_CHANGE])
def test_start_commit_retires_only_matching_object_after_witnessed_change(outcome):
    gate = ReleaseGate(supervisor_epoch=1)
    register(gate)
    register(gate, expected=make_expected(dispatch_id=DISPATCH_B, object_id=OBJECT_B))
    called = []
    def callback():
        assert not gate._lock.acquire(blocking=False)
        called.append('commit')
        return outcome
    commit(gate, callback)
    assert called == ['commit']
    assert gate.is_invalidated(DISPATCH_A) is (outcome is BrokerCommitOutcome.COMMITTED)
    assert not gate.is_invalidated(DISPATCH_B) and not gate.is_reconciliation_required()


@pytest.mark.parametrize('result', [None, True, False, 0, 1, 'COMMITTED', object()])
def test_unknown_commit_outcome_fences_only_matching_records(result):
    gate = ReleaseGate(supervisor_epoch=1)
    register(gate)
    register(gate, expected=make_expected(dispatch_id=DISPATCH_B, object_id=OBJECT_B))
    reject('reconciliation_required', commit, gate, lambda: result)
    assert gate.is_reconciliation_required() and gate.is_invalidated(DISPATCH_A)
    assert not gate.is_invalidated(DISPATCH_B)


def test_commit_callback_cancellation_fences_and_releases_mutex():
    gate, _ = ready_gate()
    def cancelled():
        raise KeyboardInterrupt('authored-cancellation')
    with pytest.raises(KeyboardInterrupt, match='authored-cancellation'):
        positive(gate, cancelled)
    assert gate.is_reconciliation_required() and gate.is_invalidated(DISPATCH_A)
    assert gate._lock.acquire(blocking=False)
    gate._lock.release()
    gate.reconcile(supervisor_epoch=1)
    # Recovery does not revive a consumed dispatch; a new object's start remains possible.
    reject('dispatch_invalidated', positive, gate, lambda: BrokerCommitOutcome.COMMITTED)
    gate.commit_broker_transition(supervisor_epoch=1, object_id=OBJECT_B,
        commit_check=lambda: BrokerCommitOutcome.COMMITTED)


@pytest.mark.parametrize('kwargs', [
    {'dispatch_id': DISPATCH_A}, {'owner_id': OWNER_A}, {'required_stage': 'scanner'},
    {'dispatch_id': DISPATCH_A, 'owner_id': OWNER_A},
    {'dispatch_id': DISPATCH_A, 'owner_id': OWNER_A, 'required_stage': 'other'},
    {'dispatch_id': DISPATCH_A, 'owner_id': OWNER_A, 'required_stage': True},
    {'dispatch_id': 1, 'owner_id': OWNER_A, 'required_stage': 'scanner'},
    {'dispatch_id': DISPATCH_A, 'owner_id': 1, 'required_stage': 'scanner'},
    {'clock': lambda: (wall(1), monotonic(1))},
])
def test_broker_commit_rejects_partial_or_invalid_admission_before_callback(kwargs):
    gate = ReleaseGate(supervisor_epoch=1)
    register(gate)
    reject('invalid_argument', commit, gate, lambda: pytest.fail('commit ran'), **kwargs)
    assert not gate.is_invalidated(DISPATCH_A)


@pytest.mark.parametrize('field,value', [('supervisor_epoch', True), ('supervisor_epoch', 0),
    ('object_id', None), ('object_id', 1), ('object_id', ''), ('commit_check', None)])
def test_broker_commit_exact_entry_types(field, value):
    gate = ReleaseGate(supervisor_epoch=1)
    arguments = dict(supervisor_epoch=1, object_id=OBJECT_A,
        commit_check=lambda: pytest.fail('commit ran'))
    arguments[field] = value
    reject('invalid_argument', gate.commit_broker_transition, **arguments)


def test_broker_positive_commit_requires_released_scanner_clean_and_parser_stage():
    gate = ReleaseGate(supervisor_epoch=1)
    register(gate)
    reject('scan_clearance_required', positive, gate, lambda: pytest.fail('commit ran'))
    gate, source = ready_gate()
    assert positive(gate, lambda: BrokerCommitOutcome.COMMITTED) is BrokerCommitOutcome.COMMITTED
    assert not gate.is_invalidated(DISPATCH_A)
    reject('stage_not_released', positive, gate, lambda: pytest.fail('commit ran'), stage='parser')
    gate.release_stage(supervisor_epoch=1, owner_id=OWNER_A, dispatch_id=DISPATCH_A,
        stage='parser', source_identity=source, now=wall(4), now_monotonic_ns=monotonic(4),
        authority_check=lambda: True, transfer=lambda: True)
    assert positive(gate, lambda: BrokerCommitOutcome.COMMITTED, stage='parser',
        clock=lambda: (wall(5), monotonic(5))) is BrokerCommitOutcome.COMMITTED
    assert not gate.is_invalidated(DISPATCH_A)


@pytest.mark.parametrize('clock', [lambda: (wall(60), monotonic(60)),
    lambda: (wall(1), monotonic(3)), lambda: (wall(3), monotonic(1))])
def test_broker_admission_checks_live_clock_under_mutex_before_commit(clock):
    gate, _ = ready_gate()
    seen = []
    def trusted_clock():
        assert not gate._lock.acquire(blocking=False)
        seen.append('clock')
        return clock()
    reject('deadline_denied', positive, gate, lambda: pytest.fail('commit ran'), clock=trusted_clock)
    assert seen == ['clock'] and gate.is_invalidated(DISPATCH_A)


@pytest.mark.parametrize('manual', [False, True])
def test_process_upload_refuses_outer_transactions_before_adapter_properties(monkeypatch, manual):
    from modules.ingestion import authority_bridge as module
    bridge = module.SyntheticAuthorityBridge(ReleaseGate(supervisor_epoch=1), 1)
    monkeypatch.setattr(module, 'connection', SimpleNamespace(in_atomic_block=not manual))
    monkeypatch.setattr(module.transaction, 'get_autocommit', lambda: not manual)
    class NoAccess:
        @property
        def asset_id(self):
            pytest.fail('adapter property accessed before entry guard')
    reject('invalid_argument', bridge.process_upload, uuid4(), None, NoAccess(), NoAccess())


def test_process_upload_capture_reentry_same_and_other_bridge_before_any_work(monkeypatch):
    from modules.ingestion import authority_bridge as module
    gate, source = ready_gate()
    bridge = module.SyntheticAuthorityBridge(gate, 1)
    other = module.SyntheticAuthorityBridge(gate, 1)
    monkeypatch.setattr(module, 'connection', SimpleNamespace(in_atomic_block=False))
    monkeypatch.setattr(module.transaction, 'get_autocommit', lambda: True)
    class NoAccess:
        @property
        def asset_id(self):
            pytest.fail('adapter property accessed from capture')
    # _command is the shared same-thread guard used by release_stage's capture path.
    @module._command
    def capture_command():
        for entry in (bridge, other):
            reject('invalid_argument', entry.process_upload, uuid4(), None, NoAccess(), NoAccess())
    capture_command()
    assert not getattr(module._thread, 'active', False)
    # Check guard restoration on cancellation without requiring a database.
    @module._command
    def cancel_command():
        raise KeyboardInterrupt('authored-command-cancellation')
    with pytest.raises(KeyboardInterrupt):
        cancel_command()
    capture_command()
    assert not getattr(module._thread, 'active', False)


@pytest.mark.parametrize('error_type', [RuntimeError, ValueError])
def test_unknown_commit_exception_is_redacted_and_selectively_fenced(error_type):
    import traceback
    gate, _ = ready_gate()
    register(gate, expected=make_expected(dispatch_id=DISPATCH_B, object_id=OBJECT_B),
        now=wall(2), now_monotonic_ns=monotonic(2))
    def failing_commit():
        raise error_type('authored-private-broker-transaction-sentinel')
    error = reject('reconciliation_required', positive, gate, failing_commit)
    assert error.__cause__ is None and error.__context__ is None
    assert 'authored-private-broker-transaction-sentinel' not in ''.join(traceback.format_exception(error))
    assert gate.is_invalidated(DISPATCH_A) and not gate.is_invalidated(DISPATCH_B)


@pytest.mark.parametrize('error_name', ['RuntimeError', 'Conflict'])
def test_process_upload_scrubs_adapter_property_failure_without_chaining(monkeypatch, error_name):
    import traceback
    from modules.ingestion import authority_bridge as module
    from modules.ingestion.service import Conflict
    bridge = module.SyntheticAuthorityBridge(ReleaseGate(supervisor_epoch=1), 1)
    monkeypatch.setattr(module, 'connection', SimpleNamespace(in_atomic_block=False))
    monkeypatch.setattr(module.transaction, 'get_autocommit', lambda: True)
    error_type = RuntimeError if error_name == 'RuntimeError' else Conflict
    class PrivateAdapter:
        @property
        def asset_id(self):
            raise error_type('authored-private-broker-adapter-sentinel')
    error = reject('authority_denied', bridge.process_upload, uuid4(), None, PrivateAdapter(), None)
    assert error.__cause__ is None and error.__context__ is None
    assert 'authored-private-broker-adapter-sentinel' not in ''.join(traceback.format_exception(error))
    assert not getattr(module._thread, 'active', False)


def test_process_upload_preserves_gate_reason_without_chained_adapter_context(monkeypatch):
    import traceback
    from modules.ingestion import authority_bridge as module
    bridge = module.SyntheticAuthorityBridge(ReleaseGate(supervisor_epoch=1), 1)
    monkeypatch.setattr(module, 'connection', SimpleNamespace(in_atomic_block=False))
    monkeypatch.setattr(module.transaction, 'get_autocommit', lambda: True)

    class PrivateAdapter:
        @property
        def asset_id(self):
            try:
                raise RuntimeError('authored-private-broker-chained-sentinel')
            except RuntimeError as error:
                raise ReleaseGateError('dispatch_invalidated') from error

    error = reject('dispatch_invalidated', bridge.process_upload, uuid4(), None, PrivateAdapter(), None)
    assert error.__cause__ is None and error.__context__ is None
    assert 'authored-private-broker-chained-sentinel' not in ''.join(traceback.format_exception(error))


def test_process_upload_commit_cancellation_clears_both_guards_and_fences_gate(monkeypatch):
    from contextlib import contextmanager
    from modules.ingestion import authority_bridge as module
    from modules.ingestion.service import _ProcessTransition
    gate = ReleaseGate(supervisor_epoch=1)
    register(gate)
    bridge = module.SyntheticAuthorityBridge(gate, 1)
    monkeypatch.setattr(module, 'connection', SimpleNamespace(in_atomic_block=False))
    @contextmanager
    def atomic(*args, **kwargs):
        yield
    monkeypatch.setattr(module, 'transaction', SimpleNamespace(
        get_autocommit=lambda: True, atomic=atomic,
        on_commit=lambda callback: pytest.fail('Cancellation reached a commit witness'),
    ))
    monkeypatch.setattr(module, 'locked', lambda upload_id: (object(), object()))
    def cancelled_orchestration(upload_id, store, scanner, parser, assets, runner, *, abort_errors):
        def cancelled_mutation(quota, upload):
            raise KeyboardInterrupt('authored-broker-mutation-cancellation')
        return runner(_ProcessTransition.START_SCANNER, cancelled_mutation)
    monkeypatch.setattr(module, '_process', cancelled_orchestration)
    with pytest.raises(KeyboardInterrupt, match='authored-broker-mutation-cancellation'):
        bridge.process_upload(UUID(OBJECT_A), None, None, None)
    assert not getattr(module._thread, 'active', False)
    assert not getattr(module._thread, 'processing', False)
    assert gate.is_reconciliation_required() and gate.is_invalidated(DISPATCH_A)
    monkeypatch.setattr(module, '_process', lambda *args, **kwargs: 'guard-restored')
    assert bridge.process_upload(uuid4(), None, None, None) == 'guard-restored'
