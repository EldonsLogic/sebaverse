"""Portable gate compatibility and bridge entry guards; no DB race proof here."""
from contextlib import contextmanager
import traceback
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from tests.ingestion.test_release_gate import (
    DISPATCH_A, DISPATCH_B, OBJECT_A, OBJECT_B, OWNER_A, make_expected,
    make_source_identity, register, reject, ReleaseGate,
)
from workers.parser.digital_pdf import _validated_expected
from workers.parser.keyless_transport import _snapshot_expected
from workers.parser.release_gate import ReleaseGateError
from workers.parser.scan_verdict import ScanVerdict
from tests.ingestion import scan_result_fixture as scan_results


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
        lambda: bridge.withdraw_upload(None, uuid4(), None),
        lambda: bridge.run_cleanup_batch(None),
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
        lambda: bridge.record_clean_scan(1, {'payload': {}, 'signature': '0' * 64}, None),
    ]:
        with pytest.raises(ReleaseGateError) as caught:
            operation()
        assert caught.value.code == 'authority_denied'
        assert caught.value.__cause__ is None and caught.value.__context__ is None
        assert 'authored-private-database-sentinel' not in ''.join(traceback.format_exception(caught.value))


@pytest.mark.parametrize('upload_id', [None, 'not-a-uuid', 123, str(uuid4())])
def test_withdraw_upload_rejects_invalid_upload_id_before_database_or_gate(monkeypatch, upload_id):
    from modules.ingestion import authority_bridge as module
    gate = ReleaseGate(supervisor_epoch=1)
    register(gate)
    bridge = module.SyntheticAuthorityBridge(gate, 1)
    monkeypatch.setattr(module, 'connection', SimpleNamespace(in_atomic_block=False))
    monkeypatch.setattr(module, 'transaction', SimpleNamespace(get_autocommit=lambda: True))
    monkeypatch.setattr(ReleaseGate, 'invalidate', lambda *args, **kwargs: pytest.fail('gate touched'))
    with pytest.raises(ReleaseGateError) as caught:
        bridge.withdraw_upload(SimpleNamespace(pk=1), upload_id, None)
    assert caught.value.code == 'invalid_argument'
    assert not gate.is_invalidated(DISPATCH_A)


def test_withdraw_upload_selectively_fences_object_and_completes_outside_gate(monkeypatch):
    from modules.ingestion import authority_bridge as module
    gate = ReleaseGate(supervisor_epoch=1)
    register(gate)
    register(gate, expected=make_expected(dispatch_id=DISPATCH_B, object_id=OBJECT_B))
    bridge = module.SyntheticAuthorityBridge(gate, 1)

    callbacks = []

    @contextmanager
    def fake_atomic(*args, **kwargs):
        assert kwargs.get('durable') is True
        callbacks.clear()
        yield
        for callback in list(callbacks):
            callback()

    monkeypatch.setattr(module, 'connection', SimpleNamespace(in_atomic_block=False))
    monkeypatch.setattr(module, 'transaction', SimpleNamespace(
        get_autocommit=lambda: True,
        atomic=fake_atomic,
        on_commit=callbacks.append,
    ))

    actor = SimpleNamespace(pk=1)
    store = SimpleNamespace(name='fixture-store')
    target_id = UUID(OBJECT_A)
    fence_token = object()
    settled_upload = SimpleNamespace(pk=target_id, status='deleted', purge_confirmed=True)

    def fake_fence(got_actor, got_upload_id):
        assert got_actor is actor and got_upload_id == target_id
        return fence_token

    def fake_complete(got_actor, got_fence, got_store):
        assert got_actor is actor and got_fence is fence_token and got_store is store
        assert gate._lock.acquire(blocking=False)
        gate._lock.release()
        return settled_upload

    monkeypatch.setattr(module, 'fence_withdrawal_in_tx', fake_fence)
    monkeypatch.setattr(module, 'complete_withdrawal', fake_complete)

    assert bridge.withdraw_upload(actor, target_id, store) is settled_upload
    assert gate.is_invalidated(DISPATCH_A)
    assert not gate.is_invalidated(DISPATCH_B)
    assert not gate.is_reconciliation_required()

    gate2 = ReleaseGate(supervisor_epoch=1)
    register(gate2)
    register(gate2, expected=make_expected(dispatch_id=DISPATCH_B, object_id=OBJECT_B))
    bridge2 = module.SyntheticAuthorityBridge(gate2, 1)

    def failing_complete(got_actor, got_fence, got_store):
        assert got_actor is actor and got_fence is fence_token and got_store is store
        assert gate2._lock.acquire(blocking=False)
        gate2._lock.release()
        raise RuntimeError('authored-private-complete-withdrawal-sentinel')

    monkeypatch.setattr(module, 'complete_withdrawal', failing_complete)

    with pytest.raises(ReleaseGateError) as caught:
        bridge2.withdraw_upload(actor, target_id, store)
    assert caught.value.code == 'authority_denied'
    assert caught.value.__cause__ is None and caught.value.__context__ is None
    assert 'authored-private-complete-withdrawal-sentinel' not in ''.join(
        traceback.format_exception(caught.value)
    )
    assert gate2.is_invalidated(DISPATCH_A)
    assert not gate2.is_invalidated(DISPATCH_B)


