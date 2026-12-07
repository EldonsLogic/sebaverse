"""Trusted scanner controller attestation seam for synthetic stdlib testing.

Pure standard-library coordination model for DEV-010 / RISK-F3-004:
- Validates supervisor epoch, pinned RegistryBinding, SourceIdentity,
  expected provenance, DispatchDeadline, and whole-second scan expiry.
- Tracks one-time consumed dispatch IDs and controller-wide monotonically
  non-decreasing wall and monotonic clock watermarks under one non-reentrant
  threading.Lock.
- Independently measures source bytes before invoking a supervised scan-run
  callback with a fresh opaque per-invocation token.
- Burns the dispatch ID immediately before calling source_reader() or
  scan_run_runner() so failed measurements, failed runners, rejected runs,
  or post-scan expiries can never be retried under the same dispatch ID.
- ScannerController.attest_scan_run is the only signing path: the runner
  returns raw run facts (ScanRunRecord) and the controller derives the verdict
  itself with scan_result_mapper.map_scan_run against its own definitions pin.
  No runner-asserted verdict is ever signed.
- Emits an HMAC-SHA256 signed scan envelope (byte-compatible with
  modules.ingestion.contracts.verify_manifest and
  workers.parser.launcher_preflight.prepare_request) and a ScanAttestation
  ready for ReleaseGate.record_clean_scan only when every invariant holds.
- Also emits a separate v3 result envelope (workers.parser.scan_result_envelope)
  signed with a distinct result_key (an active keyring KeyEntry for the
  registry scanner, AUTH-048 S1) over the controller-measured source,
  invocation, registry scanner, mapped definitions/argument digests and the
  entry's key_id/environment; the broker and authority bridge accept a clean
  scan only through it. HMAC custody separation from the verifiers is custody
  only, not a boundary against code in the same process.

Explicit non-claims:
- Models and tests the trusted scanner-controller attestation boundary outside
  any native scanner process.
- Depends on a future qualified scanner for actual malware detection and
  cannot establish that a compromised scanner told the truth; the runner is
  still trusted for the raw run facts it reports.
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
from modules.ingestion.keyring import KeyEntry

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
from .scan_result_envelope import (
    MAX_TTL_SECONDS,
    SCHEMA as _RESULT_SCHEMA,
    ScanResultEnvelopeError,
    binaries_digest,
    sign_scan_result,
)
from .scan_result_mapper import DefinitionsSnapshot, map_scan_run
from .scan_verdict import ScanVerdict

__all__ = (
    "REASON_CODES",
    "ScanGrant",
    "ScannerController",
    "ScannerControllerError",
    "ScanRunRecord",
    "SignedScanResult",
)

_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def _epoch_seconds(moment: datetime) -> int:
    """Whole UTC epoch seconds (floor) of an already-validated aware datetime."""
    delta = moment - _EPOCH
    return delta.days * 86_400 + delta.seconds


_ASCII_TOKEN_128 = re.compile(r"[\x21-\x7e]{1,128}")
_MIN_KEY_BYTES = 32
_MAX_KEY_BYTES = 4096
_IMAGE_ID = re.compile(r"sha256:[0-9a-f]{64}")
_LAUNCH_BINDING_KEYS = frozenset(
    {
        "expected_path",
        "canary_path",
        "canary_signature",
        "expected_known_signatures",
        "definitions_created_at",
    }
)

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
class ScanRunRecord:
    """Raw, untrusted facts of one scanner run. Carries no verdict; the controller maps it itself.

    The runner is STILL TRUSTED for every run fact here (exit code, stdout/stderr, argv, expected_path, before/after
    hashes, definitions snapshots including their created_at). `invocation_id` must echo the opaque token the
    controller passed to the runner. Fields are deliberately unvalidated: `map_scan_run` fails closed on anything
    malformed. `definitions_before/after` must be `DefinitionsSnapshot`s minted by `measure_definitions`.
    `input_size` is not used: the controller passes its own measured source size to the mapper.

    `image_id` and `binary_sha256` (AUTH-042 P1) must equal the controller's `image_pin` or the run is rejected with
    `image_binding_mismatch`; they are reported by the bound launcher (`tools/proofs/scanner_a3.py`), which resolves
    them with `docker image inspect` and `verify_binaries`. The controller checks only equality with its pin: a runner
    can assert these fields, so the pin proves the run *claimed* the reviewed image, not which image actually ran. `docker_argv` is a receipt fact only and is not checked.
    With a controller `launch_binding`, `expected_path` here is ignored in favour of the controller's own value.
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
    image_id: object = None
    binary_sha256: object = None
    docker_argv: object = None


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
    result_envelope: Mapping[str, object]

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
        object.__setattr__(self, "result_envelope", _freeze_envelope(self.result_envelope))

    def as_envelope_dict(self) -> dict[str, object]:
        """Return a fresh mutable copy of the signed scan envelope."""
        payload = self.envelope["payload"]
        if not isinstance(payload, Mapping):
            raise ScannerControllerError("invalid_argument")
        return {
            "payload": dict(payload),
            "signature": self.envelope["signature"],
        }

    def as_result_envelope_dict(self) -> dict[str, object]:
        """Return a fresh mutable copy of the controller-signed result envelope (broker/bridge input)."""
        return {
            "payload": dict(self.result_envelope["payload"]),
            "signature": self.result_envelope["signature"],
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
        "_launch_binding",
        "_image_pin",
    )

    def __init__(
        self,
        *,
        supervisor_epoch: int,
        definitions_expected: Mapping[str, object] | None = None,
        launch_binding: Mapping[str, object] | None = None,
        image_pin: Mapping[str, object] | None = None,
    ) -> None:
        """`definitions_expected` is the controller-owned pin ({"files": {name: sha256}}) used by
        attest_scan_run; without it that path fails closed. It is never taken from a runner.

        `launch_binding` (AUTH-042 P1, optional) is controller-owned launcher configuration with exactly the keys
        `expected_path`, `canary_path`, `canary_signature`, `expected_known_signatures` (exact int >= 1) and
        `definitions_created_at` (the pinned definitions record's timestamp). When set, the mapper receives the
        controller's `expected_path` (the record's is ignored) and the canary positive control, and both definitions
        snapshots must carry exactly `definitions_created_at`. The canary and count are supporting evidence only,
        not proof that every pinned definition loaded. Omitted means the earlier behaviour.

        `image_pin` (AUTH-042 P1) is the reviewed scanner image: exactly `image_id` (`sha256:<64 hex>`) and
        `binary_sha256` (non-empty dict {binary path: sha256}). Every signature requires the run record's
        `image_id` and `binary_sha256` to equal it (else `verdict_rejected` with `image_binding_mismatch`); without
        a pin nothing is signed. The result envelope carries `image_id`, `binaries_sha256` and `positive_control`
        (True only with a `launch_binding`)."""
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
        binding: MappingProxyType[str, object] | None = None
        if launch_binding is not None:
            if type(launch_binding) not in (dict, MappingProxyType) or set(launch_binding) != _LAUNCH_BINDING_KEYS:
                raise ScannerControllerError("invalid_argument")
            copied = dict(launch_binding)
            if (
                any(
                    type(copied[k]) is not str or not copied[k]
                    for k in ("expected_path", "canary_path", "canary_signature", "definitions_created_at")
                )
                or type(copied["expected_known_signatures"]) is not int
                or copied["expected_known_signatures"] < 1
            ):
                raise ScannerControllerError("invalid_argument")
            binding = MappingProxyType(copied)
        self._launch_binding = binding
        image: tuple[str, dict[str, str], str] | None = None
        if image_pin is not None:
            if type(image_pin) not in (dict, MappingProxyType) or set(image_pin) != {"image_id", "binary_sha256"}:
                raise ScannerControllerError("invalid_argument")
            image_id, binaries = image_pin["image_id"], image_pin["binary_sha256"]
            digest: str | None = None
            try:
                digest = binaries_digest(binaries)
            except ScanResultEnvelopeError:
                digest = None
            if not _matches(_IMAGE_ID, image_id) or digest is None:
                raise ScannerControllerError("invalid_argument")
            image = (image_id, dict(binaries), digest)
        self._image_pin = image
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

    def attest_scan_run(
        self,
        *,
        supervisor_epoch: int,
        grant: ScanGrant,
        scan_key: bytes,
        result_key: KeyEntry,
        source_reader: Callable[[], bytes],
        scan_run_runner: Callable[[str], ScanRunRecord],
        now_before: datetime,
        now_before_monotonic_ns: int,
        now_after: datetime,
        now_after_monotonic_ns: int,
    ) -> SignedScanResult:
        """Measure source bytes, supervise one scan run, map its raw facts with map_scan_run, sign only clean runs.

        Controller-owned: invocation binding, source size/sha256 (independently measured), scanner_id (grant
        registry), rules digest (grant), definitions pin (constructor) and clock (now_after). The runner is still
        trusted for run facts (exit code, output, argv, expected_path, before/after hashes, snapshots incl.
        created_at). The mapper pre-validates the definitions snapshots, but that the launcher mounts the measured
        directory read-only at scan_path remains a launcher contract. Signs only when the mapper result is clean
        AND its verdict binds the measured source hash, registry scanner_id and the grant rules digest.
        `result_key` (an exact keyring `KeyEntry` for the registry scanner, usable for signing at now_before and
        now_after, whose material differs from `scan_key`) signs the separate v3 result envelope the broker and
        authority bridge verify; the payload carries the entry's `key_id` and `environment`, and its expiry never
        exceeds the entry's `not_after`. Only `active` entries sign; `verify_only`, `revoked`, expired or ed25519
        entries are refused before the dispatch is burned. The controller does not check `result_key.environment`
        against any configured value; the verifier refuses an entry or envelope from another key environment with
        `environment_mismatch`.
        """

        def check(result: object, invocation_id: str, measured_bytes: int, measured_sha256: str) -> ScanVerdict:
            if type(result) is not ScanRunRecord:
                raise ScannerControllerError("runner_failed")
            token = result.invocation_id
            if type(token) is not str or not hmac.compare_digest(
                token.encode("utf-8", "surrogatepass"), invocation_id.encode("ascii")
            ):
                raise ScannerControllerError(
                    "verdict_rejected", scan_status="error", scan_reasons=("invocation_mismatch",)
                )
            pin = self._image_pin
            record_binaries = result.binary_sha256
            if (
                pin is None
                or type(result.image_id) is not str
                or not hmac.compare_digest(result.image_id.encode("utf-8", "surrogatepass"), pin[0].encode("ascii"))
                or type(record_binaries) is not dict
                or not all(type(k) is str and type(v) is str for k, v in record_binaries.items())
                or record_binaries != pin[1]
            ):
                raise ScannerControllerError(
                    "verdict_rejected", scan_status="error", scan_reasons=("image_binding_mismatch",)
                )
            binding = self._launch_binding
            positive_control: dict[str, object] = {}
            expected_path = result.expected_path
            if binding is not None:
                expected_path = binding["expected_path"]
                positive_control = {
                    "canary_path": binding["canary_path"],
                    "canary_signature": binding["canary_signature"],
                    "expected_known_signatures": binding["expected_known_signatures"],
                }
                for snap in (result.definitions_before, result.definitions_after):
                    if type(snap) is DefinitionsSnapshot and snap.created_at != binding["definitions_created_at"]:
                        raise ScannerControllerError(
                            "verdict_rejected", scan_status="error", scan_reasons=("definitions_created_at_unbound",)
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
                    expected_path=expected_path,
                    input_size=measured_bytes,
                    claimed_sha256=result.claimed_sha256,
                    sha256_before=result.sha256_before,
                    sha256_after=result.sha256_after,
                    definitions_before=result.definitions_before,
                    definitions_after=result.definitions_after,
                    definitions_expected=self._definitions_expected,
                    clock=now_after.timestamp,
                    **positive_control,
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
            return verdict

        return self._attest(
            supervisor_epoch=supervisor_epoch,
            grant=grant,
            scan_key=scan_key,
            result_key=result_key,
            source_reader=source_reader,
            scan_run_runner=scan_run_runner,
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
        result_key: KeyEntry,
        source_reader: Callable[[], bytes],
        scan_run_runner: Callable[[str], object],
        check: Callable[[object, str, int, str], ScanVerdict],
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
            if (
                type(result_key) is not KeyEntry
                or result_key.scanner_id != grant.registry.scanner_id
                or hmac.compare_digest(result_key.material, scan_key)
            ):
                raise ScannerControllerError("invalid_argument")
            if not callable(source_reader) or not callable(scan_run_runner):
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
            if not (result_key.usable_for_signing(_epoch_seconds(now_before))
                    and result_key.usable_for_signing(_epoch_seconds(now_after))):
                raise ScannerControllerError("invalid_argument")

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
                result = scan_run_runner(invocation_id)
            except Exception:
                runner_failed = True
            if runner_failed:
                raise ScannerControllerError("runner_failed")

            # 6. Strictly validate the runner result; fail closed on any anomaly.
            verdict = check(result, invocation_id, measured_bytes, measured_sha256)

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

            # 10. Sign the result envelope over controller-owned facts only. Its expiry never exceeds the grant's
            # scan expiry nor the verifier's bounded window after the post-scan clock sample.
            after_ts = _epoch_seconds(now_after)
            result_envelope: dict[str, object] | None = None
            try:
                result_envelope = sign_scan_result(
                    {
                        "schema": _RESULT_SCHEMA,
                        "dispatch_id": dispatch_id,
                        "source_sha256": measured_sha256,
                        "byte_count": measured_bytes,
                        "invocation_id": invocation_id,
                        "scanner_id": grant.registry.scanner_id,
                        "definitions_sha256": verdict.definitions_sha256,
                        "scan_args_sha256": verdict.scan_args_sha256,
                        "image_id": self._image_pin[0],
                        "binaries_sha256": self._image_pin[2],
                        "positive_control": self._launch_binding is not None,
                        "status": "clean",
                        "expires_at": min(expires_at_ts, after_ts + MAX_TTL_SECONDS, result_key.not_after),
                        "key_id": result_key.key_id,
                        "environment": result_key.environment,
                    },
                    result_key,
                    now=after_ts,
                )
            except ScanResultEnvelopeError:
                result_envelope = None
            if result_envelope is None:
                raise ScannerControllerError("verdict_rejected", scan_status="error", scan_reasons=("result_sign_failed",))

            # 11. Return immutable SignedScanResult.
            return SignedScanResult(
                dispatch_id=dispatch_id,
                invocation_id=invocation_id,
                scanner_id=grant.registry.scanner_id,
                rules_digest=grant.expected_rules_digest,
                measured_bytes=measured_bytes,
                measured_sha256=measured_sha256,
                envelope={"payload": payload, "signature": signature},
                attestation=attestation,
                result_envelope=result_envelope,
            )
