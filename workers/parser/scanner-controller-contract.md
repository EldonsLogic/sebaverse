# Trusted scanner controller attestation seam contract

1 December 2026 · DEV-010 AUTH-004/AUTH-013 ADR-014 · R039/R040/R041/R046 · RISK-F3-004. Threat: forged, partial, timed-out, skipped, unsupported, dirty, indeterminate, or rule-drifted scan verdicts producing a clean attestation, or unmeasured/mutated source bytes bypassing scan verification; current exposure authored synthetic bytes and fake supervised invocation callbacks only. Budget: one bounded stdlib controller module, independent tests (including end-to-end pure-stdlib composition with `DispatchProvisioner`, `ReleaseGate`, and `launcher_preflight`), and independent `pro` review, at most two correction cycles. No native scanner execution, OS process/IPC isolation, live DB/broker wiring, new dependencies, or spend (`U39` / `R040` HOLD preserved).

## Scope and ownership

- Module author owns only `workers/parser/scanner_controller.py`.
- Test author owns only `backend/tests/ingestion/test_scanner_controller.py`.
- Independent reviewer owns only `development/evidence/scanner-controller-review-2026-12-01.md`.
- Root owns this contract, `workers/parser/README.md`, evidence summary, and handover/continuity files.
- Preserve all existing frozen modules (`dispatch_deadline.py`, `digital_pdf.py`, `keyless_pdf.py`, `keyless_transport.py`, `launcher_preflight.py`, `sealed_source.py`, `process_guard.py`, `result_transport.py`, `release_gate.py`, `dispatch_provisioner.py`) unchanged.

## Exact API and invariants (`workers/parser/scanner_controller.py`)

### Error type and reason codes

`ScannerControllerError(ValueError)` with `.code: str` from a fixed, content-free set (`REASON_CODES`):
- `"invalid_argument"` (non-exact types, invalid IDs/digests, invalid key length, non-callable runner/reader)
- `"epoch_mismatch"` (wrong supervisor epoch)
- `"duplicate_dispatch"` (dispatch ID already processed by this controller; one-time per dispatch)
- `"source_measurement_mismatch"` (independently measured byte count or SHA-256 differs from grant `expected` or `source_identity`, or exceeds `MAX_BYTES` / is empty, or reader raises)
- `"deadline_denied"` (strict `DispatchDeadline.remaining_ns` failed, expired, or controller-wide clock rolled back)
- `"runner_failed"` (supervised scan runner callback raised or returned non-`ScannerVerdict`)
- `"verdict_rejected"` (verdict is not strictly clean, incomplete, timed out, skipped, unsupported, native error, wrong invocation ID, wrong scanner ID, unpinned rules digest, or `bytes_scanned != measured_byte_count`)

Never include raw source bytes, scan keys, rules digests, scope strings, or raw exception messages in `ScannerControllerError`. Raise outside `except` blocks (or `from None`) so `__cause__` and `__context__` remain `None`.

### Frozen value types

1. `ScanGrant(frozen=True, slots=True)`:
   - `supervisor_epoch: int` (exact `int >= 1`)
   - `expected: Mapping[str, object]` (snapshotted via `_snapshot_expected` and stored as immutable `MappingProxyType`)
   - `source_identity: SourceIdentity` (exact `SourceIdentity`; must match `expected["byte_count"]` and `expected["source_sha256"]`)
   - `registry: RegistryBinding` (exact `RegistryBinding`; `registry.parser_id` must match `expected["parser_id"]`)
   - `expected_rules_digest: str` (exact `_SHA256`)
   - `deadline: DispatchDeadline` (exact `DispatchDeadline`)
   - `job_expires_at: datetime` (exact UTC `datetime`, `fold == 0`)
   - `scan_expires_at: datetime` (exact UTC `datetime`, `fold == 0`, whole-second UTC timestamp so integer `expires_at` matches `launcher_preflight` exactly: `scan_expires_at.microsecond == 0`)
   - Convenience property `dispatch_id -> str` returning `self.expected["dispatch_id"]`.
2. `ScannerVerdict(frozen=True, slots=True)`:
   - `invocation_id: str` (non-empty exact ASCII printable non-whitespace `str`, <= 128)
   - `scanner_id: str` (exact `_SCANNER_ID`)
   - `rules_digest: str` (exact `_SHA256`)
   - `status: str` (non-empty exact ASCII `str`, <= 32)
   - `bytes_scanned: int` (exact `int >= 0`)
   - `complete: bool` (exact `bool`)
   - `timed_out: bool` (exact `bool`)
   - `skipped: bool` (exact `bool`)
   - `unsupported: bool` (exact `bool`)
   - `native_error: bool` (exact `bool`)
