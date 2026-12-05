"""Same-process authority bridge for trusted authored PDF fixture controllers.

Controllers share a gate and route canonical withdrawal and cleanup through this bridge.
The transfer callback only captures payload already staged by the broker.
Run fixture computation after it returns. Other authority writers and native
descriptor handling are outside this boundary.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import wraps
import hashlib
import threading
from time import monotonic_ns
from types import MappingProxyType
from uuid import UUID

from django.db import connection, transaction

from modules.access.service import authorized_witnesses
from modules.identity import consent
from workers.parser.digital_pdf import _SCANNER_ID, _matches
from workers.parser.dispatch_deadline import DispatchDeadline
from workers.parser.release_gate import ReleaseGate, ReleaseGateError, ScanAttestation, SourceIdentity

from . import cleanup
from .contracts import canonical
from .models import DispatchStageClaim
from .service import complete_withdrawal, fence_withdrawal_in_tx, locked, scope
from .stage_claims import _claim_binding

_thread = threading.local()
_SCANNER = DispatchStageClaim.Stage.SCANNER
_PARSER = DispatchStageClaim.Stage.PARSER


def _command(operation):
    @wraps(operation)
    def run(*args, **kwargs):
        # Reject reentry before touching the gate, including through another bridge.
        if getattr(_thread, 'active', False):
            raise ReleaseGateError('invalid_argument')
        _thread.active = True
        try:
            if connection.in_atomic_block or not transaction.get_autocommit():
                raise ReleaseGateError('invalid_argument')
            return operation(*args, **kwargs)
        except ReleaseGateError:
            raise
        except Exception:
            # A failed read denies capture without exposing database details.
            pass
        finally:
            del _thread.active
        raise ReleaseGateError('authority_denied') from None

    return run


def _committed_claim(claim_id):
    if type(claim_id) is not int or not 1 <= claim_id < 2**63:
        raise ReleaseGateError('invalid_argument')
    claim = DispatchStageClaim.objects.filter(pk=claim_id).first()
    if claim is None:
        raise ReleaseGateError('authority_denied')
    return claim


@dataclass(frozen=True)
class PinnedWitnesses:
    consent_id: object
    consent_expires_at: datetime
    entitlement_id: object
    entitlement_expires_at: datetime

    @property
    def authority_cutoff(self) -> datetime:
        return min(self.consent_expires_at, self.entitlement_expires_at)


def _live_binding(quota, upload, *, pinned_consent_id=None, pinned_entitlement_id=None):
    if upload.status != 'processing' or upload.quota_id != quota.pk:
        raise ReleaseGateError('authority_denied')
    witnesses = authorized_witnesses(
        upload.actor,
        upload.resource_id,
        pinned_consent_id=pinned_consent_id,
        pinned_entitlement_id=pinned_entitlement_id,
    )
    if witnesses is None:
        raise ReleaseGateError('authority_denied')
    resource = witnesses.resource
    live_scope = scope(resource)
    if (resource.kind != 'file' or resource.purpose != 'tutoring'
            or resource.learner_id != quota.learner_id or resource.course_id != quota.course_id
            or live_scope != upload.scope
            or resource.learner.authorization_generation != upload.authorization_generation):
        raise ReleaseGateError('authority_denied')
    binding = _claim_binding(upload)
    binding['scope'] = canonical(binding['scope'])
    if binding['scope'] != canonical(live_scope):
        raise ReleaseGateError('authority_denied')
    scope_digest = hashlib.sha256(canonical({
        **live_scope,
        'schema': 'sebaverse.synthetic-upload-scope.v1',
        'tenant': str(resource.learner.tenant_id),
        'actor': str(upload.actor_id),
        'resource': str(resource.pk),
        'authorization_generation': resource.learner.authorization_generation,
    })).hexdigest()
    return binding, scope_digest, witnesses


def _matches_binding(claim, binding):
    return all(
        (canonical(claim.scope) if field == 'scope' else getattr(claim, field)) == value
        for field, value in binding.items()
    )


@dataclass(frozen=True)
class _Registration:
    scanner_claim_id: int
    owner_id: UUID
    scanner_id: str
    binding: Mapping
    expected: Mapping
    source_identity: SourceIdentity
    witnesses: PinnedWitnesses

    def matches_scanner(self, claim):
        return (
            claim.pk == self.scanner_claim_id and claim.stage == _SCANNER
            and claim.owner_id == self.owner_id and claim.asset_id == self.scanner_id
            and _matches_binding(claim, self.binding)
        )


class SyntheticAuthorityBridge:
    def __init__(self, gate, supervisor_epoch):
        if type(gate) is not ReleaseGate or type(supervisor_epoch) is not int or supervisor_epoch < 1:
            raise ReleaseGateError('invalid_argument')
        self._gate = gate
        self._supervisor_epoch = supervisor_epoch
        self._registrations = {}

    def pinned_witnesses(self, dispatch_id):
        if type(dispatch_id) is not UUID:
            return None
        registration = self._registrations.get(dispatch_id)
        return registration.witnesses if registration is not None else None

    @_command
    def register_claim(self, scanner_claim_id, parser_id, source_identity, deadline, job_expires_at):
        """Bind a committed scanner attempt to live authority and trusted fixture provenance."""
        claim = _committed_claim(scanner_claim_id)
        if type(deadline) is not DispatchDeadline:
            raise ReleaseGateError('invalid_argument')
        with transaction.atomic(durable=True):
            quota, upload = locked(claim.upload_id)
            binding, scope_digest, witnesses = _live_binding(quota, upload)
            if deadline.expires_at > witnesses.authority_cutoff:
                raise ReleaseGateError('authority_denied')
            scanner_claim = DispatchStageClaim.objects.select_for_update().get(pk=claim.pk)
            if (scanner_claim.stage != _SCANNER or not _matches(_SCANNER_ID, scanner_claim.asset_id)
                    or not _matches_binding(scanner_claim, binding)):
                raise ReleaseGateError('authority_denied')
            expected = {
                'object_id': str(upload.pk),
                'dispatch_id': str(upload.dispatch_id),
                'generation': upload.generation,
                'media_type': upload.media_type,
                'parser_id': parser_id,
                'source_sha256': upload.source_sha256,
                'byte_count': upload.stored_bytes,
                'scope_digest': scope_digest,
            }
            pinned = PinnedWitnesses(
                consent_id=witnesses.consent_id,
                consent_expires_at=witnesses.consent_expires_at,
                entitlement_id=witnesses.entitlement_id,
                entitlement_expires_at=witnesses.entitlement_expires_at,
            )
            registration = _Registration(
                scanner_claim.pk, scanner_claim.owner_id, scanner_claim.asset_id,
                MappingProxyType(binding), MappingProxyType(expected), source_identity,
                pinned,
            )

        # DB locks have been released before entering the gate. Release will
        # recheck the binding in case withdrawal won during registration.
        self._gate.register_dispatch(
            supervisor_epoch=self._supervisor_epoch, owner_id=str(registration.owner_id),
            expected=expected, source_identity=source_identity, deadline=deadline,
            job_expires_at=job_expires_at, now=datetime.now(timezone.utc), now_monotonic_ns=monotonic_ns(),
        )
        # Only the gate's successful one-use registration may publish this snapshot.
        self._registrations[upload.dispatch_id] = registration

    @_command
    def release_stage(self, claim_id, source_identity, transfer):
        """Use a committed stage claim and capture briefly inside the gate."""
        claim = _committed_claim(claim_id)
        registration = self._registrations.get(claim.dispatch_id)
        if registration is None:
            raise ReleaseGateError('authority_denied')

        def authority_check():
            with transaction.atomic(durable=True):
                quota, upload = locked(registration.binding['upload_id'])
                pinned = registration.witnesses
                binding, scope_digest, witnesses = _live_binding(
                    quota,
                    upload,
                    pinned_consent_id=pinned.consent_id,
                    pinned_entitlement_id=pinned.entitlement_id,
                )
                if (binding != registration.binding
                        or scope_digest != registration.expected['scope_digest']
                        or witnesses.consent_id != pinned.consent_id
                        or witnesses.entitlement_id != pinned.entitlement_id
                        or witnesses.consent_expires_at != pinned.consent_expires_at
                        or witnesses.entitlement_expires_at != pinned.entitlement_expires_at
                        or witnesses.checked_at >= pinned.authority_cutoff):
                    return False
                claims = DispatchStageClaim.objects.select_for_update()
                scanner_claim = claims.get(pk=registration.scanner_claim_id)
                if not registration.matches_scanner(scanner_claim):
                    return False
                if claim.stage == _SCANNER:
                    return claim.pk == scanner_claim.pk
                parser_claim = claims.get(pk=claim.pk)
                return (
                    parser_claim.stage == _PARSER and parser_claim.owner_id == registration.owner_id
                    and parser_claim.asset_id == registration.expected['parser_id']
                    and _matches_binding(parser_claim, registration.binding)
                )

        return self._gate.release_stage(
            supervisor_epoch=self._supervisor_epoch, owner_id=str(claim.owner_id),
            dispatch_id=str(claim.dispatch_id), stage=claim.stage, source_identity=source_identity,
            now=datetime.now(timezone.utc), now_monotonic_ns=monotonic_ns(),
            authority_check=authority_check, transfer=transfer,
        )

    @_command
    def record_clean_scan(self, scanner_claim_id, result, scan_expires_at):
        """Bind a trusted authored fixture verdict to its original scanner release."""
        if type(result) is not dict or len(result) != 3:
            raise ReleaseGateError('invalid_argument')
        verdict = result.copy()
        if (any(type(key) is not str or type(value) is not str for key, value in verdict.items())
                or verdict.keys() != {'asset_id', 'sha256', 'status'}):
            raise ReleaseGateError('invalid_argument')
        claim = _committed_claim(scanner_claim_id)
        registration = self._registrations.get(claim.dispatch_id)
        if registration is None or not registration.matches_scanner(claim):
            raise ReleaseGateError('authority_denied')
        if verdict != {'asset_id': registration.scanner_id,
                       'sha256': registration.expected['source_sha256'], 'status': 'clean'}:
            raise ReleaseGateError('invalid_argument')
        attestation = ScanAttestation(
            dispatch_id=str(claim.dispatch_id), scanner_id=registration.scanner_id,
            expected=dict(registration.expected), source_identity=registration.source_identity,
            scan_expires_at=scan_expires_at, status='clean',
        )
        self._gate.record_clean_scan(supervisor_epoch=self._supervisor_epoch, attestation=attestation,
                                     now=datetime.now(timezone.utc), now_monotonic_ns=monotonic_ns())

    @_command
    def withdraw_consent(self, actor, consent_id):
        """Commit canonical withdrawal and conservatively fence this entire gate."""
        committed = False
        record = None

        def confirm_commit():
            nonlocal committed
            committed = True

        def commit_check():
            nonlocal record
            with transaction.atomic(durable=True):
                record = consent.withdraw_consent(actor, consent_id)
                transaction.on_commit(confirm_commit)
            return committed

        self._gate.invalidate(supervisor_epoch=self._supervisor_epoch, all_dispatches=True,
                              commit_check=commit_check)
        return record

    @_command
    def withdraw_upload(self, actor, upload_id, store):
        """Commit upload withdrawal fence under gate lock, then purge and settle outside it."""
        if type(upload_id) is not UUID:
            raise ReleaseGateError('invalid_argument')
        committed = False
        fence = None

        def confirm_commit():
            nonlocal committed
            committed = True

        def commit_check():
            nonlocal fence
            with transaction.atomic(durable=True):
                fence = fence_withdrawal_in_tx(actor, upload_id)
                transaction.on_commit(confirm_commit)
            return committed

        self._gate.invalidate(
            supervisor_epoch=self._supervisor_epoch,
            object_id=str(upload_id),
            commit_check=commit_check,
        )
        return complete_withdrawal(actor, fence, store)

    @_command
    def run_cleanup_batch(self, store, limit=25):
        """Fence each committed cleanup preparation before purging outside the gate."""
        return cleanup.run_batch(store, limit=limit, prepare_target=self._prepare_cleanup_target)

    def _prepare_cleanup_target(self, intent, upload_id):
        if type(upload_id) is not UUID:
            raise ReleaseGateError('invalid_argument')
        committed = False
        preparation = None

        def confirm_commit():
            nonlocal committed
            committed = True

        def commit_check():
            nonlocal preparation
            with transaction.atomic(durable=True):
                preparation = cleanup._prepare_target(intent, upload_id)
                transaction.on_commit(confirm_commit)
            # Even a committed no-op invalidates this object's dispatches.
            return committed

        self._gate.invalidate(
            supervisor_epoch=self._supervisor_epoch,
            object_id=str(upload_id),
            commit_check=commit_check,
        )
        return preparation
