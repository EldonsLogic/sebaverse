"""Registration admission tokens fence stale snapshots; no native or DB proof here."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from types import SimpleNamespace

import pytest

from tests.ingestion.test_release_gate import (
    DISPATCH_A, DISPATCH_B, OBJECT_A, OBJECT_B, OWNER_A, EvilInt,
    issue, make_attestation, make_expected, make_source_identity, monotonic,
    register, reject, wall,
)
from workers.parser.release_gate import BrokerCommitOutcome, ReleaseGate


def revision(gate):
    return gate.registration_revision(supervisor_epoch=1)


def registration(gate, expected_revision, *, dispatch=DISPATCH_A):
    expected = make_expected(dispatch_id=dispatch)
    gate.register_dispatch(
        supervisor_epoch=1, owner_id=OWNER_A, expected=expected,
        source_identity=make_source_identity(expected), deadline=issue(),
        job_expires_at=wall(60), now=wall(0), now_monotonic_ns=monotonic(0),
        expected_revision=expected_revision,
    )


def release(gate, source, *, authority=True, transfer=True, at=2):
    return gate.release_stage(
        supervisor_epoch=1, owner_id=OWNER_A, dispatch_id=DISPATCH_A,
        stage='scanner', source_identity=source, now=wall(at), now_monotonic_ns=monotonic(at),
        authority_check=lambda: authority, transfer=lambda: transfer,
    )


def test_old_snapshot_denied_without_record_then_fresh_retry_and_legacy_omission():
    gate = ReleaseGate(supervisor_epoch=1)
    old = revision(gate)
    gate.invalidate(supervisor_epoch=1, object_id=OBJECT_A)
    fresh = revision(gate)
    assert fresh != old
    reject('authority_denied', registration, gate, old)
    reject('unknown_dispatch', gate.is_invalidated, DISPATCH_A)
    assert revision(gate) == fresh
    registration(gate, fresh)
    assert not gate.is_invalidated(DISPATCH_A)
    assert revision(gate) == fresh
    register(gate, expected=make_expected(dispatch_id=DISPATCH_B))
    assert not gate.is_invalidated(DISPATCH_B)
    assert revision(gate) == fresh


@pytest.mark.parametrize('bad', [True, False, -1, 1.0, '0', [], {}, EvilInt(0)])
def test_registration_revision_requires_exact_nonnegative_int(bad):
    gate = ReleaseGate(supervisor_epoch=1)
    before = revision(gate)
    reject('invalid_argument', registration, gate, bad)
    reject('unknown_dispatch', gate.is_invalidated, DISPATCH_A)
    assert revision(gate) == before


def test_explicit_none_retains_legacy_optional_api():
    gate = ReleaseGate(supervisor_epoch=1)
    gate.invalidate(supervisor_epoch=1, all_dispatches=True)
    before = revision(gate)
    registration(gate, None)
    assert not gate.is_invalidated(DISPATCH_A)
    assert revision(gate) == before


@pytest.mark.parametrize('selector', [
    {'all_dispatches': True}, {'object_id': OBJECT_B}, {'dispatch_id': DISPATCH_B},
    {'owner_id': 'unmatched-owner'}, {'scope_digest': 'b' * 64},
])
def test_every_admitted_invalidation_changes_token_even_empty_or_repeated(selector):
    gate = ReleaseGate(supervisor_epoch=1)
    register(gate)
    for _ in range(2):
        before = revision(gate)
        gate.invalidate(supervisor_epoch=1, **selector)
        after = revision(gate)
        assert after != before
        reject('authority_denied', registration, gate, before, dispatch=DISPATCH_B)
    assert gate.is_invalidated(DISPATCH_A) is selector.get('all_dispatches', False)


def test_committed_start_with_no_matching_records_changes_revision_no_change_does_not():
    gate = ReleaseGate(supervisor_epoch=1)
    before = revision(gate)
    assert gate.commit_broker_transition(supervisor_epoch=1, object_id=OBJECT_A,
        commit_check=lambda: BrokerCommitOutcome.NO_CHANGE) is BrokerCommitOutcome.NO_CHANGE
    assert revision(gate) == before
    gate.commit_broker_transition(supervisor_epoch=1, object_id=OBJECT_B,
        commit_check=lambda: BrokerCommitOutcome.COMMITTED)
    assert revision(gate) != before
    reject('authority_denied', registration, gate, before)


def test_empty_reconciliation_never_restores_old_admission_token():
    gate = ReleaseGate(supervisor_epoch=1)
    initial = revision(gate)
    reject('reconciliation_required', gate.invalidate, supervisor_epoch=1,
        object_id=OBJECT_A, commit_check=lambda: False)
    reject('reconciliation_required', gate.registration_revision, supervisor_epoch=1)
    reject('reconciliation_required', registration, gate, initial)
    assert gate.reconcile(supervisor_epoch=1) == ()
    recovered = revision(gate)
    assert recovered != initial
    reject('authority_denied', registration, gate, initial)
    assert gate.reconcile(supervisor_epoch=1) == ()
    assert revision(gate) != recovered
    reject('authority_denied', registration, gate, recovered)
    registration(gate, revision(gate))


@pytest.mark.parametrize('outcome', [None, False, 'committed'])
def test_ambiguous_start_without_records_requires_reconciliation_and_stales_snapshot(outcome):
    gate = ReleaseGate(supervisor_epoch=1)
    before = revision(gate)
    reject('reconciliation_required', gate.commit_broker_transition,
        supervisor_epoch=1, object_id=OBJECT_A, commit_check=lambda: outcome)
    reject('reconciliation_required', gate.registration_revision, supervisor_epoch=1)
    gate.reconcile(supervisor_epoch=1)
    assert revision(gate) != before
    reject('authority_denied', registration, gate, before)


@pytest.mark.parametrize('failure', ['authority', 'transfer', 'deadline'])
def test_internal_fail_closed_fence_stales_other_inflight_registration(failure):
    gate = ReleaseGate(supervisor_epoch=1)
    _, source, _ = register(gate)
    before = revision(gate)
    code = {'authority': 'authority_denied', 'transfer': 'transfer_failed', 'deadline': 'deadline_denied'}[failure]
    reject(code, release, gate, source, authority=failure != 'authority',
        transfer=failure != 'transfer', at=61 if failure == 'deadline' else 2)
    assert gate.is_invalidated(DISPATCH_A)
    assert revision(gate) != before
    reject('authority_denied', registration, gate, before, dispatch=DISPATCH_B)
    reject('unknown_dispatch', gate.is_invalidated, DISPATCH_B)


def test_healthy_release_attestation_continuation_and_teardown_keep_token():
    gate = ReleaseGate(supervisor_epoch=1)
    expected, source, _ = register(gate)
    before = revision(gate)
    release(gate, source)
    assert revision(gate) == before
    gate.record_clean_scan(supervisor_epoch=1, attestation=make_attestation(expected, source),
        now=wall(2), now_monotonic_ns=monotonic(2))
    assert revision(gate) == before
    for outcome in (BrokerCommitOutcome.COMMITTED, BrokerCommitOutcome.NO_CHANGE):
        assert gate.commit_broker_transition(supervisor_epoch=1, object_id=OBJECT_A,
            dispatch_id=DISPATCH_A, owner_id=OWNER_A, required_stage='scanner',
            clock=lambda: (wall(3), monotonic(3)), commit_check=lambda: outcome) is outcome
        assert revision(gate) == before
    gate.confirm_teardown(supervisor_epoch=1, dispatch_id=DISPATCH_A)
    assert revision(gate) == before


@pytest.mark.parametrize('bad_epoch,code', [(2, 'epoch_mismatch'), (True, 'invalid_argument'), (-1, 'invalid_argument')])
def test_revision_getter_checks_epoch_without_changing_token(bad_epoch, code):
    gate = ReleaseGate(supervisor_epoch=1)
    before = revision(gate)
    reject(code, gate.registration_revision, supervisor_epoch=bad_epoch)
    assert revision(gate) == before


def test_revision_getter_serializes_with_invalidation_commit():
    gate = ReleaseGate(supervisor_epoch=1)
    before = revision(gate)
    entered, resume, reading, finished = Event(), Event(), Event(), Event()
    pool = ThreadPoolExecutor(max_workers=2)
    def held_commit():
        entered.set()
        assert resume.wait(3), 'Test did not resume held invalidation'
        return True
    def read():
        reading.set()
        value = revision(gate)
        finished.set()
        return value
    try:
        invalidating = pool.submit(gate.invalidate, supervisor_epoch=1,
            all_dispatches=True, commit_check=held_commit)
        assert entered.wait(3)
        result = pool.submit(read)
        assert reading.wait(3)
        assert not finished.wait(0.05)
        resume.set()
        invalidating.result(timeout=3)
        assert result.result(timeout=3) != before
    except BaseException:
        resume.set()
        pool.shutdown(wait=False, cancel_futures=True)
        raise
    else:
        pool.shutdown(wait=True)


@pytest.mark.parametrize('guard', ['epoch', 'reconciliation'])
def test_bridge_denies_gate_guard_before_first_claim_database_read(monkeypatch, guard):
    from modules.ingestion import authority_bridge as module
    gate = ReleaseGate(supervisor_epoch=1)
    if guard == 'reconciliation':
        reject('reconciliation_required', gate.invalidate, supervisor_epoch=1,
            all_dispatches=True, commit_check=lambda: False)
    bridge = module.SyntheticAuthorityBridge(gate, 2 if guard == 'epoch' else 1)
    monkeypatch.setattr(module, 'connection', SimpleNamespace(in_atomic_block=False))
    monkeypatch.setattr(module.transaction, 'get_autocommit', lambda: True)
    reads = []
    monkeypatch.setattr(module, '_committed_claim', lambda claim: reads.append(claim))
    reject('epoch_mismatch' if guard == 'epoch' else 'reconciliation_required',
        bridge.register_claim, 1, 'fixture-parser.v1', None, None, None)
    assert reads == []


def test_bridge_samples_revision_before_first_database_read(monkeypatch):
    from modules.ingestion import authority_bridge as module
    gate = ReleaseGate(supervisor_epoch=1)
    bridge = module.SyntheticAuthorityBridge(gate, 1)
    monkeypatch.setattr(module, 'connection', SimpleNamespace(in_atomic_block=False))
    monkeypatch.setattr(module.transaction, 'get_autocommit', lambda: True)
    original = ReleaseGate.registration_revision
    timeline = []
    def snapshot(self, **kwargs):
        timeline.append('revision')
        return original(self, **kwargs)
    def first_read(claim):
        timeline.append('database')
        raise RuntimeError('authored-read-stop')
    monkeypatch.setattr(ReleaseGate, 'registration_revision', snapshot)
    monkeypatch.setattr(module, '_committed_claim', first_read)
    reject('authority_denied', bridge.register_claim, 1, 'fixture-parser.v1', None, None, None)
    assert timeline == ['revision', 'database']


@pytest.mark.parametrize('operation', ['authority', 'transfer', 'invalidate', 'broker'])
@pytest.mark.parametrize('interruption_type', [asyncio.CancelledError, KeyboardInterrupt, SystemExit])
def test_control_flow_interruption_stales_pending_registration_before_escape(operation, interruption_type):
    gate = ReleaseGate(supervisor_epoch=1)
    _, source, _ = register(gate)
    before = revision(gate)
    interruption = interruption_type('authored-registration-interruption')
    def interrupted():
        raise interruption
    with pytest.raises(interruption_type) as caught:
        if operation in ('authority', 'transfer'):
            gate.release_stage(supervisor_epoch=1, owner_id=OWNER_A, dispatch_id=DISPATCH_A,
                stage='scanner', source_identity=source, now=wall(2), now_monotonic_ns=monotonic(2),
                authority_check=interrupted if operation == 'authority' else lambda: True,
                transfer=interrupted if operation == 'transfer' else lambda: True)
        elif operation == 'invalidate':
            gate.invalidate(supervisor_epoch=1, all_dispatches=True, commit_check=interrupted)
        else:
            gate.commit_broker_transition(supervisor_epoch=1, object_id=OBJECT_A,
                commit_check=interrupted)
    assert caught.value is interruption
    if operation in ('invalidate', 'broker'):
        reject('reconciliation_required', gate.registration_revision, supervisor_epoch=1)
        reject('reconciliation_required', registration, gate, before, dispatch=DISPATCH_B)
        gate.reconcile(supervisor_epoch=1)
    assert revision(gate) != before
    reject('authority_denied', registration, gate, before, dispatch=DISPATCH_B)
    reject('unknown_dispatch', gate.is_invalidated, DISPATCH_B)


def test_stale_token_denial_precedes_duplicate_registration_and_clock_regression():
    gate = ReleaseGate(supervisor_epoch=1)
    before = revision(gate)
    _, source, _ = register(gate)
    release(gate, source, at=2)
    gate.invalidate(supervisor_epoch=1, object_id=OBJECT_B)
    # The existing dispatch and earlier timestamp are both invalid registration
    # inputs, but a stale snapshot must fail before either is interpreted.
    reject('authority_denied', registration, gate, before)
    assert not gate.is_invalidated(DISPATCH_A)
