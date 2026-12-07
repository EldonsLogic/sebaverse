# Trusted scanner controller attestation seam contract

1 December 2026 · DEV-010 AUTH-004/AUTH-013 ADR-014 · R039/R040/R041/R046 · RISK-F3-004. Threat: forged, partial, timed-out, skipped, unsupported, dirty, indeterminate, or rule-drifted scan verdicts producing a clean attestation, or unmeasured/mutated source bytes bypassing scan verification; current exposure authored synthetic bytes and fake supervised invocation callbacks only. Budget: one bounded stdlib controller module, independent tests (including end-to-end pure-stdlib composition with `DispatchProvisioner`, `ReleaseGate`, and `launcher_preflight`), and independent `pro` review, at most two correction cycles. No native scanner execution, OS process/IPC isolation, live DB/broker wiring, new dependencies, or spend (`U39` / `R040` HOLD preserved).

> **Amendment, 7 December 2026 (DEV-010).** The runner-asserted `ScannerVerdict` type and `attest_scan(... scan_runner ...)` were removed. The only signing method is `attest_scan_run`: the runner returns a raw `ScanRunRecord` and the controller derives the verdict itself with `workers.parser.scan_result_mapper.map_scan_run`. Sections below are amended to match; the 1 December text is superseded where it differs. Evidence: `development/evidence/launcher-binding-proposal-2026-12-07/README.md`.

> **Amendment, 7 December 2026 (DEV-010 P3, AUTH-042).** `attest_scan_run` takes a required `result_key` (exact `bytes`, 32–4096, not equal to `scan_key`; otherwise `invalid_argument` before the dispatch is burned). On success `SignedScanResult` also carries `result_envelope` (frozen; `as_result_envelope_dict()` returns a fresh copy), signed by `workers/parser/scan_result_envelope.sign_scan_result` over exactly `schema` (`sebaverse.scan-result.v1`), `dispatch_id`, the controller-measured `source_sha256` and `byte_count`, the controller's `invocation_id`, the registry `scanner_id`, the mapped verdict's `definitions_sha256` (equal to `expected_rules_digest`) and `scan_args_sha256`, `status` `clean` and `expires_at` = min(grant scan expiry, `now_after` + 120 s). A signing failure is `verdict_rejected` (`scan_reasons=("result_sign_failed",)`). `REASON_CODES` and the step 8 launcher scan envelope are unchanged. The broker (`service._process`, scanner protocol `scan(data, binding)`) and `SyntheticAuthorityBridge.record_clean_scan` accept a clean scan only as this envelope, verified with the server-owned `service.SCAN_RESULT_KEYS` (read-only `MappingProxyType`, empty by default; a plain dict or a key outside 32–4096 exact bytes refuses) against broker state and the `RUNTIME_ASSETS` row; the bridge also spends each `invocation_id` once before calling the gate and refuses a `scan_expires_at` later than the signed `expires_at`. A raw `ScanVerdict` or dict is refused. Trust left: the result key is in-process and its provisioning is not built; the runner is still trusted for run facts.

> **Amendment, 7 December 2026 (DEV-010 P1, AUTH-042; prepared, not executed).** `ScannerController(..., launch_binding=None)` accepts optional controller-owned launcher configuration with exactly the keys `expected_path`, `canary_path`, `canary_signature`, `expected_known_signatures` (exact `int >= 1`) and `definitions_created_at` (non-empty strings otherwise); anything else is `invalid_argument`. When set, step 6 passes the controller's `expected_path` (the record's is ignored) and the canary positive control to `map_scan_run`, and refuses (`verdict_rejected`, `scan_reasons=("definitions_created_at_unbound",)`) a measured snapshot whose `created_at` differs from the pinned record. `ScanRunRecord` gains optional receipt fields `image_id`, `binary_sha256`, `docker_argv` (default `None`, not checked, not part of `scan_args_sha256`). New mapper reasons (fixed vocabulary, always with `definitions_identity_unknown` except the count): `canary_config_invalid`, `canary_not_in_argv`, `canary_path_conflict`, `canary_not_reported`, `canary_signature_mismatch`, `known_signatures_mismatch`, `infected_files_below_canary`, and `scanned_files_mismatch` (incomplete). `REASON_CODES` unchanged. The bound launcher and `make_scan_run_runner` live in `tools/proofs/scanner_a3.py`; launcher errors surface here as `runner_failed`. **The canary and `Known viruses` count are supporting evidence only: they show the loaded database held that one signature and reported that total, not that every pinned definition loaded.** Still assumed: Docker daemon, host kernel and controller process trusted; clamscan honest (R040 qualification still required); definitions rights unresolved; no OS isolation qualified (RISK-F3-004); nothing executed.

