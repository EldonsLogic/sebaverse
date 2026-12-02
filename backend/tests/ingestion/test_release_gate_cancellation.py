"""Control-flow exceptions must preserve cancellation and fail closed first."""

import asyncio

import pytest

from tests.ingestion.test_release_gate import (
    DISPATCH_A,
    DISPATCH_B,
    OWNER_A,
    ReleaseGate,
    make_attestation,
    make_expected,
    monotonic,
    register,
    reject,
    wall,
)


class SupervisorStopped(BaseException):
    """Authored supervisor interruption distinct from ordinary exceptions."""


INTERRUPTIONS = [asyncio.CancelledError, SupervisorStopped, KeyboardInterrupt, SystemExit]


def release(gate, source, *, stage="scanner", dispatch_id=DISPATCH_A, **callbacks):
    return gate.release_stage(
        supervisor_epoch=1,
        owner_id=OWNER_A,
        dispatch_id=dispatch_id,
        stage=stage,
        source_identity=source,
        now=wall(2),
        now_monotonic_ns=monotonic(2),
        authority_check=callbacks.get("authority_check", lambda: True),
        transfer=callbacks.get("transfer", lambda: True),
    )


def prepare(stage):
    gate = ReleaseGate(supervisor_epoch=1)
    expected, source, _ = register(gate)
    if stage == "parser":
        release(gate, source)
        gate.record_clean_scan(
            supervisor_epoch=1,
            attestation=make_attestation(expected, source),
            now=wall(2),
            now_monotonic_ns=monotonic(2),
        )
    return gate, source


@pytest.mark.parametrize("interruption_type", INTERRUPTIONS)
@pytest.mark.parametrize("stage", ["scanner", "parser"])
def test_authority_interruption_preserves_exception_and_fences_before_escape(stage, interruption_type):
    gate, source = prepare(stage)
    interruption = interruption_type("authored-authority-interruption")
    transfers = []

    def interrupted_authority():
        raise interruption

    with pytest.raises(interruption_type) as caught:
        release(gate, source, stage=stage, authority_check=interrupted_authority,
                transfer=lambda: transfers.append("released") or True)

    assert caught.value is interruption
    assert transfers == []
    assert gate.is_invalidated(DISPATCH_A)
    assert gate.has_pending_teardown(DISPATCH_A) is (stage == "parser")
    gate.confirm_teardown(supervisor_epoch=1, dispatch_id=DISPATCH_A)
    reject("dispatch_invalidated", release, gate, source, stage=stage)
    reject("duplicate_dispatch", register, gate)


@pytest.mark.parametrize("interruption_type", INTERRUPTIONS)
@pytest.mark.parametrize("stage", ["scanner", "parser"])
def test_transfer_interruption_preserves_exception_and_requires_teardown(stage, interruption_type):
    gate, source = prepare(stage)
    interruption = interruption_type("authored-ambiguous-transfer")
    transfers = []

    def interrupted_transfer():
        transfers.append("possibly-delivered")
        raise interruption

    with pytest.raises(interruption_type) as caught:
        release(gate, source, stage=stage, transfer=interrupted_transfer)

    assert caught.value is interruption
    assert transfers == ["possibly-delivered"]
    assert gate.is_invalidated(DISPATCH_A)
    assert gate.has_pending_teardown(DISPATCH_A)
    gate.confirm_teardown(supervisor_epoch=1, dispatch_id=DISPATCH_A)
    assert not gate.has_pending_teardown(DISPATCH_A)
    reject("dispatch_invalidated", release, gate, source, stage=stage,
           transfer=interrupted_transfer)
    assert transfers == ["possibly-delivered"]
    reject("duplicate_dispatch", register, gate)


@pytest.mark.parametrize("interruption_type", INTERRUPTIONS)
@pytest.mark.parametrize("active", [False, True])
def test_commit_interruption_requires_global_reconciliation(active, interruption_type):
    gate, source = prepare("scanner")
    _, other_source, _ = register(gate, expected=make_expected(dispatch_id=DISPATCH_B))
    if active:
        release(gate, source)
    interruption = interruption_type("authored-uncertain-commit")

    def interrupted_commit():
        raise interruption

    with pytest.raises(interruption_type) as caught:
        gate.invalidate(supervisor_epoch=1, dispatch_id=DISPATCH_A,
                        commit_check=interrupted_commit)

    assert caught.value is interruption
    assert gate.is_reconciliation_required()
    assert gate.is_invalidated(DISPATCH_A)
    assert gate.has_pending_teardown(DISPATCH_A) is active
    assert not gate.is_invalidated(DISPATCH_B)
    transfers = []
    reject("reconciliation_required", release, gate, other_source, dispatch_id=DISPATCH_B,
           transfer=lambda: transfers.append("released") or True)
    assert transfers == []
    assert gate.reconcile(supervisor_epoch=1) == (DISPATCH_B,)
    assert not gate.is_reconciliation_required()
    gate.confirm_teardown(supervisor_epoch=1, dispatch_id=DISPATCH_A)
    reject("dispatch_invalidated", release, gate, source)
    reject("dispatch_invalidated", release, gate, other_source, dispatch_id=DISPATCH_B)
    reject("duplicate_dispatch", register, gate)