3. `SignedScanResult(frozen=True, slots=True)`:
   - `dispatch_id: str`
   - `invocation_id: str`
   - `scanner_id: str`
   - `rules_digest: str`
   - `measured_bytes: int`
   - `measured_sha256: str`
   - `envelope: Mapping[str, object]` (fresh dict `{"payload": dict, "signature": hex_hmac_sha256}` compatible with `workers.parser.digital_pdf._verify` and `workers.parser.launcher_preflight.prepare_request`; note: `SignedScanResult.as_envelope_dict()` returns a fresh deep copy `dict` so callers cannot mutate the frozen result's envelope)
   - `attestation: ScanAttestation` (ready for `ReleaseGate.record_clean_scan(...)`)

### Coordinator: `ScannerController`

Constructed as `ScannerController(*, supervisor_epoch: int)`:
- `supervisor_epoch`: exact `int >= 1`.
- Non-reentrant `threading.Lock` protecting consumed `dispatch_id`s and controller-wide monotonic clock watermarks (`_last_wall`, `_last_monotonic_ns`).

Method:
`attest_scan(*, supervisor_epoch: int, grant: ScanGrant, scan_key: bytes, source_reader: Callable[[], bytes], scan_runner: Callable[[str], ScannerVerdict], now_before: datetime, now_before_monotonic_ns: int, now_after: datetime, now_after_monotonic_ns: int) -> SignedScanResult`

Exact fail-closed sequence (under `self._lock`):
1. Validate exact `supervisor_epoch` (`"epoch_mismatch"`), `type(grant) is ScanGrant`, `grant.supervisor_epoch == supervisor_epoch` (`"epoch_mismatch"`), `type(scan_key) is bytes and 32 <= len(scan_key) <= 4096` (`"invalid_argument"`), `callable(source_reader)` and `callable(scan_runner)` (`"invalid_argument"`).
2. Validate `now_before`, `now_before_monotonic_ns`, `now_after`, `now_after_monotonic_ns` (exact UTC datetimes, valid monotonic ints, `now_after >= now_before`, `now_after_monotonic_ns >= now_before_monotonic_ns`, and non-regression against controller `_last_wall`/`_last_monotonic_ns`). Check `grant.deadline.remaining_ns(stage="parser", now=now_before, now_monotonic_ns=now_before_monotonic_ns, job_expires_at=grant.job_expires_at, scan_expires_at=grant.scan_expires_at)` BEFORE consuming or running anything; on failure raise `"deadline_denied"` without mutating clock watermarks.
3. Check `grant.dispatch_id` not already consumed (`"duplicate_dispatch"`). **Immediately mark `grant.dispatch_id` consumed** so a failed measurement, failed runner, rejected verdict, or post-scan expiry can NEVER be retried under the same dispatch ID!
4. Independently measure source bytes by calling `source_reader()` once (any exception -> `"source_measurement_mismatch"`). Require `type(raw) is bytes`, `1 <= len(raw) <= MAX_BYTES`, `len(raw) == grant.expected["byte_count"] == grant.source_identity.byte_count`, and `hmac.compare_digest(hashlib.sha256(raw).hexdigest(), grant.expected["source_sha256"])` and `== grant.source_identity.sha256` (`"source_measurement_mismatch"`).
5. Generate a fresh opaque per-invocation token `invocation_id = secrets.token_hex(16)` and invoke `scan_runner(invocation_id)` once. Any exception or non-exact `ScannerVerdict` return raises `"runner_failed"`.
6. Strictly validate `verdict`:
   - `hmac.compare_digest(verdict.invocation_id, invocation_id)`
   - `verdict.scanner_id == grant.registry.scanner_id`
   - `hmac.compare_digest(verdict.rules_digest, grant.expected_rules_digest)`
   - `verdict.status == "clean"`
   - `verdict.complete is True`
   - `verdict.timed_out is False`
   - `verdict.skipped is False`
   - `verdict.unsupported is False`
   - `verdict.native_error is False`
   - `verdict.bytes_scanned == len(raw)`
   Any violation raises `"verdict_rejected"` and emits NO signature and NO `ScanAttestation`.
7. Re-check deadline at `now_after` / `now_after_monotonic_ns`: `grant.deadline.remaining_ns(stage="parser", now=now_after, now_monotonic_ns=now_after_monotonic_ns, job_expires_at=grant.job_expires_at, scan_expires_at=grant.scan_expires_at)` AND advance controller `_last_wall`/`_last_monotonic_ns` to `now_after`/`now_after_monotonic_ns`. On failure raise `"deadline_denied"` without signing.
8. Construct the exact scan payload:
   `payload = {**dict(grant.expected), "scanner_id": grant.registry.scanner_id, "status": "clean", "expires_at": int((grant.scan_expires_at - _EPOCH).total_seconds())}`
   Sign using `hmac.new(scan_key, canonical(payload), hashlib.sha256).hexdigest()` (exact same canonicalization and HMAC-SHA256 verified by `modules.ingestion.contracts.verify_manifest` and `workers.parser.launcher_preflight.prepare_request`).
9. Construct `ScanAttestation(dispatch_id=grant.dispatch_id, scanner_id=grant.registry.scanner_id, expected=dict(grant.expected), source_identity=grant.source_identity, scan_expires_at=grant.scan_expires_at, status="clean")`.
10. Return `SignedScanResult(...)`.

Read-only helper:
- `is_dispatch_consumed(dispatch_id: str) -> bool`

## Explicit non-claims

- This module models and tests the trusted scanner-controller attestation boundary outside any native scanner process.
- It depends on a future qualified scanner for actual malware detection and cannot establish that a compromised scanner told the truth.
- It executes NO real scanner binary, installs NO definitions, performs NO OS isolation or IPC, is NOT wired into the live broker or HTTP routes, and does NOT advance F3 or clear `R040`, `R039`, `RISK-F3-004`, or `RISK-F3-005`.
