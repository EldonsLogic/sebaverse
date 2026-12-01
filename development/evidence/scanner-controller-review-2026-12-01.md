# Independent security and code review of scanner controller seam

1 December 2026 · Task: `DEV-010` · Requirements: `R039`, `R040`, `R041`, `R046` · Risk: `RISK-F3-004` · Role: Independent Security & Code Reviewer (subagent).

**Verdict:** `ACCEPTED_FOR_BOUNDED_SCANNER_CONTROLLER_SEAM_ONLY`

## Reviewed files and SHA-256 hashes

Active branch: `agent/scanner-controller-2026-12-01`. Verified via `git status --short` and `git diff --stat` that none of the existing frozen modules (`dispatch_deadline.py`, `digital_pdf.py`, `keyless_pdf.py`, `keyless_transport.py`, `launcher_preflight.py`, `sealed_source.py`, `process_guard.py`, `result_transport.py`, `release_gate.py`, `dispatch_provisioner.py`) were modified.

| File | SHA-256 |
| --- | --- |
| [`workers/parser/scanner_controller.py`](../../workers/parser/scanner_controller.py) | `066c95cab53990abc4d9ca0b740a96ea0b6dcbdc471d8d1483b14ae5dda407b9` |
| [`backend/tests/ingestion/test_scanner_controller.py`](../../backend/tests/ingestion/test_scanner_controller.py) | `c369b5a43fa141720ae810f4764a4deb315c383d8686c81e093d7ca8588cf121` |
| [`workers/parser/scanner-controller-contract.md`](../../workers/parser/scanner-controller-contract.md) | `82d43fde7059dee8f18078776d4367342823b17b8eee8f4539d3fad147410413` |

## Verification runs

- `PYTHONPATH=.:backend backend/.venv/bin/pytest -v backend/tests/ingestion/test_scanner_controller.py` -> exit code `0`, `48 passed in 0.06s` (CPython 3.12.13 on macOS `darwin`, pytest 9.2.0).
- `make test-ingestion` -> exit code `0`, `680 passed, 14 skipped in 4.71s` (the 14 skipped tests are the existing Darwin skips for Linux-only `sealed_source` behavior).
- `git diff --check` -> exit code `0` (clean).
- Standalone adversarial security & boundary probes via `PYTHONPATH=.:backend backend/.venv/bin/python -` -> exit code `0` (`ALL_SCANNER_CONTROLLER_PROBES_OK` and `ALL_BOUNDARY_AND_COMPAT_PROBES_OK`), independently confirming:
  - `_ASCII_TOKEN_128` with `fullmatch` rejects trailing newlines and internal whitespace; `ScannerVerdict` rejects whitespace-only and control-character statuses, while `attest_scan` rejects surrounding-whitespace statuses (`" clean"`, `"clean "`) with `verdict_rejected`.
  - Out-of-range `now_before_monotonic_ns` (`-1`, `2**63`), `now_before < issued_at`, and `scan_expires_at > deadline.expires_at` fail closed with `ScannerControllerError("deadline_denied")`, preserve `__cause__ is None` and `__context__ is None` (zero `DispatchDeadlineError` leakage in tracebacks), and leave `_last_wall`, `_last_monotonic_ns`, and `_consumed_dispatches` unmutated.
  - Exceptions raised by `source_reader()` fail closed with `source_measurement_mismatch`, preserve `__cause__ is None` and `__context__ is None`, leak zero secret substrings in formatted tracebacks, and keep `dispatch_id` permanently burned.
  - Minimum 1-byte source, zero-duration (`now_before == now_after`), and maximum 4096-byte `scan_key` succeed; post-scan `now_after == job_expires_at` (when `job_expires_at < scan_expires_at`) consumes `dispatch_id` and denies with `deadline_denied`.
  - Emitted `SignedScanResult.envelope` is `MappingProxyType` with a `MappingProxyType` payload, and `as_envelope_dict()` verifies cleanly under `modules.ingestion.contracts.verify_manifest`, `workers.parser.digital_pdf._verify`, and `workers.parser.digital_pdf.run_job` (advancing past all job/scan signature and source checks to `RuntimeUnavailable("runtime_unavailable")` when `document_factory=None`).
  - `is_dispatch_consumed` rejects invalid IDs with `ScannerControllerError("invalid_argument")`.

## Adversarial audit summary

### Blocking findings

None.

### Verified invariants

