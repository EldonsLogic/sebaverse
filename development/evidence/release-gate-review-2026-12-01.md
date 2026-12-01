# Independent security and code review of release gate seam

1 December 2026 · Task: `DEV-010` · Requirements: `R039`, `R040`, `R041`, `R046` · Risk: `RISK-F3-004` · Role: Independent Security & Code Reviewer (subagent).

**Verdict:** `ACCEPTED_FOR_BOUNDED_RELEASE_GATE_SEAM_ONLY`

## Reviewed files and SHA-256 hashes

Base Git tree: `0bc32ce` (`agent/release-gate-2026-12-01`). Verified via `git status --short` and `git diff` that none of the existing frozen modules (`dispatch_deadline.py`, `digital_pdf.py`, `keyless_pdf.py`, `keyless_transport.py`, `launcher_preflight.py`, `sealed_source.py`, `process_guard.py`, `result_transport.py`) were modified.

| File | SHA-256 |
| --- | --- |
| [`workers/parser/release_gate.py`](../../workers/parser/release_gate.py) | `2680a98e9f31687b27d1c5174eebe036b74c2a32ca0257b5e9b011aee2343bf9` |
| [`backend/tests/ingestion/test_release_gate.py`](../../backend/tests/ingestion/test_release_gate.py) | `31c319b0bd24765cdce6e68d0dfa199ab91a6d26253ccf38dd7c4747ba90c44c` |
| [`workers/parser/release-gate-contract.md`](../../workers/parser/release-gate-contract.md) | `ab7e371ed4197a38da58d95201526533cef90064c320e894c557e4147f32307d` |

## Verification runs

- `PYTHONPATH=.:backend backend/.venv/bin/pytest -v backend/tests/ingestion/test_release_gate.py` -> exit code `0`, `68 passed in 0.14s` (CPython 3.12.13 on macOS `darwin`, pytest 9.2.0).
- Independent adversarial probe via `PYTHONPATH=.:backend backend/.venv/bin/python -` -> exit code `0` (`ALL_PROBES_OK`), confirming:
  - `ReleaseGateError` raised from `authority_denied`, `transfer_failed`, `deadline_denied`, and `reconciliation_required` has both `__cause__ is None` and `__context__ is None`, with zero sentinel leakage in `traceback.format_exception`.
  - Non-ASCII and lone-surrogate `scope_digest` values in `invalidate()` fail closed (zero matches, no `TypeError` from `hmac.compare_digest`).
  - Failed deadline/clock checks (expired timestamp, negative `now_monotonic_ns`, or `2**63` out-of-range `now_monotonic_ns`) do not advance `_last_wall` or `_last_monotonic_ns`.

## Adversarial audit summary

### Blocking findings

None.

### Verified invariants