def test_withdraw_upload_fence_failure_requires_reconciliation_and_skips_complete(monkeypatch):
    from modules.ingestion import authority_bridge as module
    gate = ReleaseGate(supervisor_epoch=1)
    register(gate)
    register(gate, expected=make_expected(dispatch_id=DISPATCH_B, object_id=OBJECT_B))
    bridge = module.SyntheticAuthorityBridge(gate, 1)

    callbacks = []

    @contextmanager
    def fake_atomic(*args, **kwargs):
        assert kwargs.get('durable') is True
        callbacks.clear()
        yield
        for callback in list(callbacks):
            callback()

    monkeypatch.setattr(module, 'connection', SimpleNamespace(in_atomic_block=False))
    monkeypatch.setattr(module, 'transaction', SimpleNamespace(
        get_autocommit=lambda: True,
        atomic=fake_atomic,
        on_commit=callbacks.append,
    ))

    def failing_fence(*args, **kwargs):
        raise RuntimeError('authored-private-fence-sentinel')

    monkeypatch.setattr(module, 'fence_withdrawal_in_tx', failing_fence)
    monkeypatch.setattr(
        module, 'complete_withdrawal',
        lambda *args, **kwargs: pytest.fail('complete_withdrawal must not run after fence failure'),
    )

    with pytest.raises(ReleaseGateError) as caught:
        bridge.withdraw_upload(SimpleNamespace(pk=1), UUID(OBJECT_A), None)
    assert caught.value.code == 'reconciliation_required'
    assert caught.value.__cause__ is None and caught.value.__context__ is None
    assert 'authored-private-fence-sentinel' not in ''.join(
        traceback.format_exception(caught.value)
    )
    assert gate.is_reconciliation_required()
    assert gate.is_invalidated(DISPATCH_A)
    assert not gate.is_invalidated(DISPATCH_B)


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


def _make_witness_pin_harness(monkeypatch, *, consent_expires_at, entitlement_expires_at):
    from datetime import datetime, timedelta, timezone
    import hashlib
    from time import monotonic_ns

    from modules.access import service as access_service
    from modules.ingestion import authority_bridge as module, service as ingestion_service
    from workers.parser.dispatch_deadline import DispatchDeadline
    from workers.parser.release_gate import SourceIdentity

    payload = b'%PDF-1.4\nauthored-witness-pin-fixture'
    sha = hashlib.sha256(payload).hexdigest()
    tenant_id = uuid4()
    learner_id = uuid4()
    course_id = uuid4()
    resource_id = uuid4()
    upload_id = uuid4()
    dispatch_id = uuid4()
    owner_id = uuid4()
    consent_id = uuid4()
    actor = SimpleNamespace(pk=101, is_authenticated=True, is_active=True)
    learner = SimpleNamespace(pk=learner_id, tenant_id=tenant_id, authorization_generation=1)
    resource = SimpleNamespace(
        pk=resource_id, learner=learner, learner_id=learner_id, course_id=course_id,
        kind='file', purpose='tutoring', edition_id='fixture.bridge', edition_version=1,
    )
    quota = SimpleNamespace(pk=202, learner_id=learner_id, course_id=course_id)
    scope_dict = {
        'learner': str(learner_id), 'course': str(course_id),
        'edition': 'fixture.bridge', 'version': 1, 'purpose': 'tutoring',
    }
    upload = SimpleNamespace(
        id=upload_id, pk=upload_id, actor=actor, actor_id=actor.pk,
        resource_id=resource_id, quota_id=quota.pk, dispatch_id=dispatch_id,
        generation=1, authorization_generation=1, source_sha256=sha,
        media_type='application/pdf', declared_bytes=len(payload), stored_bytes=len(payload),
        scope=dict(scope_dict), status='processing',
    )
    claim = SimpleNamespace(
        pk=11, id=11, dispatch_id=dispatch_id, stage='scanner', owner_id=owner_id,
        upload_id=upload_id, actor_id=actor.pk, resource_id=resource_id, quota_id=quota.pk,
        generation=1, authorization_generation=1, source_sha256=sha,
        media_type='application/pdf', declared_bytes=len(payload), stored_bytes=len(payload),
        scope=dict(scope_dict), asset_id='fixture-scanner.v1',
    )
    source = SourceIdentity(device=0, inode=0, byte_count=len(payload), sha256=sha)

    @contextmanager
    def fake_atomic(*args, **kwargs):
        assert kwargs.get('durable') is True
        yield

    class FakeClaimManager:
        def filter(self, **kwargs):
            matched = claim if kwargs.get('pk') == claim.pk else None
            return SimpleNamespace(first=lambda: matched)

        def select_for_update(self):
            def get_claim(**kwargs):
                if kwargs.get('pk') != claim.pk:
                    raise RuntimeError('unexpected claim pk')
                return claim
            return SimpleNamespace(get=get_claim)

    monkeypatch.setattr(module, 'connection', SimpleNamespace(in_atomic_block=False))
    monkeypatch.setattr(module, 'transaction', SimpleNamespace(
        get_autocommit=lambda: True, atomic=fake_atomic, on_commit=lambda cb: cb(),
    ))
    monkeypatch.setattr(module.DispatchStageClaim, 'objects', FakeClaimManager())
    monkeypatch.setattr(module, 'locked', lambda got_upload_id: (quota, upload))
    monkeypatch.setattr(module, 'live', lambda got_upload: resource, raising=False)
    monkeypatch.setattr(ingestion_service, 'authorized_resource', lambda got_actor, got_resource_id: resource)

    state = {
        'consent_id': consent_id,
        'consent_expires_at': consent_expires_at,
        'entitlement_id': 303,
        'entitlement_expires_at': entitlement_expires_at,
        'checked_at': None,
        'return_none': False,
    }
    witness_calls = []

    def fake_authorized_witnesses(
        got_actor, got_resource_id, *, now=None, pinned_consent_id=None, pinned_entitlement_id=None,
    ):
        witness_calls.append((got_actor, got_resource_id, now, pinned_consent_id, pinned_entitlement_id))
        if state['return_none']:
            return None
        checked_at = state['checked_at'] if state['checked_at'] is not None else (
            now if now is not None else datetime.now(timezone.utc)
        )
        return access_service.AuthorityWitnesses(
            resource=resource,
            consent_id=state['consent_id'],
            consent_expires_at=state['consent_expires_at'],
            entitlement_id=state['entitlement_id'],
            entitlement_expires_at=state['entitlement_expires_at'],
            checked_at=checked_at,
        )

    monkeypatch.setattr(access_service, 'authorized_witnesses', fake_authorized_witnesses)
    monkeypatch.setattr(module, 'authorized_witnesses', fake_authorized_witnesses, raising=False)

    gate = ReleaseGate(supervisor_epoch=1)
    bridge = module.SyntheticAuthorityBridge(gate, 1)
    return SimpleNamespace(
        module=module, gate=gate, bridge=bridge, claim=claim, upload=upload,
        source=source, state=state, witness_calls=witness_calls,
        DispatchDeadline=DispatchDeadline, monotonic_ns=monotonic_ns,
        timedelta=timedelta, datetime=datetime, timezone=timezone,
    )