1. **Fail-closed 10-step order and burn-before-use:** Under a single non-reentrant `threading.Lock`, `ScannerController.attest_scan` validates epoch, grant, key, callbacks, clock pair, and pre-scan deadline before touching state, then checks `grant.dispatch_id` and records it in `_consumed_dispatches` (step 3) **before** invoking `source_reader()` (step 4) or `scan_runner(invocation_id)` (step 5). Any failure in source measurement, runner execution, verdict validation, or post-scan deadline leaves `grant.dispatch_id` permanently consumed and blocks all subsequent retries with `duplicate_dispatch` without calling `source_reader` or `scan_runner`.
2. **Independent source measurement:** Step 4 rejects `source_reader()` exceptions, non-exact `bytes` returns (`bytearray`, `memoryview`, `bytes` subclasses, `None`, `str`), empty or `> MAX_BYTES` buffers, length mismatches, and constant-time (`hmac.compare_digest`) SHA-256 mismatches against `grant.expected` or `grant.source_identity`, raising `source_measurement_mismatch` before `scan_runner` is ever invoked.
3. **Strict verdict validation:** Step 5 generates a fresh 128-bit `secrets.token_hex(16)` `invocation_id`; any callback exception or non-exact `ScannerVerdict` raises `runner_failed`. Step 6 requires constant-time `invocation_id` match, exact `grant.registry.scanner_id`, constant-time `grant.expected_rules_digest` match, `status == "clean"`, `complete is True`, `timed_out is False`, `skipped is False`, `unsupported is False`, `native_error is False`, and `bytes_scanned == measured_bytes`. All partial, timed-out, skipped, unsupported, dirty, indeterminate, native-error, replayed-invocation, wrong-scanner, drifted-rules, and count-mismatched verdicts raise `verdict_rejected` with zero HMAC signature and zero `ScanAttestation`.
4. **Envelope compatibility and immutability:** `ScanGrant.scan_expires_at` requires `microsecond == 0`, ensuring lossless POSIX timestamp round-tripping in the `"expires_at"` field. Step 8 signs `canonical(payload)` with `hmac.new(scan_key, ..., hashlib.sha256).hexdigest()`, matching `modules.ingestion.contracts.verify_manifest`, `workers.parser.digital_pdf._verify`, and `workers.parser.launcher_preflight.prepare_request`, and step 9 constructs a `ScanAttestation` accepted by `ReleaseGate.record_clean_scan`. `SignedScanResult.envelope` is stored as nested `MappingProxyType`, while `as_envelope_dict()` returns a fresh mutable `dict` copy.
5. **Clock monotonicity and strict pre/post deadlines:** Both `now_before`/`now_before_monotonic_ns` (step 2) and `now_after`/`now_after_monotonic_ns` (step 7) enforce `DispatchDeadline.remaining_ns(stage="parser", ..., job_expires_at=grant.job_expires_at, scan_expires_at=grant.scan_expires_at)`, alongside `now_after >= now_before`, `now_after_monotonic_ns >= now_before_monotonic_ns`, and controller-wide non-regression against `_last_wall`/`_last_monotonic_ns`. Pre-scan denials leave `_last_wall` and `_last_monotonic_ns` untouched; post-scan denials refuse signing and leave clock watermarks unadvanced while keeping `dispatch_id` consumed.
6. **Exception privacy and exact types:** `ScannerControllerError(ValueError)` allows only the seven fixed `REASON_CODES` strings and is raised outside `except` blocks so `__cause__` and `__context__` remain `None`, with no source bytes, scan keys, rules digests, scope strings, or wrapped exception messages exposed. Exact `type(...) is ...` checks reject `bool` for `int` and subclasses of `int`, `str`, `bytes`, `datetime`, `DispatchDeadline`, `SourceIdentity`, `RegistryBinding`, `ScanGrant`, and `ScannerVerdict`.
7. **`U36`, `U39`, and `R040` HOLD compliance:** Pure Python standard library plus existing internal `modules.ingestion.contracts` and `workers.parser` primitives only; zero new dependencies, zero spend, zero real scanner execution, and zero private external design references.

### Non-blocking observations

1. **Direct `SignedScanResult` construction vs `attest_scan` output:** `_freeze_envelope` copies `payload` items without checking scalar value types (`str`/`int`) or deep-copying nested mutable containers, `SignedScanResult.as_envelope_dict()` uses a shallow `dict(payload)`, and `SignedScanResult.__post_init__` validates field formats individually without cross-checking `dispatch_id`/`scanner_id`/`measured_bytes`/`measured_sha256` against `envelope["payload"]` or `attestation` (consistent with `ScanAttestation` in `release_gate.py`). For every `SignedScanResult` emitted by `ScannerController.attest_scan`, `payload` holds only immutable `str`/`int` scalars and all fields are cross-bound, and downstream verifiers (`verify_manifest`, `_verify`, `prepare_request`) reject non-scalar or mismatched payloads.
2. **Synchronous callbacks under non-reentrant lock and step-7 watermark timing:** Per the contract, `self._lock` is held across `source_reader()` and `scan_runner()` (so callbacks must not re-enter `ScannerController` on the same thread), and `_last_wall`/`_last_monotonic_ns` advance only in step 7 on post-scan deadline success (so failures in steps 4–7 permanently burn `grant.dispatch_id` without advancing controller clock watermarks for other dispatches).
3. **Unbounded in-memory consumed dispatch set:** `ScannerController._consumed_dispatches` grows monotonically in process memory to preserve one-time `duplicate_dispatch` rejection; live integration will require durable persistence and retention bounds.

## Explicit non-claims

- This review covers only the bounded pure-stdlib coordination model in [`workers/parser/scanner_controller.py`](../../workers/parser/scanner_controller.py), its contract [`workers/parser/scanner-controller-contract.md`](../../workers/parser/scanner-controller-contract.md), and its synthetic unit/composition tests in [`backend/tests/ingestion/test_scanner_controller.py`](../../backend/tests/ingestion/test_scanner_controller.py).
- It depends on a future qualified scanner for actual malware detection and cannot establish that a compromised scanner or malicious in-process callback told the truth.
- It executes **no** real scanner binary, installs **no** definitions, performs **no** OS process/IPC isolation or descriptor passing, is **not** wired into live broker or HTTP routes, and does **not** advance phase `F3` or close `R040`, `R039`, `RISK-F3-004`, or `RISK-F3-005`.
