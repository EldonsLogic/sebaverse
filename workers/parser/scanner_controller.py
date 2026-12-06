"""Trusted scanner controller attestation seam for synthetic stdlib testing.

Pure standard-library coordination model for DEV-010 / RISK-F3-004:
- Validates supervisor epoch, pinned RegistryBinding, SourceIdentity,
  expected provenance, DispatchDeadline, and whole-second scan expiry.
- Tracks one-time consumed dispatch IDs and controller-wide monotonically
  non-decreasing wall and monotonic clock watermarks under one non-reentrant
  threading.Lock.
- Independently measures source bytes before invoking a supervised scan
  callback with a fresh opaque per-invocation token.
- Burns the dispatch ID immediately before calling source_reader() or
  scan_runner() so failed measurements, failed runners, rejected verdicts,
  or post-scan expiries can never be retried under the same dispatch ID.
- Emits an HMAC-SHA256 signed scan envelope (byte-compatible with
  modules.ingestion.contracts.verify_manifest and
  workers.parser.launcher_preflight.prepare_request) and a ScanAttestation
  ready for ReleaseGate.record_clean_scan only when every invariant holds.

Explicit non-claims:
- Models and tests the trusted scanner-controller attestation boundary outside
  any native scanner process.
- Depends on a future qualified scanner for actual malware detection and
  cannot establish that a compromised scanner told the truth.
- Executes no real scanner binary, installs no definitions, performs no OS
  isolation or IPC, is not wired into live broker or HTTP routes, and does not
  advance F3 or clear R040, R039, RISK-F3-004, or RISK-F3-005.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import hmac
import re
import secrets
import threading
from types import MappingProxyType

from modules.ingestion.contracts import MAX_BYTES, canonical

from .digital_pdf import _SCANNER_ID, _SHA256, _matches
from .dispatch_deadline import (
    DispatchDeadline,
    DispatchDeadlineError,
    _is_utc_datetime,
    _validate_clock,
)
from .dispatch_provisioner import RegistryBinding
from .keyless_transport import _snapshot_expected
from .release_gate import ScanAttestation, SourceIdentity
from .scan_result_mapper import map_scan_run
from .scan_verdict import ScanVerdict

__all__ = (
    "REASON_CODES",
    "ScanGrant",
    "ScannerController",
    "ScannerControllerError",
    "ScannerVerdict",
    "ScanRunRecord",
    "SignedScanResult",
)

_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_ASCII_TOKEN_128 = re.compile(r"[\x21-\x7e]{1,128}")
_MIN_KEY_BYTES = 32
_MAX_KEY_BYTES = 4096
_MAX_STATUS_LEN = 32

REASON_CODES: frozenset[str] = frozenset(
    {
        "invalid_argument",
        "epoch_mismatch",
        "duplicate_dispatch",
        "source_measurement_mismatch",
        "deadline_denied",
        "runner_failed",
        "verdict_rejected",
    }
)


class ScannerControllerError(ValueError):
    """Scanner controller denial with a fixed, content-free reason code."""

    def __init__(
        self, code: str, *, scan_status: str | None = None, scan_reasons: tuple = ()
    ) -> None:
        if type(code) is not str or code not in REASON_CODES:
            raise ValueError("invalid_reason_code")
        super().__init__(code)
        self.code = code
        # Fixed-vocabulary mapper outcome (never scanner text); empty unless the mapper rejected a run.
        self.scan_status = scan_status
        self.scan_reasons = tuple(scan_reasons)


def _check_epoch_arg(supervisor_epoch: object) -> int:
    if type(supervisor_epoch) is not int or supervisor_epoch < 1:
        raise ScannerControllerError("invalid_argument")
    return supervisor_epoch


def _is_ascii_status(value: object) -> bool:
    return (
        type(value) is str
        and 1 <= len(value) <= _MAX_STATUS_LEN
        and bool(value.strip())
        and all(0x20 <= ord(ch) <= 0x7E for ch in value)
    )


def _snapshot_expected_strict(expected: object) -> dict[str, object]:
    snapshotted: dict[str, object] | None = None
    try:
        snapshotted = _snapshot_expected(expected)
    except (RuntimeError, ValueError):
        snapshotted = None
    if snapshotted is None:
        raise ScannerControllerError("invalid_argument")
    return snapshotted


def _freeze_envelope(envelope: object) -> MappingProxyType[str, object]:
    if not isinstance(envelope, Mapping):
        raise ScannerControllerError("invalid_argument")
    if type(envelope) not in (dict, MappingProxyType):
        raise ScannerControllerError("invalid_argument")
    if set(envelope.keys()) != {"payload", "signature"}:
        raise ScannerControllerError("invalid_argument")
    signature = envelope["signature"]
    if not _matches(_SHA256, signature):
        raise ScannerControllerError("invalid_argument")
    payload = envelope["payload"]
    if type(payload) not in (dict, MappingProxyType):
        raise ScannerControllerError("invalid_argument")
    payload_copy: dict[str, object] = {}
    for key, val in payload.items():
        if type(key) is not str:
            raise ScannerControllerError("invalid_argument")
        payload_copy[key] = val
    return MappingProxyType(
        {
            "payload": MappingProxyType(payload_copy),
            "signature": signature,
        }
    )


@dataclass(frozen=True, slots=True)
class ScanGrant:
    """Immutable scan authorization bound to expected provenance and timing."""

    supervisor_epoch: int
    expected: Mapping[str, object]
    source_identity: SourceIdentity
    registry: RegistryBinding
    expected_rules_digest: str
    deadline: DispatchDeadline
    job_expires_at: datetime
    scan_expires_at: datetime

    def __post_init__(self) -> None:
        _check_epoch_arg(self.supervisor_epoch)
        snapshotted = _snapshot_expected_strict(self.expected)
        if type(self.source_identity) is not SourceIdentity:
            raise ScannerControllerError("invalid_argument")
        expected_bytes = snapshotted["byte_count"]
        expected_sha256 = snapshotted["source_sha256"]
        if (
            self.source_identity.byte_count != expected_bytes
            or type(expected_sha256) is not str
            or not hmac.compare_digest(self.source_identity.sha256, expected_sha256)
        ):
            raise ScannerControllerError("invalid_argument")
        if type(self.registry) is not RegistryBinding:
            raise ScannerControllerError("invalid_argument")
        if self.registry.parser_id != snapshotted["parser_id"]:
            raise ScannerControllerError("invalid_argument")
        if not _matches(_SHA256, self.expected_rules_digest):
            raise ScannerControllerError("invalid_argument")
        if type(self.deadline) is not DispatchDeadline:
            raise ScannerControllerError("invalid_argument")
        if not _is_utc_datetime(self.job_expires_at):
            raise ScannerControllerError("invalid_argument")
        if (
            not _is_utc_datetime(self.scan_expires_at)
            or self.scan_expires_at.microsecond != 0
        ):
            raise ScannerControllerError("invalid_argument")
        object.__setattr__(self, "expected", MappingProxyType(snapshotted))

    @property
    def dispatch_id(self) -> str:
        return self.expected["dispatch_id"]  # type: ignore[return-value]


@dataclass(frozen=True, slots=True)
class ScannerVerdict:
    """Immutable structured verdict returned by a supervised scanner runner."""

    invocation_id: str
    scanner_id: str
    rules_digest: str
    status: str
    bytes_scanned: int
    complete: bool
    timed_out: bool
    skipped: bool
    unsupported: bool
    native_error: bool

    def __post_init__(self) -> None:
        if not _matches(_ASCII_TOKEN_128, self.invocation_id):
            raise ScannerControllerError("invalid_argument")
        if not _matches(_SCANNER_ID, self.scanner_id):
            raise ScannerControllerError("invalid_argument")
        if not _matches(_SHA256, self.rules_digest):
            raise ScannerControllerError("invalid_argument")
        if not _is_ascii_status(self.status):
            raise ScannerControllerError("invalid_argument")
        if type(self.bytes_scanned) is not int or self.bytes_scanned < 0:
            raise ScannerControllerError("invalid_argument")
        if (
            type(self.complete) is not bool
            or type(self.timed_out) is not bool
            or type(self.skipped) is not bool
            or type(self.unsupported) is not bool
            or type(self.native_error) is not bool
        ):
            raise ScannerControllerError("invalid_argument")


@dataclass(frozen=True, slots=True)
class ScanRunRecord:
    """Raw, untrusted facts of one scanner run. Carries no verdict; the controller maps it itself.

    The runner is STILL TRUSTED for every run fact here (exit code, stdout/stderr, argv, expected_path, before/after
    hashes, definitions snapshots including their created_at). `invocation_id` must echo the opaque token the
    controller passed to the runner. Fields are deliberately unvalidated: `map_scan_run` fails closed on anything
    malformed. `definitions_before/after` must be `DefinitionsSnapshot`s minted by `measure_definitions`.
    """

    invocation_id: object
    exit_code: object
    stdout: object
    stderr: object
    timed_out: object
    argv: object
    expected_path: object
    input_size: object
    sha256_before: object
    sha256_after: object
    claimed_sha256: object
    definitions_before: object
    definitions_after: object


@dataclass(frozen=True, slots=True)
class SignedScanResult:
    """Immutable signed scan envelope and release-gate attestation."""

    dispatch_id: str
    invocation_id: str
    scanner_id: str
    rules_digest: str
    measured_bytes: int
    measured_sha256: str
    envelope: Mapping[str, object]
    attestation: ScanAttestation

    def __post_init__(self) -> None:
        if not _matches(_ASCII_TOKEN_128, self.dispatch_id):
            raise ScannerControllerError("invalid_argument")
        if not _matches(_ASCII_TOKEN_128, self.invocation_id):
            raise ScannerControllerError("invalid_argument")
        if not _matches(_SCANNER_ID, self.scanner_id):
            raise ScannerControllerError("invalid_argument")
        if not _matches(_SHA256, self.rules_digest):
            raise ScannerControllerError("invalid_argument")
        if (
            type(self.measured_bytes) is not int
            or not 1 <= self.measured_bytes <= MAX_BYTES
        ):
            raise ScannerControllerError("invalid_argument")
        if not _matches(_SHA256, self.measured_sha256):
            raise ScannerControllerError("invalid_argument")
        if type(self.attestation) is not ScanAttestation:
            raise ScannerControllerError("invalid_argument")
        frozen_envelope = _freeze_envelope(self.envelope)
        object.__setattr__(self, "envelope", frozen_envelope)

    def as_envelope_dict(self) -> dict[str, object]:
        """Return a fresh mutable copy of the signed scan envelope."""
        payload = self.envelope["payload"]
        if not isinstance(payload, Mapping):
            raise ScannerControllerError("invalid_argument")
        return {
            "payload": dict(payload),
            "signature": self.envelope["signature"],
        }


class ScannerController:
    """Single-supervisor trusted scanner controller attestation boundary."""

    __slots__ = (
        "_supervisor_epoch",
        "_lock",
        "_consumed_dispatches",
        "_last_wall",
        "_last_monotonic_ns",
        "_definitions_expected",
    )

    def __init__(
        self, *, supervisor_epoch: int, definitions_expected: Mapping[str, object] | None = None
    ) -> None:
        """`definitions_expected` is the controller-owned pin ({"files": {name: sha256}}) used by
        attest_scan_run; without it that path fails closed. It is never taken from a runner."""
        self._supervisor_epoch = _check_epoch_arg(supervisor_epoch)
        pin: dict[str, object] | None = None
        if definitions_expected is not None:
            files = (
                definitions_expected.get("files")
                if isinstance(definitions_expected, Mapping)
                else None
            )
            if not isinstance(files, Mapping):
                raise ScannerControllerError("invalid_argument")
            pin = {"files": dict(files)}
        self._definitions_expected = pin
        self._lock = threading.Lock()
        self._consumed_dispatches: set[str] = set()
        self._last_wall: datetime | None = None
        self._last_monotonic_ns: int | None = None

    def _validate_clock_pair(
        self,
        now_before: datetime,
        now_before_monotonic_ns: int,
        now_after: datetime,
        now_after_monotonic_ns: int,
    ) -> bool:
        clocks_valid = True
        try:
            _validate_clock(now_before, now_before_monotonic_ns)
            _validate_clock(now_after, now_after_monotonic_ns)
        except DispatchDeadlineError:
            clocks_valid = False
        if not clocks_valid:
            return False
        if now_after < now_before or now_after_monotonic_ns < now_before_monotonic_ns:
            return False
        if self._last_wall is not None and now_before < self._last_wall:
            return False
        if (
            self._last_monotonic_ns is not None
            and now_before_monotonic_ns < self._last_monotonic_ns
        ):
            return False
        return True

    def is_dispatch_consumed(self, dispatch_id: str) -> bool:
        """Return True if dispatch_id has already been consumed by this controller."""
        if not _matches(_ASCII_TOKEN_128, dispatch_id):
            raise ScannerControllerError("invalid_argument")
        with self._lock:
            return dispatch_id in self._consumed_dispatches

    def attest_scan(
        self,
        *,
        supervisor_epoch: int,
        grant: ScanGrant,
        scan_key: bytes,
        source_reader: Callable[[], bytes],
        scan_runner: Callable[[str], ScannerVerdict],
        now_before: datetime,
        now_before_monotonic_ns: int,
        now_after: datetime,
        now_after_monotonic_ns: int,
    ) -> SignedScanResult:
        """Measure source bytes, supervise one scan invocation, and sign only clean verdicts.

        DEPRECATED: signs from a runner-asserted ScannerVerdict (no mapper, no definitions pin). It has no
        production callers; use attest_scan_run. Not renamed or removed because its ~32 test call sites in
        test_scanner_controller.py would need rewriting (follow-up).
        """

        def check(result: object, invocation_id: str, measured_bytes: int, measured_sha256: str) -> None:
            if type(result) is not ScannerVerdict:
                raise ScannerControllerError("runner_failed")
            verdict = result
            if (
                not hmac.compare_digest(verdict.invocation_id, invocation_id)
                or verdict.scanner_id != grant.registry.scanner_id
                or not hmac.compare_digest(
                    verdict.rules_digest, grant.expected_rules_digest
                )
                or verdict.status != "clean"
                or verdict.complete is not True
                or verdict.timed_out is not False
                or verdict.skipped is not False
                or verdict.unsupported is not False
                or verdict.native_error is not False
                or verdict.bytes_scanned != measured_bytes
            ):
                raise ScannerControllerError("verdict_rejected")

        return self._attest(
            supervisor_epoch=supervisor_epoch,
            grant=grant,
            scan_key=scan_key,
            source_reader=source_reader,
            scan_runner=scan_runner,
            check=check,
            now_before=now_before,
            now_before_monotonic_ns=now_before_monotonic_ns,
            now_after=now_after,
            now_after_monotonic_ns=now_after_monotonic_ns,
        )

    def attest_scan_run(
        self,
        *,
        supervisor_epoch: int,
        grant: ScanGrant,
        scan_key: bytes,
        source_reader: Callable[[], bytes],
        scan_run_runner: Callable[[str], ScanRunRecord],
        now_before: datetime,
        now_before_monotonic_ns: int,
        now_after: datetime,
        now_after_monotonic_ns: int,
    ) -> SignedScanResult:
        """Like attest_scan, but the controller maps raw run facts itself instead of trusting a runner verdict.

        Controller-owned: invocation binding, source size/sha256 (independently measured), scanner_id (grant
        registry), rules digest (grant), definitions pin (constructor) and clock (now_after). The runner is still
        trusted for run facts (exit code, output, argv, expected_path, before/after hashes, snapshots incl.
        created_at). The mapper pre-validates the definitions snapshots, but that the launcher mounts the measured
        directory read-only at scan_path remains a launcher contract. Signs only when the mapper result is clean
        AND its verdict binds the measured source hash, registry scanner_id and the grant rules digest.
        """

        def check(result: object, invocation_id: str, measured_bytes: int, measured_sha256: str) -> None:
            if type(result) is not ScanRunRecord:
                raise ScannerControllerError("runner_failed")
            token = result.invocation_id
            if type(token) is not str or not hmac.compare_digest(
                token.encode("utf-8", "surrogatepass"), invocation_id.encode("ascii")
            ):
                raise ScannerControllerError(
                    "verdict_rejected", scan_status="error", scan_reasons=("invocation_mismatch",)
                )
            outcome = None
            try:
                outcome = map_scan_run(
                    scanner_id=grant.registry.scanner_id,
                    exit_code=result.exit_code,
                    stdout=result.stdout,
                    stderr=result.stderr,
                    timed_out=result.timed_out,
                    argv=result.argv,
                    expected_path=result.expected_path,
                    input_size=measured_bytes,
                    claimed_sha256=result.claimed_sha256,
                    sha256_before=result.sha256_before,
                    sha256_after=result.sha256_after,
                    definitions_before=result.definitions_before,
                    definitions_after=result.definitions_after,
                    definitions_expected=self._definitions_expected,
                    clock=now_after.timestamp,
                )
            except Exception:
                outcome = None
            if outcome is None:
                raise ScannerControllerError("verdict_rejected", scan_status="error", scan_reasons=("mapper_failed",))
            verdict = outcome.verdict
            if not outcome.is_clean:
                raise ScannerControllerError(
                    "verdict_rejected", scan_status=outcome.status, scan_reasons=outcome.reasons
                )
            if (
                type(verdict) is not ScanVerdict
                or not verdict.is_clean
                or verdict.scanner_id != grant.registry.scanner_id
                or not hmac.compare_digest(verdict.source_sha256, measured_sha256)
                or not hmac.compare_digest(verdict.definitions_sha256, grant.expected_rules_digest)
            ):
                raise ScannerControllerError("verdict_rejected", scan_status="error", scan_reasons=("verdict_binding_mismatch",))

        return self._attest(
            supervisor_epoch=supervisor_epoch,
            grant=grant,
            scan_key=scan_key,
            source_reader=source_reader,
            scan_runner=scan_run_runner,
            check=check,
            now_before=now_before,
            now_before_monotonic_ns=now_before_monotonic_ns,
            now_after=now_after,
            now_after_monotonic_ns=now_after_monotonic_ns,
        )

    def _attest(
        self,
        *,
        supervisor_epoch: int,
        grant: ScanGrant,
        scan_key: bytes,
        source_reader: Callable[[], bytes],
        scan_runner: Callable[[str], object],
        check: Callable[[object, str, int, str], None],
        now_before: datetime,
        now_before_monotonic_ns: int,
        now_after: datetime,
        now_after_monotonic_ns: int,
    ) -> SignedScanResult:
        with self._lock:
            # 1. Validate supervisor epoch, grant, key, and callbacks.
            _check_epoch_arg(supervisor_epoch)
            if supervisor_epoch != self._supervisor_epoch:
                raise ScannerControllerError("epoch_mismatch")
            if type(grant) is not ScanGrant:
                raise ScannerControllerError("invalid_argument")
            if grant.supervisor_epoch != supervisor_epoch:
                raise ScannerControllerError("epoch_mismatch")
            if (
                type(scan_key) is not bytes
                or not _MIN_KEY_BYTES <= len(scan_key) <= _MAX_KEY_BYTES
            ):
                raise ScannerControllerError("invalid_argument")
            if not callable(source_reader) or not callable(scan_runner):
                raise ScannerControllerError("invalid_argument")

            # 2. Validate clocks and pre-scan deadline without mutating state.
            if not self._validate_clock_pair(
                now_before,
                now_before_monotonic_ns,
                now_after,
                now_after_monotonic_ns,
            ):
                raise ScannerControllerError("deadline_denied")

            remaining_before: int | None = None
            try:
                remaining_before = grant.deadline.remaining_ns(
                    stage="parser",
                    now=now_before,
                    now_monotonic_ns=now_before_monotonic_ns,
                    job_expires_at=grant.job_expires_at,
                    scan_expires_at=grant.scan_expires_at,
                )
            except DispatchDeadlineError:
                remaining_before = None
            if remaining_before is None:
                raise ScannerControllerError("deadline_denied")

            # 3. Enforce one-time per-dispatch execution; burn before any callback.
            dispatch_id = grant.dispatch_id
            if dispatch_id in self._consumed_dispatches:
                raise ScannerControllerError("duplicate_dispatch")
            self._consumed_dispatches.add(dispatch_id)

            # 4. Independently measure source bytes.
            raw: object = None
            reader_failed = False
            try:
                raw = source_reader()
            except Exception:
                reader_failed = True
            if reader_failed or type(raw) is not bytes:
                raise ScannerControllerError("source_measurement_mismatch")

            measured_bytes = len(raw)
            expected_bytes = grant.expected["byte_count"]
            expected_sha256 = grant.expected["source_sha256"]
            if (
                not 1 <= measured_bytes <= MAX_BYTES
                or measured_bytes != expected_bytes
                or measured_bytes != grant.source_identity.byte_count
            ):
                raise ScannerControllerError("source_measurement_mismatch")

            measured_sha256 = hashlib.sha256(raw).hexdigest()
            if (
                type(expected_sha256) is not str
                or not hmac.compare_digest(measured_sha256, expected_sha256)
                or not hmac.compare_digest(measured_sha256, grant.source_identity.sha256)
            ):
                raise ScannerControllerError("source_measurement_mismatch")

            # 5. Invoke supervised scanner runner with a fresh opaque invocation ID.
            invocation_id = secrets.token_hex(16)
            result: object = None
            runner_failed = False
            try:
                result = scan_runner(invocation_id)
            except Exception:
                runner_failed = True
            if runner_failed:
                raise ScannerControllerError("runner_failed")

            # 6. Strictly validate the runner result; fail closed on any anomaly.
            check(result, invocation_id, measured_bytes, measured_sha256)

            # 7. Re-check deadline at post-scan sample and advance clock watermarks.
            remaining_after: int | None = None
            try:
                remaining_after = grant.deadline.remaining_ns(
                    stage="parser",
                    now=now_after,
                    now_monotonic_ns=now_after_monotonic_ns,
                    job_expires_at=grant.job_expires_at,
                    scan_expires_at=grant.scan_expires_at,
                )
            except DispatchDeadlineError:
                remaining_after = None
            if remaining_after is None:
                raise ScannerControllerError("deadline_denied")

            self._last_wall = now_after
            self._last_monotonic_ns = now_after_monotonic_ns

            # 8. Construct and sign the exact scan payload.
            expiry_delta = grant.scan_expires_at - _EPOCH
            expires_at_ts = expiry_delta.days * 86_400 + expiry_delta.seconds
            payload: dict[str, object] = {
                **dict(grant.expected),
                "scanner_id": grant.registry.scanner_id,
                "status": "clean",
                "expires_at": expires_at_ts,
            }
            signature = hmac.new(
                scan_key, canonical(payload), hashlib.sha256
            ).hexdigest()

            # 9. Construct ReleaseGate-ready ScanAttestation.
            attestation = ScanAttestation(
                dispatch_id=dispatch_id,
                scanner_id=grant.registry.scanner_id,
                expected=dict(grant.expected),
                source_identity=grant.source_identity,
                scan_expires_at=grant.scan_expires_at,
                status="clean",
            )

            # 10. Return immutable SignedScanResult.
            return SignedScanResult(
                dispatch_id=dispatch_id,
                invocation_id=invocation_id,
                scanner_id=grant.registry.scanner_id,
                rules_digest=grant.expected_rules_digest,
                measured_bytes=measured_bytes,
                measured_sha256=measured_sha256,
                envelope={"payload": payload, "signature": signature},
                attestation=attestation,
            )