def test_register_claim_enforces_witness_authority_cutoff_and_pins_witnesses(monkeypatch):
    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc)
    consent_expires_at = now + timedelta(seconds=60)
    entitlement_expires_at = now + timedelta(seconds=90)
    harness = _make_witness_pin_harness(
        monkeypatch,
        consent_expires_at=consent_expires_at,
        entitlement_expires_at=entitlement_expires_at,
    )

    with pytest.raises(ReleaseGateError) as bad_deadline:
        harness.bridge.register_claim(
            harness.claim.pk, 'fixture-parser.v1', harness.source,
            SimpleNamespace(expires_at=now + timedelta(seconds=30)),
            now + timedelta(seconds=20),
        )
    assert bad_deadline.value.code == 'invalid_argument'
    assert harness.bridge.pinned_witnesses(harness.claim.dispatch_id) is None

    overlong_deadline = harness.DispatchDeadline.issue(
        issued_at=now,
        issued_monotonic_ns=harness.monotonic_ns(),
        authority_cutoff=now + timedelta(seconds=120),
    )
    with pytest.raises(ReleaseGateError) as overlong:
        harness.bridge.register_claim(
            harness.claim.pk, 'fixture-parser.v1', harness.source,
            overlong_deadline, now + timedelta(seconds=50),
        )
    assert overlong.value.code == 'authority_denied'
    assert harness.bridge.pinned_witnesses(harness.claim.dispatch_id) is None

    exact_deadline = harness.DispatchDeadline.issue(
        issued_at=now,
        issued_monotonic_ns=harness.monotonic_ns(),
        authority_cutoff=consent_expires_at,
    )
    harness.bridge.register_claim(
        harness.claim.pk, 'fixture-parser.v1', harness.source,
        exact_deadline, now + timedelta(seconds=45),
    )
    expected_pin = harness.module.PinnedWitnesses(
        consent_id=harness.state['consent_id'],
        consent_expires_at=consent_expires_at,
        entitlement_id=harness.state['entitlement_id'],
        entitlement_expires_at=entitlement_expires_at,
    )
    assert harness.bridge.pinned_witnesses(harness.claim.dispatch_id) == expected_pin
    assert harness.bridge.pinned_witnesses(harness.claim.dispatch_id).authority_cutoff == consent_expires_at
    assert harness.bridge.pinned_witnesses(uuid4()) is None

    shorter_harness = _make_witness_pin_harness(
        monkeypatch,
        consent_expires_at=consent_expires_at,
        entitlement_expires_at=entitlement_expires_at,
    )
    shorter_deadline = shorter_harness.DispatchDeadline.issue(
        issued_at=now,
        issued_monotonic_ns=shorter_harness.monotonic_ns(),
        authority_cutoff=now + timedelta(seconds=30),
    )
    shorter_harness.bridge.register_claim(
        shorter_harness.claim.pk, 'fixture-parser.v1', shorter_harness.source,
        shorter_deadline, now + timedelta(seconds=20),
    )
    assert shorter_harness.bridge.pinned_witnesses(shorter_harness.claim.dispatch_id) == harness.module.PinnedWitnesses(
        consent_id=shorter_harness.state['consent_id'],
        consent_expires_at=consent_expires_at,
        entitlement_id=shorter_harness.state['entitlement_id'],
        entitlement_expires_at=entitlement_expires_at,
    )


def test_release_stage_revalidates_pinned_witnesses_without_database(monkeypatch):
    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc)
    consent_expires_at = now + timedelta(seconds=60)
    entitlement_expires_at = now + timedelta(seconds=90)

    def register_fresh():
        harness = _make_witness_pin_harness(
            monkeypatch,
            consent_expires_at=consent_expires_at,
            entitlement_expires_at=entitlement_expires_at,
        )
        deadline = harness.DispatchDeadline.issue(
            issued_at=now,
            issued_monotonic_ns=harness.monotonic_ns(),
            authority_cutoff=consent_expires_at,
        )
        harness.bridge.register_claim(
            harness.claim.pk, 'fixture-parser.v1', harness.source,
            deadline, now + timedelta(seconds=45),
        )
        return harness

    mutations = [
        lambda state: state.__setitem__('consent_expires_at', consent_expires_at + timedelta(minutes=10)),
        lambda state: state.__setitem__('entitlement_expires_at', entitlement_expires_at + timedelta(minutes=10)),
        lambda state: state.__setitem__('checked_at', consent_expires_at),
        lambda state: state.__setitem__('checked_at', consent_expires_at + timedelta(seconds=1)),
        lambda state: state.__setitem__('return_none', True),
    ]
    for mutate in mutations:
        harness = register_fresh()
        mutate(harness.state)
        captures = []
        with pytest.raises(ReleaseGateError) as caught:
            harness.bridge.release_stage(
                harness.claim.pk, harness.source, lambda: captures.append('captured') or True,
            )
        assert caught.value.code == 'authority_denied'
        assert captures == []
        assert harness.witness_calls[-1][3:] == (
            harness.state['consent_id'], harness.state['entitlement_id'],
        )

    valid_harness = register_fresh()
    valid_harness.state['checked_at'] = now + timedelta(seconds=10)
    captures = []
    receipt = valid_harness.bridge.release_stage(
        valid_harness.claim.pk, valid_harness.source, lambda: captures.append('captured') or True,
    )
    assert receipt.stage == 'scanner'
    assert captures == ['captured']
    assert valid_harness.witness_calls[-1][3:] == (
        valid_harness.state['consent_id'], valid_harness.state['entitlement_id'],
    )