> **Amendment, 7 December 2026 (DEV-010 P1 review corrections, AUTH-042; prepared, not executed).** (1) The canary file line must read exactly `<canary_signature> FOUND` or `<canary_signature>.UNOFFICIAL FOUND`; clamscan 1.4.7 prints the fixed `.UNOFFICIAL` suffix for authored databases (A3 run 47572788335). Any other suffix is `canary_signature_mismatch`. (Supersedes the earlier "not checked" wording for `image_id`/`binary_sha256` only: they are now compared with the pin. They remain runner-asserted receipts: the controller checks only equality with its pin, so they show the run claimed the reviewed image, not which image actually ran.) (2) `ScannerController(..., image_pin=None)` takes exactly `image_id` (`sha256:<64 hex>`) and `binary_sha256` (non-empty dict {path: sha256}); otherwise `invalid_argument`. Without a pin nothing is signed. Every signature requires the record's `image_id` and `binary_sha256` to equal the pin; otherwise `verdict_rejected` with `scan_reasons=("image_binding_mismatch",)`. The result envelope is now `sebaverse.scan-result.v2`, adding `image_id`, `binaries_sha256` (`scan_result_envelope.binaries_digest`: sha256 of canonical JSON, keys sorted) and `positive_control` (exact bool, True only with a `launch_binding`). `service.verified_scan_result` and the bridge take all three from the `RUNTIME_ASSETS` scanner row; a row without them, or with malformed values, fails closed. v1 envelopes are refused. The launcher also refuses an image whose resolved ID differs from its pinned ID (`image_id_not_pinned`). (3) The scan is streamed through an injected `popen` executor, reading each pipe up to cap+1 bytes. Reaching cap+1 kills the client and records `output_truncated`. Neither executor has a default, and `verify_binaries` falls back to `subprocess.run` only when the runner is `None`, never when it is falsy. **Runner output is trusted:** exit code, stdout and stderr are what the docker CLI and daemon report; they are bounded but not independently verified. **A swap-and-restore of the definitions copy by the controller user between the two measurements is not detected.**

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
- `"runner_failed"` (supervised run callback raised or returned a non-exact `ScanRunRecord`)
- `"verdict_rejected"` (wrong invocation ID; mapper result not clean; mapper raised (`scan_reasons=("mapper_failed",)`); or the mapped verdict does not bind the registry scanner ID, measured source SHA-256 and grant rules digest (`scan_reasons=("verdict_binding_mismatch",)`)). The error carries `scan_status` and `scan_reasons` from the mapper's fixed vocabulary, never scanner text.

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
2. `ScanRunRecord(frozen=True, slots=True)`: raw, untrusted run facts (`invocation_id`, `exit_code`, `stdout`, `stderr`, `timed_out`, `argv`, `expected_path`, `input_size`, `sha256_before`, `sha256_after`, `claimed_sha256`, `definitions_before`, `definitions_after`). Fields are unvalidated on construction; `map_scan_run` fails closed on anything malformed. `definitions_before/after` must be sealed `DefinitionsSnapshot`s from `measure_definitions`. `input_size` is ignored (the controller's measured size is used). The runner is still trusted for every other fact it reports.
3. `SignedScanResult(frozen=True, slots=True)`:
   - `dispatch_id: str`
   - `invocation_id: str`
   - `scanner_id: str`
   - `rules_digest: str`
   - `measured_bytes: int`
   - `measured_sha256: str`
   - `envelope: Mapping[str, object]` (fresh dict `{"payload": dict, "signature": hex_hmac_sha256}` compatible with `workers.parser.digital_pdf._verify` and `workers.parser.launcher_preflight.prepare_request`; note: `SignedScanResult.as_envelope_dict()` returns a fresh deep copy `dict` so callers cannot mutate the frozen result's envelope)
   - `attestation: ScanAttestation` (ready for `ReleaseGate.record_clean_scan(...)`)
   - `result_envelope: Mapping[str, object]` (frozen `{"payload", "signature"}` signed with `result_key` by `workers.parser.scan_result_envelope.sign_scan_result`; `as_result_envelope_dict()` returns a fresh copy for the broker and authority bridge)

### Coordinator: `ScannerController`

Constructed as `ScannerController(*, supervisor_epoch: int, definitions_expected: Mapping | None = None)`:
- `supervisor_epoch`: exact `int >= 1`.
- `definitions_expected`: the pinned definitions file set the mapper compares measured snapshots against; `None` means no clean verdict can be produced.
- Non-reentrant `threading.Lock` protecting consumed `dispatch_id`s and controller-wide monotonic clock watermarks (`_last_wall`, `_last_monotonic_ns`).

Method:
`attest_scan_run(*, supervisor_epoch: int, grant: ScanGrant, scan_key: bytes, result_key: bytes, source_reader: Callable[[], bytes], scan_run_runner: Callable[[str], ScanRunRecord], now_before: datetime, now_before_monotonic_ns: int, now_after: datetime, now_after_monotonic_ns: int) -> SignedScanResult`

Exact fail-closed sequence (under `self._lock`):
1. Validate exact `supervisor_epoch` (`"epoch_mismatch"`), `type(grant) is ScanGrant`, `grant.supervisor_epoch == supervisor_epoch` (`"epoch_mismatch"`), `type(scan_key) is bytes and 32 <= len(scan_key) <= 4096` (`"invalid_argument"`), `type(result_key) is bytes and 32 <= len(result_key) <= 4096` and `result_key != scan_key` (constant-time compare; `"invalid_argument"`, before the dispatch is burned), `callable(source_reader)` and `callable(scan_run_runner)` (`"invalid_argument"`).
2. Validate `now_before`, `now_before_monotonic_ns`, `now_after`, `now_after_monotonic_ns` (exact UTC datetimes, valid monotonic ints, `now_after >= now_before`, `now_after_monotonic_ns >= now_before_monotonic_ns`, and non-regression against controller `_last_wall`/`_last_monotonic_ns`). Check `grant.deadline.remaining_ns(stage="parser", now=now_before, now_monotonic_ns=now_before_monotonic_ns, job_expires_at=grant.job_expires_at, scan_expires_at=grant.scan_expires_at)` BEFORE consuming or running anything; on failure raise `"deadline_denied"` without mutating clock watermarks.
3. Check `grant.dispatch_id` not already consumed (`"duplicate_dispatch"`). **Immediately mark `grant.dispatch_id` consumed** so a failed measurement, failed runner, rejected verdict, or post-scan expiry can NEVER be retried under the same dispatch ID!
4. Independently measure source bytes by calling `source_reader()` once (any exception -> `"source_measurement_mismatch"`). Require `type(raw) is bytes`, `1 <= len(raw) <= MAX_BYTES`, `len(raw) == grant.expected["byte_count"] == grant.source_identity.byte_count`, and `hmac.compare_digest(hashlib.sha256(raw).hexdigest(), grant.expected["source_sha256"])` and `== grant.source_identity.sha256` (`"source_measurement_mismatch"`).
5. Generate a fresh opaque per-invocation token `invocation_id = secrets.token_hex(16)` and invoke `scan_run_runner(invocation_id)` once. Any exception or non-exact `ScanRunRecord` return raises `"runner_failed"`.
6. Require `type(record.invocation_id) is str` and `hmac.compare_digest` with the token (`invocation_mismatch`). Call `map_scan_run` with the record's run facts plus controller-owned values (registry `scanner_id`, measured size, pinned `definitions_expected`, controller clock). Mapper exception -> `mapper_failed`; non-clean result -> its status and reasons; a clean verdict whose `scanner_id`, `source_sha256` or `definitions_sha256` differs from the registry, measured hash or `grant.expected_rules_digest` -> `verdict_binding_mismatch`. Any of these raises `"verdict_rejected"` and emits NO signature and NO `ScanAttestation`.
7. Re-check deadline at `now_after` / `now_after_monotonic_ns`: `grant.deadline.remaining_ns(stage="parser", now=now_after, now_monotonic_ns=now_after_monotonic_ns, job_expires_at=grant.job_expires_at, scan_expires_at=grant.scan_expires_at)` AND advance controller `_last_wall`/`_last_monotonic_ns` to `now_after`/`now_after_monotonic_ns`. On failure raise `"deadline_denied"` without signing.
8. Construct the exact scan payload:
   `payload = {**dict(grant.expected), "scanner_id": grant.registry.scanner_id, "status": "clean", "expires_at": int((grant.scan_expires_at - _EPOCH).total_seconds())}`
   Sign using `hmac.new(scan_key, canonical(payload), hashlib.sha256).hexdigest()` (exact same canonicalization and HMAC-SHA256 verified by `modules.ingestion.contracts.verify_manifest` and `workers.parser.launcher_preflight.prepare_request`).
9. Construct `ScanAttestation(dispatch_id=grant.dispatch_id, scanner_id=grant.registry.scanner_id, expected=dict(grant.expected), source_identity=grant.source_identity, scan_expires_at=grant.scan_expires_at, status="clean")`.
10. Sign the result envelope with `result_key` over exactly `schema` (`"sebaverse.scan-result.v1"`), `dispatch_id`, the measured `source_sha256` and `byte_count`, `invocation_id`, the registry `scanner_id`, the mapped verdict's `definitions_sha256` and `scan_args_sha256`, `status="clean"` and `expires_at = min(scan expiry, int(now_after) + 120)`. A signing failure raises `"verdict_rejected"` (`scan_reasons=("result_sign_failed",)`).
11. Return `SignedScanResult(...)` including `result_envelope`.

Read-only helper:
- `is_dispatch_consumed(dispatch_id: str) -> bool`

## Explicit non-claims

- This module models and tests the trusted scanner-controller attestation boundary outside any native scanner process.
- It depends on a future qualified scanner for actual malware detection and cannot establish that a compromised scanner told the truth.
- It executes NO real scanner binary, installs NO definitions, performs NO OS isolation or IPC, is NOT wired into the live broker or HTTP routes, and does NOT advance F3 or clear `R040`, `R039`, `RISK-F3-004`, or `RISK-F3-005`.
