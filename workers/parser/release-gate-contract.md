# Once-only release gate and invalidation fence contract

1 December 2026 · DEV-010 AUTH-004/AUTH-013 ADR-014 · R039/R040/R041/R046 · RISK-F3-004. Threat: duplicate/retried capability release, stale dispatch release after revocation/expiry, or concurrent invalidation racing a descriptor handoff; current exposure authored synthetic state and in-process fake transfer callbacks only. Budget: one bounded stdlib coordinator module, independent tests and independent review, at most two correction cycles. No native scanner/PDFium execution, OS descriptor transfer, live DB/broker integration, new dependencies or spend.

## Scope and ownership

- Module author owns only `workers/parser/release_gate.py`.
- Test author owns only `backend/tests/ingestion/test_release_gate.py`.
- Independent reviewer owns only `development/evidence/release-gate-review-2026-12-01.md`.
- Root owns this contract, `workers/parser/README.md`, evidence summary and handover/continuity files.
- Preserve all existing frozen modules (`dispatch_deadline.py`, `digital_pdf.py`, `keyless_pdf.py`, `keyless_transport.py`, `launcher_preflight.py`, `sealed_source.py`, `process_guard.py`, `result_transport.py`) unchanged.

## Exact API and invariants (`workers/parser/release_gate.py`)

### Error type and reason codes

`ReleaseGateError(ValueError)` with `.code: str` from a fixed, content-free set:
- `"invalid_argument"` (non-exact types, invalid IDs/digests, unknown stage, invalid callback)
- `"reconciliation_required"` (gate is fail-closed after an uncertain/failed invalidation commit)
- `"epoch_mismatch"` (wrong supervisor epoch)
- `"owner_mismatch"` (wrong owner ID for dispatch)
- `"duplicate_dispatch"` (dispatch ID already registered, even if stale/closed/invalidated)
- `"unknown_dispatch"` (dispatch ID not registered)
- `"dispatch_invalidated"` (dispatch already invalidated/fenced; irreversible)
- `"teardown_pending"` (unresolved stop/teardown obligation blocks stage release or retry)
- `"stage_already_claimed"` (one-use claim for `(dispatch_id, stage)` already spent)
- `"scan_clearance_required"` (parser release attempted without matching verified clean-scan record)
- `"scan_binding_mismatch"` (clean-scan attestation does not match exact dispatch/expected/source/expiry)
- `"source_identity_mismatch"` (sealed source identity token does not match dispatch binding)
- `"deadline_denied"` (strict `DispatchDeadline.remaining_ns` failed, expired, or clock rolled back)
- `"authority_denied"` (live authority recheck callback returned False or raised)
- `"transfer_failed"` (bounded transfer callback raised or returned False; claim remains spent and dispatch is fenced with teardown obligation)

Never include raw source bytes, scope payloads, user IDs or raw exception text in `ReleaseGateError` messages.

### Frozen value types

1. `SourceIdentity(frozen=True, slots=True)`:
   - `device: int` (exact `int`, `>= 0`), `inode: int` (exact `int`, `>= 0`), `byte_count: int` (exact `int`, `1 <= byte_count <= 8_388_608`), `sha256: str` (exact 64-char lowercase hex).
2. `ScanAttestation(frozen=True, slots=True)`:
   - `dispatch_id: str`, `scanner_id: str` (exact `str`, matches `_SCANNER_ID`), `expected: dict` (snapshotted via `_snapshot_expected`, stored as immutable mapping/tuple), `source_identity: SourceIdentity`, `scan_expires_at: datetime` (exact UTC `datetime`, `fold == 0`), `status: str` (must be exact `"clean"`).
   - Helper validates exact types on construction and rejects non-clean status or malformed fields with `ReleaseGateError("invalid_argument")`.
3. `ReleaseReceipt(frozen=True, slots=True)`:
   - `dispatch_id: str`, `stage: str` (`"scanner"` or `"parser"`), `owner_id: str`, `supervisor_epoch: int`, `remaining_ns: int`, `source_identity: SourceIdentity`.

### Coordinator: `ReleaseGate`

Constructed as `ReleaseGate(*, supervisor_epoch: int)`:
- `supervisor_epoch`: exact `int`, `>= 1`.
- Holds one internal `threading.RLock` (or `threading.Lock` — non-reentrant `threading.Lock` preferred to prevent accidental re-entrant gate abuse; callbacks run inside the gate must NOT re-enter the gate). Let's require `threading.Lock` so re-entrancy is impossible and every release and invalidation is strictly serialized on one host!
- Tracks monotonically non-decreasing `last_wall` / `last_monotonic_ns` per gate instance: any sample earlier than a previously accepted sample raises `ReleaseGateError("deadline_denied")`.
- Tracks `reconciliation_required: bool` (initially `False`). When `True`, ALL `register_dispatch`, `record_clean_scan`, and `release_stage` calls fail closed with `ReleaseGateError("reconciliation_required")`. Only `reconcile(*, supervisor_epoch: int)` clears it after fencing all currently open dispatches as invalidated (and recording teardown obligations for any dispatch that had an active unreleased-teardown stage).