@pytest.mark.parametrize('limit', [None, True, False, 0, -1, 101, 1.0, '25'])
def test_cleanup_bridge_invalid_limits_never_claim_or_invalidate(monkeypatch, limit):
    from modules.ingestion import authority_bridge as module, cleanup
    gate = ReleaseGate(supervisor_epoch=1)
    register(gate)
    bridge = module.SyntheticAuthorityBridge(gate, 1)
    monkeypatch.setattr(module, 'connection', SimpleNamespace(in_atomic_block=False))
    monkeypatch.setattr(module.transaction, 'get_autocommit', lambda: True)
    monkeypatch.setattr(cleanup, '_claim_intent', lambda: pytest.fail('intent claimed'))
    with pytest.raises(ReleaseGateError) as caught:
        bridge.run_cleanup_batch(None, limit=limit)
    assert caught.value.code == 'authority_denied'
    assert not gate.is_invalidated(DISPATCH_A)
    assert not gate.is_reconciliation_required()


@pytest.mark.parametrize('preparation', [
    ('', 7, {'protocol': 'fixture'}), ('writer_active', None, None),
    ('integrity_error', None, None), ('', None, None), (None, None, None),
])
def test_cleanup_bridge_preserves_exact_preparation_and_batch_result(monkeypatch, preparation):
    from modules.ingestion import authority_bridge as module, cleanup
    gate = ReleaseGate(supervisor_epoch=1)
    register(gate)
    register(gate, expected=make_expected(dispatch_id=DISPATCH_B, object_id=OBJECT_B))
    bridge = module.SyntheticAuthorityBridge(gate, 1)
    callbacks, state = [], {'atomic': False}

    @contextmanager
    def durable(*, durable):
        assert durable is True
        assert not state['atomic']
        state['atomic'] = True
        try:
            yield
        finally:
            state['atomic'] = False
        for callback in callbacks:
            callback()

    monkeypatch.setattr(module, 'connection', SimpleNamespace(in_atomic_block=False))
    monkeypatch.setattr(module, 'transaction', SimpleNamespace(
        get_autocommit=lambda: True, atomic=durable, on_commit=callbacks.append))
    intent, store, result = object(), object(), object()

    def prepare(got_intent, got_upload):
        assert got_intent is intent and got_upload == UUID(OBJECT_A)
        assert state['atomic']
        assert not gate._lock.acquire(blocking=False)
        return preparation

    def run_batch(got_store, limit, *, prepare_target):
        assert got_store is store and limit == 17
        assert prepare_target(intent, UUID(OBJECT_A)) is preparation
        assert not state['atomic']
        assert gate._lock.acquire(blocking=False)
        gate._lock.release()
        assert gate.is_invalidated(DISPATCH_A)
        assert not gate.is_invalidated(DISPATCH_B)
        return result

    monkeypatch.setattr(cleanup, '_prepare_target', prepare)
    monkeypatch.setattr(cleanup, 'run_batch', run_batch)
    assert bridge.run_cleanup_batch(store, limit=17) is result
    assert not gate.is_reconciliation_required()


@pytest.mark.parametrize('missing_commit', [False, True])
def test_cleanup_bridge_ambiguous_preparation_fences_and_redacts(monkeypatch, missing_commit):
    from modules.ingestion import authority_bridge as module, cleanup
    gate = ReleaseGate(supervisor_epoch=1)
    register(gate)
    bridge = module.SyntheticAuthorityBridge(gate, 1)

    @contextmanager
    def durable(**kwargs):
        assert kwargs == {'durable': True}
        yield

    monkeypatch.setattr(module, 'connection', SimpleNamespace(in_atomic_block=False))
    monkeypatch.setattr(module, 'transaction', SimpleNamespace(
        get_autocommit=lambda: True, atomic=durable, on_commit=lambda callback: None))

    def prepare(*args):
        if not missing_commit:
            raise RuntimeError('authored-private-cleanup-sentinel')
        return '', 4, None

    def run_batch(store, limit, *, prepare_target):
        prepare_target(object(), UUID(OBJECT_A))
        pytest.fail('ambiguous preparation returned to storage')

    monkeypatch.setattr(cleanup, '_prepare_target', prepare)
    monkeypatch.setattr(cleanup, 'run_batch', run_batch)
    with pytest.raises(ReleaseGateError) as caught:
        bridge.run_cleanup_batch(None)
    assert caught.value.code == 'reconciliation_required'
    assert caught.value.__cause__ is None and caught.value.__context__ is None
    assert 'authored-private-cleanup-sentinel' not in ''.join(traceback.format_exception(caught.value))
    assert gate.is_reconciliation_required() and gate.is_invalidated(DISPATCH_A)


def test_cleanup_bridge_reentry_rejected_before_claim_and_command_state_recovers(monkeypatch):
    from modules.ingestion import authority_bridge as module, cleanup
    gate = ReleaseGate(supervisor_epoch=1)
    bridge = module.SyntheticAuthorityBridge(gate, 1)
    monkeypatch.setattr(module, 'connection', SimpleNamespace(in_atomic_block=False))
    monkeypatch.setattr(module.transaction, 'get_autocommit', lambda: True)
    calls = []

    def run_batch(store, limit, *, prepare_target):
        calls.append('batch')
        with pytest.raises(ReleaseGateError) as caught:
            bridge.run_cleanup_batch(None)
        assert caught.value.code == 'invalid_argument'
        return None

    monkeypatch.setattr(cleanup, 'run_batch', run_batch)
    assert bridge.run_cleanup_batch(None) is None
    assert bridge.run_cleanup_batch(None) is None
    assert calls == ['batch', 'batch']


