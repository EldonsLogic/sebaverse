"""Same-process authority bridge for trusted authored PDF fixture controllers.

Controllers share a gate and route processing, withdrawal and cleanup through this bridge.
The transfer callback only captures payload already staged by the broker.
Run fixture computation after it returns. Other authority writers and native
descriptor handling are outside this boundary.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import partial, wraps
import hashlib
import threading
from time import monotonic_ns, time as _wall_time
from types import MappingProxyType
from uuid import UUID

from django.db import IntegrityError, connection, transaction

from modules.access.service import authorized_witnesses
from modules.identity import consent
from workers.parser.digital_pdf import _SCANNER_ID, _matches
from workers.parser.dispatch_deadline import DispatchDeadline
from workers.parser.release_gate import (
    REASON_CODES, BrokerCommitOutcome, ReleaseGate, ReleaseGateError, ScanAttestation, SourceIdentity,
)

from . import cleanup
from . import service as _service
from .contracts import canonical
from .models import RESULT_CLOCK_SKEW_SECONDS, DispatchStageClaim, ScanResultInvocation
from .service import (
    Conflict, Denied, _PROCESS_RELEASES, _ProcessTransition, _process,
    complete_withdrawal, fence_withdrawal_in_tx, locked, scope,
)
from .stage_claims import ClaimDenied, _claim_binding

_thread = threading.local()
_SCANNER = DispatchStageClaim.Stage.SCANNER
_PARSER = DispatchStageClaim.Stage.PARSER


class _CommittedProcessConflict(Exception):
    """A broker conflict confirmed after rollback and outer commit."""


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
        except (ReleaseGateError, _CommittedProcessConflict):
            raise
        except Exception:
            # A failed read denies capture without exposing database details.
            pass
        finally:
            del _thread.active
        raise ReleaseGateError('authority_denied') from None

    return run


def _spend_invocation(payload, dispatch_id, scanner_id):
    """Durably spend a verified result's invocation id in its own committed transaction (AUTH-048 S1).

    Returns True only when the spend row is confirmed committed (on_commit ran). A duplicate invocation id or
    dispatch id raises `invalid_argument` without chaining the database error (PostgreSQL's unique-violation
    detail contains the id). Any other database error, including an ambiguous commit, propagates to `_command`,
    which maps it to a content-free `authority_denied`. Callers are inside `_command` (autocommit, no outer atomic).
    """
    committed = False
    duplicate = False

    def confirm_commit():
        nonlocal committed
        committed = True

    try:
        with transaction.atomic(durable=True):
            ScanResultInvocation.objects.create(
                invocation_id=payload['invocation_id'], dispatch_id=dispatch_id, scanner_id=scanner_id,
                key_id=payload['key_id'], expires_at=datetime.fromtimestamp(payload['expires_at'], timezone.utc),
                spent_at=datetime.now(timezone.utc),
            )
            transaction.on_commit(confirm_commit)
    except IntegrityError:
        # Caught outside the atomic block: the failed transaction is already rolled back.
        duplicate = True
    if duplicate:
        raise ReleaseGateError('invalid_argument') from None
    return committed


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

    def matches_parser(self, claim):
        return (
            claim.stage == _PARSER and claim.owner_id == self.owner_id
            and claim.asset_id == self.expected['parser_id']
            and _matches_binding(claim, self.binding)
        )

    def matches_live_authority(self, quota, upload):
        pinned = self.witnesses
        binding, scope_digest, witnesses = _live_binding(
            quota, upload, pinned_consent_id=pinned.consent_id,
            pinned_entitlement_id=pinned.entitlement_id,
        )
        return (
            binding == self.binding and scope_digest == self.expected['scope_digest']
            and witnesses.consent_id == pinned.consent_id
            and witnesses.entitlement_id == pinned.entitlement_id
            and witnesses.consent_expires_at == pinned.consent_expires_at
            and witnesses.entitlement_expires_at == pinned.entitlement_expires_at
            and witnesses.checked_at < pinned.authority_cutoff
        )


class SyntheticAuthorityBridge:
    def __init__(self, gate, supervisor_epoch):
        if type(gate) is not ReleaseGate or type(supervisor_epoch) is not int or supervisor_epoch < 1:
            raise ReleaseGateError('invalid_argument')
        self._gate = gate
        self._supervisor_epoch = supervisor_epoch
        self._registrations = {}
        # Fast fail-closed pre-check: invocation id -> signed expires_at (epoch s) of results presented to this
        # bridge. Never sufficient alone; the durable spend row decides. Entries are pruned only after
        # expires_at + RESULT_CLOCK_SKEW_SECONDS, when the envelope can no longer verify.
        self._used_invocations = {}
        self._invocation_lock = threading.Lock()

    def pinned_witnesses(self, dispatch_id):
        if type(dispatch_id) is not UUID:
            return None
        registration = self._registrations.get(dispatch_id)
        return registration.witnesses if registration is not None else None

    def process_upload(self, upload_id, store, scanner, parser):
        """Run the authored upload broker with per-transition authority commits."""
        if (getattr(_thread, 'active', False) or getattr(_thread, 'processing', False)
                or type(upload_id) is not UUID):
            raise ReleaseGateError('invalid_argument')
        try:
            if connection.in_atomic_block or not transaction.get_autocommit():
                raise ReleaseGateError('invalid_argument')
            # Stage controllers can call bridge methods between commits.
            _thread.processing = True
            try:
                return _process(
                    upload_id, store, scanner, parser,
                    partial(self._run_process_transition, upload_id),
                    abort_errors=(ReleaseGateError, _CommittedProcessConflict),
                )
            finally:
                del _thread.processing
        except ReleaseGateError as denial:
            # An adapter or failed fallback may have chained private context.
            code = getattr(denial, 'code', None) if type(denial) is ReleaseGateError else None
            error = ReleaseGateError(code if type(code) is str and code in REASON_CODES else 'authority_denied')
        except _CommittedProcessConflict:
            error = Conflict('Upload processing conflict')
        except Exception:
            error = ReleaseGateError('authority_denied')
        raise error from None

    def _matches_process_attempt(self, quota, upload, attempt, parser_id, registration, required_stage):
        if (parser_id != registration.expected['parser_id']
                or attempt.generation != registration.binding['generation']
                or not registration.matches_scanner(attempt.scanner_claim)):
            return False
        try:
            if not registration.matches_live_authority(quota, upload):
                return False
        except ReleaseGateError as error:
            if error.code == 'authority_denied':
                return False
            raise

        claims = DispatchStageClaim.objects.select_for_update()
        scanner_claim = claims.filter(pk=registration.scanner_claim_id).first()
        if scanner_claim is None or not registration.matches_scanner(scanner_claim):
            return False
        if required_stage == 'scanner':
            return True
        parser_claim = claims.filter(dispatch_id=attempt.dispatch_id, stage=_PARSER).first()
        return parser_claim is not None and registration.matches_parser(parser_claim)

    @_command
    def _run_process_transition(self, upload_id, transition, mutation, *, attempt=None, parser_id=None):
        starting = transition is _ProcessTransition.START_SCANNER
        required_stage = _PROCESS_RELEASES.get(transition)
        terminal = transition in (_ProcessTransition.FAIL_SCAN_OR_PARSE, _ProcessTransition.FAIL_MANIFEST_WRITE)
        if not (starting or required_stage or terminal):
            raise ReleaseGateError('invalid_argument')
        registration = None
        if required_stage:
            registration = self._registrations.get(attempt.dispatch_id)
            if registration is None:
                raise ReleaseGateError('authority_denied')
        committed = False
        result = error = None

        def confirm_commit():
            nonlocal committed
            committed = True

        def commit_check():
            nonlocal result, error
            with transaction.atomic(durable=True):
                quota, upload = locked(upload_id)
                if registration is not None and not self._matches_process_attempt(
                    quota, upload, attempt, parser_id, registration, required_stage,
                ):
                    error = ReleaseGateError('authority_denied')
                else:
                    # Confirm expected conflicts only after rolling back the whole mutation.
                    try:
                        with transaction.atomic():
                            result = mutation(quota, upload)
                    except Conflict:
                        error = _CommittedProcessConflict()
                    except (Denied, ClaimDenied):
                        error = ReleaseGateError('authority_denied')
                transaction.on_commit(confirm_commit)
            if not committed:
                return None
            # A scanner-unavailable update does not replace the previous dispatch.
            if error is not None or (starting and result[1] is None):
                return BrokerCommitOutcome.NO_CHANGE
            return BrokerCommitOutcome.COMMITTED

        gate_args = {'supervisor_epoch': self._supervisor_epoch, 'object_id': str(upload_id)}
        if starting:
            self._gate.commit_broker_transition(**gate_args, commit_check=commit_check)
        elif terminal:
            self._gate.invalidate(**gate_args, dispatch_id=str(attempt.dispatch_id),
                                  commit_check=lambda: commit_check() is not None)
        else:
            self._gate.commit_broker_transition(
                **gate_args, dispatch_id=str(attempt.dispatch_id), owner_id=str(attempt.scanner_claim.owner_id),
                required_stage=required_stage, clock=lambda: (datetime.now(timezone.utc), monotonic_ns()),
                commit_check=commit_check,
            )
        if error is not None:
            raise error
        return result

    @_command
    def register_claim(self, scanner_claim_id, parser_id, source_identity, deadline, job_expires_at):
        """Bind a committed scanner attempt to live authority and trusted fixture provenance."""
        revision = self._gate.registration_revision(supervisor_epoch=self._supervisor_epoch)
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

        # Compare the revision after releasing DB locks. Stage release still
        # rechecks live authority.
        self._gate.register_dispatch(
            supervisor_epoch=self._supervisor_epoch, owner_id=str(registration.owner_id),
            expected=expected, source_identity=source_identity, deadline=deadline,
            job_expires_at=job_expires_at, now=datetime.now(timezone.utc), now_monotonic_ns=monotonic_ns(),
            expected_revision=revision,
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
                if not registration.matches_live_authority(quota, upload):
                    return False
                claims = DispatchStageClaim.objects.select_for_update()
                scanner_claim = claims.get(pk=registration.scanner_claim_id)
                if not registration.matches_scanner(scanner_claim):
                    return False
                if claim.stage == _SCANNER:
                    return claim.pk == scanner_claim.pk
                parser_claim = claims.get(pk=claim.pk)
                return registration.matches_parser(parser_claim)

        return self._gate.release_stage(
            supervisor_epoch=self._supervisor_epoch, owner_id=str(claim.owner_id),
            dispatch_id=str(claim.dispatch_id), stage=claim.stage, source_identity=source_identity,
            now=datetime.now(timezone.utc), now_monotonic_ns=monotonic_ns(),
            authority_check=authority_check, transfer=transfer,
        )

    @_command
    def record_clean_scan(self, scanner_claim_id, result_envelope, scan_expires_at):
        """Bind a controller-signed clean scan result envelope to its original scanner release.

        Only a result envelope signed by `ScannerController.attest_scan_run` with the server-owned key in
        `service.SCAN_RESULT_KEYS` is accepted; a `ScanVerdict`, other objects and unsigned dicts are refused. It must
        bind this registration's dispatch, source hash, byte count and scanner id and the definitions and command
        digests of the server registry row (`service.RUNTIME_ASSETS`, empty until a scanner is qualified). Each
        controller invocation id is usable once: it is durably spent (`ScanResultInvocation`, unique invocation id
        and dispatch id) in its own committed transaction before the gate is asked. Every refusal before the spend
        leaves no row; a gate refusal after the spend leaves the row and the envelope stays dead.
        """
        if type(result_envelope) is not dict:
            raise ReleaseGateError('invalid_argument')
        claim = _committed_claim(scanner_claim_id)
        registration = self._registrations.get(claim.dispatch_id)
        if registration is None or not registration.matches_scanner(claim):
            raise ReleaseGateError('authority_denied')
        expected = registration.expected
        if expected['dispatch_id'] != str(claim.dispatch_id):
            raise ReleaseGateError('authority_denied')
        payload = _service.verified_scan_result(
            result_envelope, registration.scanner_id, expected['dispatch_id'],
            expected['source_sha256'], expected['byte_count'],
        )
        if payload is None:
            raise ReleaseGateError('invalid_argument')
        # The attestation may not outlive the controller-signed result.
        if (type(scan_expires_at) is not datetime or scan_expires_at.tzinfo is None
                or scan_expires_at.timestamp() > payload['expires_at']):
            raise ReleaseGateError('invalid_argument')
        attestation = ScanAttestation(
            dispatch_id=str(claim.dispatch_id), scanner_id=registration.scanner_id,
            expected=dict(registration.expected), source_identity=registration.source_identity,
            scan_expires_at=scan_expires_at, status='clean',
        )
        # Spend the invocation before the gate is asked, so no outcome lets the same result be used again.
        with self._invocation_lock:
            used = self._used_invocations
            horizon = _wall_time() - RESULT_CLOCK_SKEW_SECONDS
            for invocation_id in [key for key, expires_at in used.items() if expires_at < horizon]:
                del used[invocation_id]
            if payload['invocation_id'] in used:
                raise ReleaseGateError('invalid_argument')
            used[payload['invocation_id']] = payload['expires_at']
        if _spend_invocation(payload, claim.dispatch_id, registration.scanner_id) is not True:
            raise ReleaseGateError('authority_denied')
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