Methods (all validate exact `supervisor_epoch` first, exact types for all inputs):

1. `register_dispatch(*, supervisor_epoch: int, owner_id: str, expected: Mapping[str, object], source_identity: SourceIdentity, deadline: DispatchDeadline, job_expires_at: datetime, now: datetime, now_monotonic_ns: int) -> None`
   - Rejects if `reconciliation_required`.
   - Snapshots `expected` using `_snapshot_expected(expected)` from `workers.parser.keyless_transport`.
   - Requires `expected["dispatch_id"]` never registered before (`"duplicate_dispatch"` — including previously invalidated/completed dispatches; no revival).
   - Requires `source_identity.byte_count == expected["byte_count"]` and `source_identity.sha256 == expected["source_sha256"]` (`"source_identity_mismatch"`).
   - Requires `type(deadline) is DispatchDeadline` and `deadline.remaining_ns(stage="scanner", now=now, now_monotonic_ns=now_monotonic_ns, job_expires_at=job_expires_at)` succeeds (otherwise `"deadline_denied"`).
   - Records dispatch state under the gate lock.

2. `record_clean_scan(*, supervisor_epoch: int, attestation: ScanAttestation, now: datetime, now_monotonic_ns: int) -> None`
   - Rejects if `reconciliation_required`.
   - Requires `type(attestation) is ScanAttestation`, dispatch exists, not invalidated, not teardown-pending, and `"scanner"` stage was actually released AND not already cleared with a conflicting attestation.
   - Verifies exact match of `attestation.dispatch_id`, `attestation.expected` (all 8 fields), and `attestation.source_identity` against the registered dispatch (`"scan_binding_mismatch"`).
   - Verifies `deadline.remaining_ns(stage="parser", now=now, now_monotonic_ns=now_monotonic_ns, job_expires_at=..., scan_expires_at=attestation.scan_expires_at)` succeeds (`"deadline_denied"`).
   - Stores immutable clean-scan clearance bound to this dispatch.

3. `release_stage(*, supervisor_epoch: int, owner_id: str, dispatch_id: str, stage: str, source_identity: SourceIdentity, now: datetime, now_monotonic_ns: int, authority_check: Callable[[], bool], transfer: Callable[[], bool]) -> ReleaseReceipt`
   - `stage` must be exact `"scanner"` or `"parser"` (`"invalid_argument"`).
   - `authority_check` and `transfer` must be callable (`"invalid_argument"`).
   - Executes **entirely under the single coarse gate lock**:
     1. Check `reconciliation_required`, `supervisor_epoch`, dispatch exists, `owner_id` matches, dispatch not invalidated, no pending teardown obligation.
     2. Check `source_identity` exactly matches registered `source_identity` (`"source_identity_mismatch"`).
     3. Check one-use claim: `(dispatch_id, stage)` must NOT have been claimed previously (`"stage_already_claimed"`).
     4. If `stage == "parser"`: require recorded verified clean-scan attestation for this dispatch matching `source_identity` (`"scan_clearance_required"` / `"scan_binding_mismatch"`).
     5. Check monotonic gate clock non-regression and `deadline.remaining_ns(...)` for `stage` (`"scanner"` with `job_expires_at`; `"parser"` with `job_expires_at` and `scan_expires_at`). On failure, fence/invalidate the dispatch (`"deadline_denied"`).
     6. Call `authority_check()`: must return exact `True` (`result is True`). Any non-`True` return or exception fences/invalidates the dispatch and raises `"authority_denied"`. `transfer` is NEVER invoked.
     7. **Consume/burn the one-use claim BEFORE calling `transfer()`**.
     8. Call `transfer()` once:
        - If `transfer()` returns exact `True`: record stage as released (active until teardown/completion) and return `ReleaseReceipt(...)`.
        - If `transfer()` returns anything other than `True` or raises any `Exception`: keep the claim permanently spent, irreversibly invalidate the dispatch, record a mandatory teardown obligation (because transfer outcome is uncertain/ambiguous), and raise `ReleaseGateError("transfer_failed")`.