@pytest.mark.parametrize('callback', [None, True, 1, 'prepare', object()])
def test_cleanup_internal_seam_rejects_noncallable_before_claim(monkeypatch, callback):
    from modules.ingestion import cleanup
    monkeypatch.setattr(cleanup.transaction, 'get_autocommit', lambda: True)
    monkeypatch.setattr(cleanup, '_claim_intent', lambda: pytest.fail('intent claimed'))
    with pytest.raises(TypeError):
        cleanup.run_batch(None, prepare_target=callback)


def test_cleanup_internal_seam_keeps_default_and_keyword_only_contract(monkeypatch):
    import inspect
    from modules.ingestion import cleanup
    signature = inspect.signature(cleanup.run_batch)
    assert signature.parameters['prepare_target'].kind is inspect.Parameter.KEYWORD_ONLY
    assert signature.parameters['prepare_target'].default is cleanup._prepare_target
    assert signature.parameters['limit'].default == 25
    monkeypatch.setattr(cleanup.transaction, 'get_autocommit', lambda: True)
    monkeypatch.setattr(cleanup, '_claim_intent', lambda: None)
    assert cleanup.run_batch(None) is None
    assert cleanup.run_batch(None, 1) is None
    with pytest.raises(TypeError):
        cleanup.run_batch(None, 1, lambda *args: None)


def test_record_clean_scan_refuses_non_dict_results_before_database(monkeypatch):
    from modules.ingestion import authority_bridge as module
    bridge = module.SyntheticAuthorityBridge(ReleaseGate(supervisor_epoch=1), 1)
    monkeypatch.setattr(module, 'connection', SimpleNamespace(in_atomic_block=False))
    monkeypatch.setattr(module.transaction, 'get_autocommit', lambda: True)
    # None of these may reach the database: a DB touch would raise authority_denied, not invalid_argument.
    def private_failure(*args, **kwargs):
        raise AssertionError('database reached')
    monkeypatch.setattr(module.DispatchStageClaim.objects, 'filter', private_failure)
    for bad in (ScanVerdict('fixture', 'a' * 64, 'clean', 'b' * 64, 'c' * 64),
                ScanVerdict('fixture', 'a' * 64, 'infected', 'b' * 64, 'c' * 64), None, 'clean',
                scan_results.StrSub('clean'), [], SimpleNamespace(payload={}, signature='0' * 64)):
        with pytest.raises(ReleaseGateError) as caught:
            bridge.record_clean_scan(1, bad, None)
        assert caught.value.code == 'invalid_argument'


_SCANNER = 'fixture-scanner.v1'


class FakeSpendStore:
    """DB-free stand-in for the durable spend: unique invocation_id and dispatch_id, atomic commit and on_commit.

    The duplicate error text carries the id, like PostgreSQL's unique-violation detail, so tests can prove it never
    leaks. `commit_error` raises at block exit (after or before the commit, per `commit_lands`); `run_hooks=False`
    models a commit whose on_commit confirmation never ran.
    """

    def __init__(self, events):
        self.events = events
        self.rows = []
        self.creates = []
        self.commit_error = None
        self.commit_lands = False
        self.run_hooks = True
        self._pending = None
        self._hooks = None

    @contextmanager
    def atomic(self, *, durable=False):
        assert durable is True and self._pending is None
        self._pending, self._hooks = [], []
        try:
            yield
        except BaseException:
            self._pending = self._hooks = None
            raise
        pending, hooks = self._pending, self._hooks
        self._pending = self._hooks = None
        if self.commit_error is not None:
            if self.commit_lands:
                self.rows.extend(pending)
            raise self.commit_error
        self.rows.extend(pending)
        self.events.append('commit')
        if self.run_hooks:
            for hook in hooks:
                hook()

    def on_commit(self, hook):
        assert self._hooks is not None
        self._hooks.append(hook)

    def create(self, **fields):
        from django.db import IntegrityError
        assert self._pending is not None
        self.creates.append(fields)
        self.events.append('create')
        for row in self.rows:
            for name in ('invocation_id', 'dispatch_id'):
                if row[name] == fields[name]:
                    raise IntegrityError(f'duplicate key value violates unique constraint DETAIL: Key ({name})=('
                                         f'{fields[name]}) already exists.')
        self._pending.append(dict(fields))


@pytest.fixture
def scan_bridge(monkeypatch):
    """Bridge with a real gate registration and a spy on the gate's record_clean_scan; no database."""
    from modules.ingestion import authority_bridge as module, service
    gate = ReleaseGate(supervisor_epoch=1)
    expected, source, _ = register(gate)
    bridge = module.SyntheticAuthorityBridge(gate, 1)
    monkeypatch.setattr(module, 'connection', SimpleNamespace(in_atomic_block=False))
    monkeypatch.setattr(module.transaction, 'get_autocommit', lambda: True)
    claims = {1: SimpleNamespace(dispatch_id=UUID(DISPATCH_A))}
    monkeypatch.setattr(module, '_committed_claim', lambda claim_id: claims[claim_id])
    bridge._registrations[UUID(DISPATCH_A)] = SimpleNamespace(
        scanner_id=_SCANNER, expected=dict(expected), source_identity=source, matches_scanner=lambda claim: True)
    monkeypatch.setattr(service, 'RUNTIME_ASSETS', service.RuntimeAssets(({
        'kind': 'scanner', 'id': _SCANNER, 'reviewed': True, 'scope': 'authored_fixture_only',
        'source_hashes': [expected['source_sha256']], 'definitions_sha256': scan_results.DEFINITIONS,
        'scan_args_sha256': scan_results.SCAN_ARGS, **scan_results.image_row_fields()},)))
    scan_results.grant_result_key(monkeypatch, service, _SCANNER)
    recorded = []
    events = []
    store = FakeSpendStore(events)
    monkeypatch.setattr(module, 'transaction', SimpleNamespace(
        atomic=store.atomic, on_commit=store.on_commit, get_autocommit=lambda: True))
    monkeypatch.setattr(module, 'ScanResultInvocation', SimpleNamespace(objects=SimpleNamespace(create=store.create)))

    def gate_spy(self, **kwargs):
        events.append('gate')
        recorded.append(kwargs)

    monkeypatch.setattr(ReleaseGate, 'record_clean_scan', gate_spy)
    binding = {'dispatch_id': DISPATCH_A, 'source_sha256': expected['source_sha256'],
               'byte_count': expected['byte_count']}

    def assert_untouched():
        assert recorded == []
        assert gate._dispatches[DISPATCH_A].clean_scan is None
        assert store.creates == [] and store.rows == []

    return SimpleNamespace(bridge=bridge, gate=gate, recorded=recorded, binding=binding, claims=claims,
                           expected=expected, sign=lambda **o: scan_results.signed_result(binding, _SCANNER, **o),
                           assert_untouched=assert_untouched, service=service, store=store, events=events,
                           module=module)