1. **Lock discipline and immutability:** `ReleaseGate` uses one non-reentrant `threading.Lock()` across all mutating and read-only operations (`register_dispatch`, `record_clean_scan`, `release_stage`, `invalidate`, `confirm_teardown`, `reconcile`, `is_reconciliation_required`, `has_pending_teardown`, `is_invalidated`). No mutable internal state escapes: `SourceIdentity`, `ScanAttestation`, and `ReleaseReceipt` are `@dataclass(frozen=True, slots=True)`; `expected` dictionaries are snapshotted via `_snapshot_expected` into fresh dicts and exposed only through `MappingProxyType`; `invalidate` and `reconcile` return `tuple[str, ...]`.
2. **One-use claim burn order:** In `release_stage`, `record.claimed_stages.add(stage)` executes inside `self._lock` before `transfer()` is invoked. Any `transfer()` outcome other than exact `True` (`transfer() is True`) or any `Exception` keeps the stage permanently claimed, marks `record.invalidated = True` and `record.teardown_pending = True`, and raises `ReleaseGateError("transfer_failed")`. `confirm_teardown()` clears `active_stages` and `teardown_pending` only; it never clears `invalidated` or refunds `claimed_stages`, and `register_dispatch()` rejects previously registered dispatch IDs with `duplicate_dispatch`.
3. **Scan-before-parse and exact binding:** `record_clean_scan()` requires `scanner` in `record.released_stages`, no prior `clean_scan` record, exact `ScanAttestation` validation (`status == "clean"`, `_SCANNER_ID`, UTC `fold == 0` expiry, snapshotted `expected`), and exact match on `dispatch_id`, `source_identity`, and all 8 `expected` fields (`hmac.compare_digest` for `source_sha256` and `scope_digest`). `release_stage(stage="parser")` re-verifies `record.clean_scan`, `dispatch_id`, `source_identity`, `expected`, and `scan_expires_at` via `DispatchDeadline.remaining_ns`.
4. **Clock and deadline enforcement:** `_check_clock_non_regression` rejects gate-wide wall or monotonic rollbacks without mutating `_last_wall` or `_last_monotonic_ns`. Failing `deadline.remaining_ns` or clock checks in `release_stage` fence the dispatch (`_invalidate_record`) and record `teardown_pending` if any stage is active; failing `authority_check()` similarly fences the dispatch with zero `transfer()` calls. `_advance_clock` executes only after clock and `DispatchDeadline` checks succeed.
5. **Uncertain invalidation commit:** When `commit_check` returns anything other than exact `True` or raises `Exception`, `invalidate()` sets `_reconciliation_required = True`, irreversibly invalidates all matching dispatches (marking `teardown_pending` when `active_stages` is non-empty), and raises `ReleaseGateError("reconciliation_required")`. All `register_dispatch`, `record_clean_scan`, and `release_stage` calls then fail closed with `reconciliation_required` until `reconcile()` fences every remaining open dispatch (setting `teardown_pending` where `active_stages` is non-empty) and clears `_reconciliation_required`.
6. **Exception privacy and exact types:** `ReleaseGateError` accepts only fixed codes from `REASON_CODES` and raises outside `except` blocks (`__cause__ is None`, `__context__ is None`). Exact type checks reject `bool` for `int`, subclasses of `int`/`str`/`datetime`/`DispatchDeadline`/`SourceIdentity`/`ScanAttestation`, naive/non-UTC/`fold=1` datetimes, and non-callable callbacks.
7. **U36 / U39 compliance:** Pure Python stdlib plus existing internal `workers.parser` helpers; zero external dependencies, zero paid/proprietary tools, zero external design references.

### Non-blocking observations

1. **In-memory dispatch table retention:** `ReleaseGate._dispatches` retains invalidated/completed `_DispatchRecord` entries indefinitely in process memory to preserve `duplicate_dispatch` no-revival semantics; any future broker/DB integration will need explicit persistent state and retention bounds.
2. **Contracted non-fencing behavior in `record_clean_scan`:** A `deadline_denied` failure during `record_clean_scan` (for example, an already-expired `scan_expires_at`) rejects without recording `clean_scan` and without invalidating the dispatch, matching the contract (whereas `release_stage` fences on `deadline_denied`).
3. **Opaque string selectors:** `_check_nonempty_str` enforces exact `str`, `1 <= len <= 128`, and non-whitespace (`value.strip()`); `owner_id` and `invalidate()` selectors may contain leading/trailing whitespace or non-ASCII characters (and `invalidate(scope_digest=...)` fails closed with zero matches on non-ASCII inputs).
4. **Non-reentrant callback assumption:** Callbacks (`authority_check`, `transfer`, `commit_check`) run while `self._lock` is held; as required by the contract, callbacks must not re-enter the same `ReleaseGate` instance (doing so would deadlock on `threading.Lock`).

## Explicit non-claims

- This acceptance covers only the bounded single-host pure-stdlib coordination seam in `workers/parser/release_gate.py` against authored synthetic fixtures and in-process fake callbacks.
- It does **not** implement or verify OS `SCM_RIGHTS` descriptor passing, cgroup v2 process-tree teardown, live PostgreSQL row-lock coordination, real malware scanner or PDFium execution, or multi-host distributed consensus.
- It is **not** wired into the live broker or any HTTP route and does **not** advance phase `F3` or close `R039`, `R040`, `RISK-F3-004`, or `RISK-F3-005`.
