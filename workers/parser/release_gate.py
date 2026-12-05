"""Same-host once-only release gate and invalidation fence for worker stages.

Pure standard-library coordination model for DEV-010 / RISK-F3-004:
- One coarse non-reentrant lock serializes registration, clean-scan binding,
  stage release, broker commits, invalidation, teardown and reconciliation.
- One-use (dispatch_id, stage) claims are burned before invoking transfer().
- Failed/ambiguous transfer or post-release invalidation fences the dispatch
  irreversibly and records a mandatory teardown obligation.
- Uncertain invalidation commits fail closed into reconciliation_required.

This module does not perform OS descriptor passing, cgroup teardown, live DB
row-lock coordination, real scanner/PDFium execution, or multi-host consensus.
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import Enum, auto
import hmac
import threading
from types import MappingProxyType
from uuid import UUID

from .digital_pdf import _PDF, _SCANNER_ID, _SHA256, _matches
from .dispatch_deadline import (
    DispatchDeadline,
    DispatchDeadlineError,
    _is_utc_datetime,
)
from .input_transport import _EXPECTED_FIELDS
from .keyless_transport import _snapshot_fields

__all__ = (
    "BrokerCommitOutcome",
    "REASON_CODES",
    "ReleaseGate",
    "ReleaseGateError",
    "ReleaseReceipt",
    "ScanAttestation",
    "SourceIdentity",
)

_MAX_SOURCE_BYTES = 8_388_608
_MAX_ID_LEN = 128
_STAGES = ("scanner", "parser")

REASON_CODES: frozenset[str] = frozenset(
    {
        "invalid_argument",
        "reconciliation_required",
        "epoch_mismatch",
        "owner_mismatch",
        "duplicate_dispatch",
        "unknown_dispatch",
        "dispatch_invalidated",
        "dispatch_binding_mismatch",
        "teardown_pending",
        "stage_already_claimed",
        "stage_not_released",
        "scan_clearance_required",
        "scan_binding_mismatch",
        "source_identity_mismatch",
        "deadline_denied",
        "authority_denied",
        "transfer_failed",
    }
)


class ReleaseGateError(ValueError):
    """Release gate denial with a fixed, content-free reason code."""

    def __init__(self, code: str) -> None:
        if type(code) is not str or code not in REASON_CODES:
            raise ValueError("invalid_reason_code")
        super().__init__(code)
        self.code = code


class BrokerCommitOutcome(Enum):
    """Witnessed outcomes from a trusted broker database callback."""

    COMMITTED = auto()
    NO_CHANGE = auto()


def _check_epoch_arg(supervisor_epoch: object) -> int:
    if type(supervisor_epoch) is not int or supervisor_epoch < 1:
        raise ReleaseGateError("invalid_argument")
    return supervisor_epoch


def _check_nonempty_str(value: object, *, max_len: int = _MAX_ID_LEN) -> str:
    if type(value) is not str or not 1 <= len(value) <= max_len or not value.strip():
        raise ReleaseGateError("invalid_argument")
    return value


def _check_clock_types(now: object, now_monotonic_ns: object) -> None:
    if not _is_utc_datetime(now) or type(now_monotonic_ns) is not int:
        raise ReleaseGateError("invalid_argument")


def _snapshot_expected_strict(expected: object) -> dict[str, object]:
    # The coordination layer binds parser provenance for both native and authored
    # PDF stages. Native entry points still apply their exact parser ID check.
    try:
        snapshot = _snapshot_fields(expected, _EXPECTED_FIELDS)
        for field in ("object_id", "dispatch_id"):
            value = snapshot[field]
            if len(value) != 36 or str(UUID(value)) != value:
                raise ValueError
    except (RuntimeError, ValueError):
        raise ReleaseGateError("invalid_argument") from None
    if (
        not _matches(_SHA256, snapshot["source_sha256"])
        or not _matches(_SHA256, snapshot["scope_digest"])
        or not _matches(_SCANNER_ID, snapshot["parser_id"])
        or snapshot["media_type"] != _PDF
        or not 1 <= snapshot["byte_count"] <= _MAX_SOURCE_BYTES
        or not 1 <= snapshot["generation"] <= 2**31 - 1
    ):
        raise ReleaseGateError("invalid_argument")
    return snapshot


def _expected_matches(
    left: Mapping[str, object], right: Mapping[str, object]
) -> bool:
    if left.keys() != right.keys():
        return False
    for key, right_val in right.items():
        left_val = left[key]
        if type(left_val) is not type(right_val):
            return False
        if key in ("source_sha256", "scope_digest"):
            if not hmac.compare_digest(left_val, right_val):
                return False
        elif left_val != right_val:
            return False
    return True


@dataclass(frozen=True, slots=True)
class SourceIdentity:
    """Immutable sealed-source identity bound to a dispatch."""

    device: int
    inode: int
    byte_count: int
    sha256: str

    def __post_init__(self) -> None:
        if type(self.device) is not int or self.device < 0:
            raise ReleaseGateError("invalid_argument")
        if type(self.inode) is not int or self.inode < 0:
            raise ReleaseGateError("invalid_argument")
        if (
            type(self.byte_count) is not int
            or not 1 <= self.byte_count <= _MAX_SOURCE_BYTES
        ):
            raise ReleaseGateError("invalid_argument")
        if not _matches(_SHA256, self.sha256):
            raise ReleaseGateError("invalid_argument")


@dataclass(frozen=True, slots=True)
class ScanAttestation:
    """Immutable verified clean-scan attestation for a registered dispatch."""

    dispatch_id: str
    scanner_id: str
    expected: Mapping[str, object]
    source_identity: SourceIdentity
    scan_expires_at: datetime
    status: str

    def __post_init__(self) -> None:
        _check_nonempty_str(self.dispatch_id)
        if not _matches(_SCANNER_ID, self.scanner_id):
            raise ReleaseGateError("invalid_argument")
        snapshotted = _snapshot_expected_strict(self.expected)
        if type(self.source_identity) is not SourceIdentity:
            raise ReleaseGateError("invalid_argument")
        if not _is_utc_datetime(self.scan_expires_at):
            raise ReleaseGateError("invalid_argument")
        if type(self.status) is not str or self.status != "clean":
            raise ReleaseGateError("invalid_argument")
        object.__setattr__(self, "expected", MappingProxyType(snapshotted))


@dataclass(frozen=True, slots=True)
class ReleaseReceipt:
    """Immutable receipt returned when a one-use stage release succeeds."""

    dispatch_id: str
    stage: str
    owner_id: str
    supervisor_epoch: int
    remaining_ns: int
    source_identity: SourceIdentity

    def __post_init__(self) -> None:
        _check_nonempty_str(self.dispatch_id)
        if type(self.stage) is not str or self.stage not in _STAGES:
            raise ReleaseGateError("invalid_argument")
        _check_nonempty_str(self.owner_id)
        _check_epoch_arg(self.supervisor_epoch)
        if type(self.remaining_ns) is not int or self.remaining_ns < 1:
            raise ReleaseGateError("invalid_argument")
        if type(self.source_identity) is not SourceIdentity:
            raise ReleaseGateError("invalid_argument")


@dataclass(slots=True)
class _DispatchRecord:
    dispatch_id: str
    owner_id: str
    expected: MappingProxyType
    source_identity: SourceIdentity
    deadline: DispatchDeadline
    job_expires_at: datetime
    claimed_stages: set[str]
    released_stages: set[str]
    active_stages: set[str]
    clean_scan: ScanAttestation | None = None
    invalidated: bool = False
    teardown_pending: bool = False


class ReleaseGate:
    """Coarse single-host release gate and invalidation fence."""

    __slots__ = (
        "_supervisor_epoch",
        "_lock",
        "_reconciliation_required",
        "_registration_revision",
        "_last_wall",
        "_last_monotonic_ns",
        "_dispatches",
    )

    def __init__(self, *, supervisor_epoch: int) -> None:
        self._supervisor_epoch = _check_epoch_arg(supervisor_epoch)
        self._lock = threading.Lock()
        self._reconciliation_required = False
        self._registration_revision = 0
        self._last_wall: datetime | None = None
        self._last_monotonic_ns: int | None = None
        self._dispatches: dict[str, _DispatchRecord] = {}

    def _check_clock_non_regression(
        self, now: datetime, now_monotonic_ns: int
    ) -> bool:
        if self._last_wall is not None and now < self._last_wall:
            return False
        if (
            self._last_monotonic_ns is not None
            and now_monotonic_ns < self._last_monotonic_ns
        ):
            return False
        return True

    def _advance_clock(self, now: datetime, now_monotonic_ns: int) -> None:
        self._last_wall = now
        self._last_monotonic_ns = now_monotonic_ns

    def _fence_dispatches(self, records: Iterable[_DispatchRecord]) -> None:
        # Also fence registrations whose database snapshots are still in flight.
        self._registration_revision += 1
        for record in records:
            record.invalidated = True
            if record.active_stages:
                record.teardown_pending = True

    def registration_revision(self, *, supervisor_epoch: int) -> int:
        """Sample the gate-local ordering revision before reading claim authority."""
        _check_epoch_arg(supervisor_epoch)
        with self._lock:
            if self._reconciliation_required:
                raise ReleaseGateError("reconciliation_required")
            if supervisor_epoch != self._supervisor_epoch:
                raise ReleaseGateError("epoch_mismatch")
            return self._registration_revision

    def register_dispatch(
        self,
        *,
        supervisor_epoch: int,
        owner_id: str,
        expected: Mapping[str, object],
        source_identity: SourceIdentity,
        deadline: DispatchDeadline,
        job_expires_at: datetime,
        now: datetime,
        now_monotonic_ns: int,
        expected_revision: int | None = None,
    ) -> None:
        """Register a dispatch, optionally fencing an externally read snapshot."""
        _check_epoch_arg(supervisor_epoch)
        _check_nonempty_str(owner_id)
        if expected_revision is not None and (
            type(expected_revision) is not int or expected_revision < 0
        ):
            raise ReleaseGateError("invalid_argument")
        snapshotted = _snapshot_expected_strict(expected)
        if type(source_identity) is not SourceIdentity:
            raise ReleaseGateError("invalid_argument")
        if type(deadline) is not DispatchDeadline:
            raise ReleaseGateError("invalid_argument")
        if not _is_utc_datetime(job_expires_at):
            raise ReleaseGateError("invalid_argument")
        _check_clock_types(now, now_monotonic_ns)

        dispatch_id = snapshotted["dispatch_id"]
        if type(dispatch_id) is not str:
            raise ReleaseGateError("invalid_argument")

        with self._lock:
            if self._reconciliation_required:
                raise ReleaseGateError("reconciliation_required")
            if supervisor_epoch != self._supervisor_epoch:
                raise ReleaseGateError("epoch_mismatch")
            if (
                expected_revision is not None
                and expected_revision != self._registration_revision
            ):
                raise ReleaseGateError("authority_denied")
            if dispatch_id in self._dispatches:
                raise ReleaseGateError("duplicate_dispatch")
            if (
                source_identity.byte_count != snapshotted["byte_count"]
                or not hmac.compare_digest(
                    source_identity.sha256, snapshotted["source_sha256"]
                )
            ):
                raise ReleaseGateError("source_identity_mismatch")
            if not self._check_clock_non_regression(now, now_monotonic_ns):
                raise ReleaseGateError("deadline_denied")

            remaining: int | None = None
            try:
                remaining = deadline.remaining_ns(
                    stage="scanner",
                    now=now,
                    now_monotonic_ns=now_monotonic_ns,
                    job_expires_at=job_expires_at,
                )
            except DispatchDeadlineError:
                remaining = None
            if remaining is None:
                raise ReleaseGateError("deadline_denied")

            self._advance_clock(now, now_monotonic_ns)
            self._dispatches[dispatch_id] = _DispatchRecord(
                dispatch_id=dispatch_id,
                owner_id=owner_id,
                expected=MappingProxyType(snapshotted),
                source_identity=source_identity,
                deadline=deadline,
                job_expires_at=job_expires_at,
                claimed_stages=set(),
                released_stages=set(),
                active_stages=set(),
            )

    def record_clean_scan(
        self,
        *,
        supervisor_epoch: int,
        attestation: ScanAttestation,
        now: datetime,
        now_monotonic_ns: int,
    ) -> None:
        _check_epoch_arg(supervisor_epoch)
        if type(attestation) is not ScanAttestation:
            raise ReleaseGateError("invalid_argument")
        _check_clock_types(now, now_monotonic_ns)

        with self._lock:
            if self._reconciliation_required:
                raise ReleaseGateError("reconciliation_required")
            if supervisor_epoch != self._supervisor_epoch:
                raise ReleaseGateError("epoch_mismatch")
            record = self._dispatches.get(attestation.dispatch_id)
            if record is None:
                raise ReleaseGateError("unknown_dispatch")
            if record.invalidated:
                raise ReleaseGateError("dispatch_invalidated")
            if record.teardown_pending:
                raise ReleaseGateError("teardown_pending")
            if "scanner" not in record.released_stages:
                raise ReleaseGateError("scan_binding_mismatch")
            if record.clean_scan is not None:
                raise ReleaseGateError("scan_binding_mismatch")
            if (
                attestation.dispatch_id != record.dispatch_id
                or attestation.source_identity != record.source_identity
                or not _expected_matches(attestation.expected, record.expected)
            ):
                raise ReleaseGateError("scan_binding_mismatch")
            if not self._check_clock_non_regression(now, now_monotonic_ns):
                raise ReleaseGateError("deadline_denied")

            remaining: int | None = None
            try:
                remaining = record.deadline.remaining_ns(
                    stage="parser",
                    now=now,
                    now_monotonic_ns=now_monotonic_ns,
                    job_expires_at=record.job_expires_at,
                    scan_expires_at=attestation.scan_expires_at,
                )
            except DispatchDeadlineError:
                remaining = None
            if remaining is None:
                raise ReleaseGateError("deadline_denied")

            self._advance_clock(now, now_monotonic_ns)
            record.clean_scan = attestation

    def release_stage(
        self,
        *,
        supervisor_epoch: int,
        owner_id: str,
        dispatch_id: str,
        stage: str,
        source_identity: SourceIdentity,
        now: datetime,
        now_monotonic_ns: int,
        authority_check: Callable[[], bool],
        transfer: Callable[[], bool],
    ) -> ReleaseReceipt:
        _check_epoch_arg(supervisor_epoch)
        _check_nonempty_str(owner_id)
        _check_nonempty_str(dispatch_id)
        if type(stage) is not str or stage not in _STAGES:
            raise ReleaseGateError("invalid_argument")
        if type(source_identity) is not SourceIdentity:
            raise ReleaseGateError("invalid_argument")
        _check_clock_types(now, now_monotonic_ns)
        if not callable(authority_check) or not callable(transfer):
            raise ReleaseGateError("invalid_argument")

        with self._lock:
            if self._reconciliation_required:
                raise ReleaseGateError("reconciliation_required")
            if supervisor_epoch != self._supervisor_epoch:
                raise ReleaseGateError("epoch_mismatch")
            record = self._dispatches.get(dispatch_id)
            if record is None:
                raise ReleaseGateError("unknown_dispatch")
            if record.owner_id != owner_id:
                raise ReleaseGateError("owner_mismatch")
            if record.invalidated:
                raise ReleaseGateError("dispatch_invalidated")
            if record.teardown_pending:
                raise ReleaseGateError("teardown_pending")
            if source_identity != record.source_identity:
                raise ReleaseGateError("source_identity_mismatch")
            if stage in record.claimed_stages:
                raise ReleaseGateError("stage_already_claimed")

            scan_expires_at: datetime | None = None
            if stage == "parser":
                attestation = record.clean_scan
                if attestation is None:
                    raise ReleaseGateError("scan_clearance_required")
                if (
                    attestation.dispatch_id != record.dispatch_id
                    or attestation.source_identity != source_identity
                    or not _expected_matches(attestation.expected, record.expected)
                ):
                    raise ReleaseGateError("scan_binding_mismatch")
                scan_expires_at = attestation.scan_expires_at

            if not self._check_clock_non_regression(now, now_monotonic_ns):
                self._fence_dispatches((record,))
                raise ReleaseGateError("deadline_denied")

            remaining: int | None = None
            try:
                remaining = record.deadline.remaining_ns(
                    stage=stage,
                    now=now,
                    now_monotonic_ns=now_monotonic_ns,
                    job_expires_at=record.job_expires_at,
                    scan_expires_at=scan_expires_at,
                )
            except DispatchDeadlineError:
                remaining = None
            if remaining is None:
                self._fence_dispatches((record,))
                raise ReleaseGateError("deadline_denied")

            self._advance_clock(now, now_monotonic_ns)

            auth_ok = False
            try:
                auth_ok = authority_check() is True
            except Exception:
                auth_ok = False
            finally:
                # Preserve cancellation/control flow, but fence before it escapes.
                if not auth_ok:
                    self._fence_dispatches((record,))
            if not auth_ok:
                raise ReleaseGateError("authority_denied")

            # Burn the one-use claim before invoking transfer() so no retry
            # can ever re-release after an ambiguous or failed handoff.
            record.claimed_stages.add(stage)

            transfer_ok = False
            try:
                transfer_ok = transfer() is True
            except Exception:
                transfer_ok = False
            finally:
                if not transfer_ok:
                    # A cancelled handoff may already have transferred a resource,
                    # even though no released/active stage has been recorded yet.
                    self._fence_dispatches((record,))
                    record.teardown_pending = True
            if not transfer_ok:
                raise ReleaseGateError("transfer_failed")

            record.released_stages.add(stage)
            record.active_stages.add(stage)
            return ReleaseReceipt(
                dispatch_id=record.dispatch_id,
                stage=stage,
                owner_id=record.owner_id,
                supervisor_epoch=self._supervisor_epoch,
                remaining_ns=remaining,
                source_identity=record.source_identity,
            )

    def _admit_broker_continuation(
        self, record: _DispatchRecord, required_stage: str,
        clock: Callable[[], tuple[datetime, int]],
    ) -> None:
        if record.invalidated:
            raise ReleaseGateError("dispatch_invalidated")
        if record.teardown_pending:
            raise ReleaseGateError("teardown_pending")
        scan = record.clean_scan
        if scan is None or "scanner" not in record.released_stages:
            raise ReleaseGateError("scan_clearance_required")
        if required_stage not in record.released_stages:
            raise ReleaseGateError("stage_not_released")

        admitted = False
        try:
            sample = clock()
            if type(sample) is not tuple or len(sample) != 2:
                raise ReleaseGateError("invalid_argument")
            now, now_monotonic_ns = sample
            _check_clock_types(now, now_monotonic_ns)
            if self._check_clock_non_regression(now, now_monotonic_ns):
                record.deadline.remaining_ns(
                    stage="parser", now=now, now_monotonic_ns=now_monotonic_ns,
                    job_expires_at=record.job_expires_at, scan_expires_at=scan.scan_expires_at,
                )
                self._advance_clock(now, now_monotonic_ns)
                admitted = True
        except Exception:
            pass
        finally:
            if not admitted:
                self._fence_dispatches((record,))
        if not admitted:
            raise ReleaseGateError("deadline_denied")

    def commit_broker_transition(
        self,
        *,
        supervisor_epoch: int,
        object_id: str,
        commit_check: Callable[[], BrokerCommitOutcome | None],
        dispatch_id: str | None = None,
        owner_id: str | None = None,
        required_stage: str | None = None,
        clock: Callable[[], tuple[datetime, int]] | None = None,
    ) -> BrokerCommitOutcome:
        """Serialize a short database commit with release and invalidation.

        A start has no registered dispatch yet. Once its new claim commits,
        retire previous registrations for that object before releasing the lock.
        Continuations keep the registered dispatch available on a witnessed commit.
        The callback must not perform storage I/O or reenter the gate.
        """
        _check_epoch_arg(supervisor_epoch)
        _check_nonempty_str(object_id)
        if not callable(commit_check):
            raise ReleaseGateError("invalid_argument")
        if dispatch_id is None:
            if owner_id is not None or required_stage is not None or clock is not None:
                raise ReleaseGateError("invalid_argument")
        else:
            _check_nonempty_str(dispatch_id)
            _check_nonempty_str(owner_id)
            if type(required_stage) is not str or required_stage not in _STAGES or not callable(clock):
                raise ReleaseGateError("invalid_argument")

        with self._lock:
            if self._reconciliation_required:
                raise ReleaseGateError("reconciliation_required")
            if supervisor_epoch != self._supervisor_epoch:
                raise ReleaseGateError("epoch_mismatch")
            if dispatch_id is None:
                matching = [record for record in self._dispatches.values()
                            if record.expected["object_id"] == object_id]
            else:
                record = self._dispatches.get(dispatch_id)
                if record is None:
                    raise ReleaseGateError("unknown_dispatch")
                if record.owner_id != owner_id:
                    raise ReleaseGateError("owner_mismatch")
                if record.expected["object_id"] != object_id:
                    raise ReleaseGateError("dispatch_binding_mismatch")
                self._admit_broker_continuation(record, required_stage, clock)
                matching = [record]

            outcome = None
            commit_known = False
            try:
                outcome = commit_check()
                commit_known = outcome is BrokerCommitOutcome.COMMITTED or outcome is BrokerCommitOutcome.NO_CHANGE
            except Exception:
                pass
            finally:
                if not commit_known:
                    self._reconciliation_required = True
                    self._fence_dispatches(matching)
            if not commit_known:
                raise ReleaseGateError("reconciliation_required")
            if dispatch_id is None and outcome is BrokerCommitOutcome.COMMITTED:
                self._fence_dispatches(matching)
            return outcome

    def invalidate(
        self,
        *,
        supervisor_epoch: int,
        dispatch_id: str | None = None,
        object_id: str | None = None,
        scope_digest: str | None = None,
        owner_id: str | None = None,
        commit_check: Callable[[], bool] | None = None,
        all_dispatches: bool = False,
    ) -> tuple[str, ...]:
        """Fence a selection, or explicitly fence every dispatch under one lock."""
        _check_epoch_arg(supervisor_epoch)
        selectors = (dispatch_id, object_id, scope_digest, owner_id)
        if type(all_dispatches) is not bool:
            raise ReleaseGateError("invalid_argument")
        has_selector = any(selector is not None for selector in selectors)
        if all_dispatches == has_selector:
            raise ReleaseGateError("invalid_argument")
        for selector in selectors:
            if selector is not None:
                _check_nonempty_str(selector)
        if commit_check is not None and not callable(commit_check):
            raise ReleaseGateError("invalid_argument")

        with self._lock:
            if supervisor_epoch != self._supervisor_epoch:
                raise ReleaseGateError("epoch_mismatch")

            matching: list[_DispatchRecord] = []
            for record in self._dispatches.values():
                if dispatch_id is not None and record.dispatch_id != dispatch_id:
                    continue
                if object_id is not None and record.expected["object_id"] != object_id:
                    continue
                if scope_digest is not None and (
                    not scope_digest.isascii()
                    or not hmac.compare_digest(
                        record.expected["scope_digest"], scope_digest
                    )
                ):
                    continue
                if owner_id is not None and record.owner_id != owner_id:
                    continue
                matching.append(record)

            if commit_check is not None:
                commit_ok = False
                try:
                    commit_ok = commit_check() is True
                except Exception:
                    commit_ok = False
                finally:
                    if not commit_ok:
                        self._reconciliation_required = True
                        self._fence_dispatches(matching)
                if not commit_ok:
                    raise ReleaseGateError("reconciliation_required")

            self._fence_dispatches(matching)
            return tuple(sorted(record.dispatch_id for record in matching))

    def confirm_teardown(
        self, *, supervisor_epoch: int, dispatch_id: str
    ) -> None:
        _check_epoch_arg(supervisor_epoch)
        _check_nonempty_str(dispatch_id)

        with self._lock:
            if supervisor_epoch != self._supervisor_epoch:
                raise ReleaseGateError("epoch_mismatch")
            record = self._dispatches.get(dispatch_id)
            if record is None:
                raise ReleaseGateError("unknown_dispatch")
            record.active_stages.clear()
            record.teardown_pending = False

    def reconcile(self, *, supervisor_epoch: int) -> tuple[str, ...]:
        _check_epoch_arg(supervisor_epoch)

        with self._lock:
            if supervisor_epoch != self._supervisor_epoch:
                raise ReleaseGateError("epoch_mismatch")
            newly_fenced = [
                record for record in self._dispatches.values() if not record.invalidated
            ]
            self._fence_dispatches(newly_fenced)
            self._reconciliation_required = False
            return tuple(sorted(record.dispatch_id for record in newly_fenced))

    def is_reconciliation_required(self) -> bool:
        with self._lock:
            return self._reconciliation_required

    def has_pending_teardown(self, dispatch_id: str) -> bool:
        _check_nonempty_str(dispatch_id)
        with self._lock:
            record = self._dispatches.get(dispatch_id)
            if record is None:
                raise ReleaseGateError("unknown_dispatch")
            return record.teardown_pending

    def is_invalidated(self, dispatch_id: str) -> bool:
        _check_nonempty_str(dispatch_id)
        with self._lock:
            record = self._dispatches.get(dispatch_id)
            if record is None:
                raise ReleaseGateError("unknown_dispatch")
            return record.invalidated