def _expiry():
    from datetime import datetime, timedelta, timezone
    return datetime.now(timezone.utc).replace(microsecond=0) + timedelta(seconds=30)


def _refused(bridge, result, code='invalid_argument'):
    with pytest.raises(ReleaseGateError) as caught:
        bridge.record_clean_scan(1, result, _expiry())
    assert caught.value.code == code
    assert caught.value.__cause__ is None and caught.value.__context__ is None


@pytest.mark.parametrize('case', scan_results.BAD_CASES)
def test_record_clean_scan_refuses_every_unauthenticated_or_unbound_result(scan_bridge, case):
    _refused(scan_bridge.bridge, scan_results.bad_results(scan_bridge.binding, _SCANNER)[case])
    scan_bridge.assert_untouched()


def test_record_clean_scan_accepts_controller_result_once_and_refuses_replay(scan_bridge):
    good = scan_bridge.sign()
    scan_bridge.bridge.record_clean_scan(1, good, _expiry())
    assert len(scan_bridge.recorded) == 1
    attestation = scan_bridge.recorded[0]['attestation']
    assert (attestation.dispatch_id, attestation.scanner_id, attestation.status) == (DISPATCH_A, _SCANNER, 'clean')
    assert dict(attestation.expected) == scan_bridge.expected
    # Same envelope again, and a copy re-presented: the invocation id is spent before the gate is asked.
    for replay in (good, {'payload': dict(good['payload']), 'signature': good['signature']}):
        _refused(scan_bridge.bridge, replay)
    assert len(scan_bridge.recorded) == 1


@pytest.mark.parametrize('late', ['one_year', 'one_second', 'half_second', 'naive', 'not_datetime'])
def test_record_clean_scan_refuses_attestation_outliving_the_signed_result(scan_bridge, late):
    from datetime import datetime, timedelta, timezone
    signed = scan_bridge.sign(expires_in=5)
    limit = datetime.fromtimestamp(signed['payload']['expires_at'], timezone.utc)
    value = {'one_year': limit + timedelta(days=365), 'one_second': limit + timedelta(seconds=1),
             'half_second': limit + timedelta(microseconds=500_000), 'naive': limit.replace(tzinfo=None),
             'not_datetime': signed['payload']['expires_at']}[late]
    with pytest.raises(ReleaseGateError) as caught:
        scan_bridge.bridge.record_clean_scan(1, signed, value)
    assert caught.value.code == 'invalid_argument'
    scan_bridge.assert_untouched()
    # Positive control: exactly the signed expiry is accepted and carried by the attestation.
    scan_bridge.bridge.record_clean_scan(1, signed, limit)
    assert scan_bridge.recorded[0]['attestation'].scan_expires_at == limit


def test_invocation_is_spent_before_the_gate_even_when_gate_refuses(scan_bridge, monkeypatch):
    calls = []

    def refusing_gate(self, **kwargs):
        calls.append(kwargs)
        raise ReleaseGateError('deadline_denied')

    monkeypatch.setattr(ReleaseGate, 'record_clean_scan', refusing_gate)
    good = scan_bridge.sign()
    with pytest.raises(ReleaseGateError) as caught:
        scan_bridge.bridge.record_clean_scan(1, good, _expiry())
    assert caught.value.code == 'deadline_denied'
    _refused(scan_bridge.bridge, good)
    assert len(calls) == 1


def test_concurrent_presentations_of_one_envelope_reach_the_gate_once(scan_bridge, monkeypatch):
    import threading
    calls, outcomes = [], []
    barrier = threading.Barrier(2)

    def slow_gate(self, **kwargs):
        calls.append(kwargs)
        return None

    monkeypatch.setattr(ReleaseGate, 'record_clean_scan', slow_gate)
    good = scan_bridge.sign()
    # Widen the check-then-add window: each membership check waits (briefly) for the other thread to be inside
    # it too. Under the bridge's lock only one thread can be there, so the wait times out harmlessly; without the
    # lock both threads pass the check together and both reach the gate.
    inside = threading.Barrier(2)

    class RacingDict(dict):
        def __contains__(self, item):
            found = super().__contains__(item)  # decide first, then hold the window open before the add
            try:
                inside.wait(timeout=0.5)
            except threading.BrokenBarrierError:
                pass
            return found

    scan_bridge.bridge._used_invocations = RacingDict(scan_bridge.bridge._used_invocations)

    def present():
        barrier.wait(timeout=5)
        try:
            scan_bridge.bridge.record_clean_scan(1, good, _expiry())
            outcomes.append('ok')
        except ReleaseGateError as error:
            outcomes.append(error.code)

    threads = [threading.Thread(target=present) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)
    assert sorted(outcomes) == ['invalid_argument', 'ok']
    assert len(calls) == 1


def test_record_clean_scan_refuses_envelope_from_previous_dispatch(scan_bridge):
    previous = scan_results.signed_result({**scan_bridge.binding, 'dispatch_id': DISPATCH_B}, _SCANNER)
    _refused(scan_bridge.bridge, previous)
    scan_bridge.assert_untouched()
    # Positive control: the current dispatch's envelope is accepted.
    scan_bridge.bridge.record_clean_scan(1, scan_bridge.sign(), _expiry())
    assert len(scan_bridge.recorded) == 1