4. `invalidate(*, supervisor_epoch: int, dispatch_id: str | None = None, object_id: str | None = None, scope_digest: str | None = None, owner_id: str | None = None, commit_check: Callable[[], bool] | None = None) -> tuple[str, ...]`
   - At least one selector (`dispatch_id`, `object_id`, `scope_digest`, `owner_id`) must be a non-empty exact `str` (`"invalid_argument"`).
   - Under the single coarse gate lock:
     - If `commit_check` is provided: invoke it. If it raises or returns anything other than exact `True`, set `reconciliation_required = True`, irreversibly invalidate all matching dispatches (recording teardown obligations for any with released stages), and raise `ReleaseGateError("reconciliation_required")`.
     - Irreversibly mark every matching dispatch invalidated. For every matching dispatch that has any released (non-torn-down) stage, record a mandatory teardown obligation.
     - Return sorted tuple of invalidated `dispatch_id`s.

5. `confirm_teardown(*, supervisor_epoch: int, dispatch_id: str) -> None`
   - Under the gate lock: marks active released stages and pending teardown obligations for `dispatch_id` as verified torn down. Does NOT un-invalidate an invalidated dispatch or refund any spent one-use stage claim.

6. `reconcile(*, supervisor_epoch: int) -> tuple[str, ...]`
   - Under the gate lock: irreversibly invalidates all remaining open (non-invalidated) dispatches (recording teardown obligations for any with active released stages), clears `reconciliation_required = False`, and returns sorted tuple of newly fenced `dispatch_id`s.

7. Read-only inspection helpers (return immutable snapshots/booleans, never mutable internal dicts):
   - `is_reconciliation_required() -> bool`
   - `has_pending_teardown(dispatch_id: str) -> bool`
   - `is_invalidated(dispatch_id: str) -> bool`

## Explicit non-claims

- This module models and tests the same-host coarse release gate, one-use stage claims, irreversible invalidation fencing, teardown obligations, and uncertain-commit fail-closed reconciliation in pure Python stdlib.
- It does NOT perform OS `SCM_RIGHTS` descriptor passing, cgroup v2 process-tree teardown, live PostgreSQL row-lock coordination, real scanner/PDFium execution, or multi-host distributed consensus.
- It is NOT wired into the live broker or any HTTP route and does NOT advance F3 or clear `R040`/`R039`/`RISK-F3-004`/`RISK-F3-005`.

## Callback cancellation amendment — 2 December 2026

DEV-010 R040/R041/R046, returning source review found that BaseException control flow can bypass the ordinary Exception failure path. One small corrective unit/two correction cycles; no new dependency/runtime activation. Callback completion bookkeeping must use finally: authority cancellation fences before transfer; transfer cancellation keeps claim spent and always records invalidation/teardown because the handoff is ambiguous; commit-check cancellation sets reconciliation_required and invalidates matching dispatches. BaseException control flow (including asyncio.CancelledError, KeyboardInterrupt and SystemExit) must propagate unchanged after these mutations; do not swallow process cancellation or expose it as an ordinary successful receipt. Existing ordinary Exception/false-return fixed errors remain unchanged. This is callback-unwind bookkeeping, not proof against SIGKILL, interpreter crash, arbitrary bytecode interruption or actual resource teardown. Independent regression review precedes Linux IPC composition.

## 5 December 2026 — bounded broker commit extension

The current explicit synthetic broker integration adds `commit_broker_transition` and fixed reason codes `dispatch_binding_mismatch` and `stage_not_released`. A successful method returns its witnessed BrokerCommitOutcome; its trusted commit callback supplies an exact `BrokerCommitOutcome.COMMITTED` or `NO_CHANGE` witness after outer transaction completion. Healthy continuations retain the dispatch, while committed starts retire prior same-object registrations. The clock supplier samples inside the existing mutex for original dispatch/job/scan admission; no precise later-commit/readability deadline is claimed. See [synthetic bridge contract](synthetic-authority-bridge-contract.md) and [unit evidence](../../development/evidence/broker-authority-transitions-2026-12-05.md) for scope and actual results. Older runtime/privileged proofs retain their original hashes and do not qualify this changed gate source.

## 5 December 2026 — registration snapshot ordering

registration_revision(supervisor_epoch=...) returns a gate-local monotonic freshness revision under the existing lock, denying wrong epochs and reconciliation-required state. register_dispatch optionally accepts expected_revision, validating an exact nonnegative integer and checking equality under that lock before inserting a dispatch or advancing its clock. Omission preserves legacy behavior; the explicit bridge always supplies it. Staleness returns the fixed authority_denied code.

All admitted fence paths, even empty selections and reconciliation, advance the revision; known NO_CHANGE and healthy operations do not. Existing ambiguous-transfer teardown obligations are unchanged. No reset/ABA, new source credential, cross-process proof, native activation or inherited privileged-worker qualification is claimed. Actual checks and remaining limits: [registration unit](../../development/evidence/registration-authority-fence-2026-12-05.md).