@pytest.mark.parametrize('missing', ['key', 'registry', 'key_for_other_scanner', 'ambiguous_registry'])
def test_record_clean_scan_requires_server_key_and_registry_row(scan_bridge, monkeypatch, missing):
    service = scan_bridge.service
    if missing == 'key':
        monkeypatch.setattr(service, 'SCAN_RESULT_KEYS', scan_results.MappingProxyType({}))
    elif missing == 'key_for_other_scanner':
        monkeypatch.setattr(service, 'SCAN_RESULT_KEYS', scan_results.MappingProxyType(
            {'other-scanner.v1': scan_results.RESULT_KEY}))
    elif missing == 'registry':
        monkeypatch.setattr(service, 'RUNTIME_ASSETS', service.RuntimeAssets())
    else:
        row = service.RUNTIME_ASSETS.records[0]
        monkeypatch.setattr(service, 'RUNTIME_ASSETS', service.RuntimeAssets(
            (row, {**row, 'scan_args_sha256': '2' * 64})))
    _refused(scan_bridge.bridge, scan_bridge.sign())
    scan_bridge.assert_untouched()


def test_record_clean_scan_refuses_registration_for_another_dispatch(scan_bridge):
    # The claim's dispatch must equal the registration's own dispatch binding.
    scan_bridge.bridge._registrations[UUID(DISPATCH_B)] = scan_bridge.bridge._registrations[UUID(DISPATCH_A)]
    scan_bridge.claims[2] = SimpleNamespace(dispatch_id=UUID(DISPATCH_B))
    with pytest.raises(ReleaseGateError) as caught:
        scan_bridge.bridge.record_clean_scan(2, scan_results.signed_result(
            {**scan_bridge.binding, 'dispatch_id': DISPATCH_B}, _SCANNER), _expiry())
    assert caught.value.code == 'authority_denied'
    scan_bridge.assert_untouched()


def test_record_clean_scan_end_to_end_from_controller(scan_bridge, monkeypatch):
    """Positive path: ScannerController.attest_scan_run -> bridge.record_clean_scan -> gate."""
    from datetime import datetime, timedelta, timezone
    import time as _time
    from tests.ingestion import test_scanner_controller as ctl
    from workers.parser.scan_result_mapper import measure_definitions
    from workers.parser.scan_verdict import clamscan_args_digest
    from workers.parser.scanner_controller import ScanGrant, ScannerController

    service = scan_bridge.service
    raw = ctl._clean_pdf_bytes()
    expected = ctl._make_expected(raw, dispatch_id=DISPATCH_A)
    registration = scan_bridge.bridge._registrations[UUID(DISPATCH_A)]
    registration.scanner_id = ctl.SCANNER_ID_A
    registration.expected = dict(expected)
    monkeypatch.setattr(service, 'RUNTIME_ASSETS', service.RuntimeAssets(({
        'kind': 'scanner', 'id': ctl.SCANNER_ID_A, 'reviewed': True, 'scope': 'authored_fixture_only',
        'source_hashes': [expected['source_sha256']], 'definitions_sha256': ctl.RULES_DIGEST_A,
        'scan_args_sha256': clamscan_args_digest(ctl.ARGV), **ctl.IMAGE_ROW_FIELDS},)))
    scan_results.grant_result_key(monkeypatch, service, ctl.SCANNER_ID_A, ctl.RESULT_KEY_A)
    issued = datetime.fromtimestamp(int(_time.time()), timezone.utc)
    issued_ns = _time.monotonic_ns()
    snap = measure_definitions(ctl.SIGS, scan_path='/sigs', created_at=(issued - timedelta(seconds=5)).isoformat())
    grant = ScanGrant(
        supervisor_epoch=ctl.EPOCH_1, expected=expected, source_identity=ctl._make_source_identity(raw),
        registry=ctl._make_registry(), expected_rules_digest=ctl.RULES_DIGEST_A,
        deadline=ctl._make_deadline(issued_at=issued, issued_monotonic_ns=issued_ns),
        job_expires_at=issued + timedelta(seconds=50), scan_expires_at=issued + timedelta(seconds=45),
    )
    signed = ScannerController(supervisor_epoch=ctl.EPOCH_1, definitions_expected=ctl.PIN,
                               image_pin=ctl.IMAGE_PIN).attest_scan_run(
        supervisor_epoch=ctl.EPOCH_1, grant=grant, scan_key=ctl.SCAN_KEY_A, result_key=ctl.RESULT_KEY_A,
        source_reader=lambda: raw,
        scan_run_runner=lambda inv: ctl._record(raw, inv, definitions_before=snap, definitions_after=snap),
        now_before=issued + timedelta(seconds=1), now_before_monotonic_ns=issued_ns + ctl.SECOND_NS,
        now_after=issued + timedelta(seconds=2), now_after_monotonic_ns=issued_ns + 2 * ctl.SECOND_NS,
    )
    # The launcher scan envelope (other key, other fields) is not a result envelope.
    _refused(scan_bridge.bridge, signed.as_envelope_dict())
    assert scan_bridge.recorded == []
    scan_bridge.bridge.record_clean_scan(1, signed.as_result_envelope_dict(), grant.scan_expires_at)
    assert len(scan_bridge.recorded) == 1
    assert scan_bridge.recorded[0]['attestation'].scanner_id == ctl.SCANNER_ID_A


# --- AUTH-048 S1 durable invocation spend (replay-design.md section 9, DB-free) ---
_POST_SPEND_GATE_CODES = ('unknown_dispatch', 'dispatch_invalidated', 'teardown_pending', 'scan_binding_mismatch',
                          'deadline_denied', 'epoch_mismatch', 'reconciliation_required')


def test_spend_is_committed_once_before_the_gate_with_bound_fields(scan_bridge):
    good = scan_bridge.sign()
    scan_bridge.bridge.record_clean_scan(1, good, _expiry())
    assert scan_bridge.events == ['create', 'commit', 'gate']
    from datetime import datetime, timezone
    [row] = scan_bridge.store.rows
    p = good['payload']
    assert row['invocation_id'] == p['invocation_id'] and row['key_id'] == p['key_id']
    assert row['dispatch_id'] == UUID(DISPATCH_A) and row['scanner_id'] == _SCANNER
    assert row['expires_at'] == datetime.fromtimestamp(p['expires_at'], timezone.utc)
    assert row['spent_at'].tzinfo is not None


def test_unknown_registration_refuses_before_spend(scan_bridge):
    scan_bridge.bridge._registrations.clear()
    _refused(scan_bridge.bridge, scan_bridge.sign(), 'authority_denied')
    scan_bridge.assert_untouched()


def test_duplicate_spend_is_invalid_argument_unchained_and_gate_untouched(scan_bridge):
    good = scan_bridge.sign()
    # Another process already spent this invocation id.
    scan_bridge.store.rows.append({'invocation_id': good['payload']['invocation_id'], 'dispatch_id': uuid4()})
    _refused(scan_bridge.bridge, good)
    assert scan_bridge.recorded == [] and len(scan_bridge.store.creates) == 1


def test_duplicate_dispatch_spend_refused_for_a_fresh_invocation(scan_bridge):
    scan_bridge.store.rows.append({'invocation_id': 'f' * 32, 'dispatch_id': UUID(DISPATCH_A)})
    _refused(scan_bridge.bridge, scan_bridge.sign())
    assert scan_bridge.recorded == []


@pytest.mark.parametrize('commit_lands', [True, False])
def test_ambiguous_commit_is_authority_denied_and_memo_still_refuses(scan_bridge, commit_lands):
    from django.db import OperationalError
    good = scan_bridge.sign()
    scan_bridge.store.commit_error = OperationalError('server closed the connection ' + good['payload']['invocation_id'])
    scan_bridge.store.commit_lands = commit_lands
    _refused(scan_bridge.bridge, good, 'authority_denied')
    assert scan_bridge.recorded == []
    assert len(scan_bridge.store.rows) == (1 if commit_lands else 0)
    scan_bridge.store.commit_error = None
    _refused(scan_bridge.bridge, good)  # memo refuses before any second spend
    assert len(scan_bridge.store.creates) == 1 and scan_bridge.recorded == []


def test_unconfirmed_commit_refuses_and_gate_untouched(scan_bridge):
    scan_bridge.store.run_hooks = False
    _refused(scan_bridge.bridge, scan_bridge.sign(), 'authority_denied')
    assert scan_bridge.recorded == []


@pytest.mark.parametrize('code', _POST_SPEND_GATE_CODES)
def test_gate_refusal_after_spend_propagates_and_envelope_stays_dead(scan_bridge, monkeypatch, code):
    calls = []

    def refusing_gate(self, **kwargs):
        calls.append(kwargs)
        raise ReleaseGateError(code)

    monkeypatch.setattr(ReleaseGate, 'record_clean_scan', refusing_gate)
    good = scan_bridge.sign()
    with pytest.raises(ReleaseGateError) as caught:
        scan_bridge.bridge.record_clean_scan(1, good, _expiry())
    assert caught.value.code == code
    assert len(scan_bridge.store.rows) == 1
    _refused(scan_bridge.bridge, good)
    assert len(calls) == 1 and len(scan_bridge.store.creates) == 1


def test_fresh_bridge_after_restart_refused_by_durable_row(scan_bridge):
    from modules.ingestion.authority_bridge import SyntheticAuthorityBridge
    good = scan_bridge.sign()
    scan_bridge.bridge.record_clean_scan(1, good, _expiry())
    restarted = SyntheticAuthorityBridge(scan_bridge.gate, 1)
    restarted._registrations.update(scan_bridge.bridge._registrations)
    assert restarted._used_invocations == {}
    _refused(restarted, good)
    assert len(scan_bridge.recorded) == 1 and len(scan_bridge.store.rows) == 1


def test_spend_refusals_never_expose_ids_signature_or_key(scan_bridge, caplog):
    import logging
    from django.db import OperationalError
    caplog.set_level(logging.DEBUG)
    good = scan_bridge.sign()
    p = good['payload']
    secrets_ = (p['invocation_id'], good['signature'], p['key_id'], scan_results.RESULT_KEY.hex())
    errors = []
    scan_bridge.store.rows.append({'invocation_id': p['invocation_id'], 'dispatch_id': uuid4()})
    for setup in ('duplicate', 'ambiguous'):
        if setup == 'ambiguous':
            scan_bridge.store.rows.clear()
            scan_bridge.bridge._used_invocations.clear()
            scan_bridge.store.commit_error = OperationalError('Key (invocation_id)=(' + p['invocation_id'] + ')')
        with pytest.raises(ReleaseGateError) as caught:
            scan_bridge.bridge.record_clean_scan(1, good, _expiry())
        errors.append(caught.value)
    for error in errors:
        assert error.__cause__ is None and error.__context__ is None
        text = ''.join(traceback.format_exception(error)) + repr(error) + str(error)
        assert not any(s in text for s in secrets_)
    assert not any(s in caplog.text for s in secrets_)


def test_memo_prunes_only_entries_past_expiry_plus_skew(scan_bridge):
    import time
    from modules.ingestion.models import RESULT_CLOCK_SKEW_SECONDS
    now = int(time.time())
    memo = scan_bridge.bridge._used_invocations
    memo['0' * 32] = now - RESULT_CLOCK_SKEW_SECONDS - 5   # past expiry + skew: pruned
    memo['1' * 32] = now - RESULT_CLOCK_SKEW_SECONDS + 5   # within skew: kept
    memo['2' * 32] = now + 60                               # live: kept
    good = scan_bridge.sign()
    scan_bridge.bridge.record_clean_scan(1, good, _expiry())
    assert set(memo) == {'1' * 32, '2' * 32, good['payload']['invocation_id']}
