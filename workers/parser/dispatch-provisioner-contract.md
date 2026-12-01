# Per-dispatch key provisioner and peer/registry binding contract

1 December 2026 · DEV-010 AUTH-004/AUTH-013 ADR-014 · R039/R040/R041/R046 · RISK-F3-004. Threat: key reuse across dispatches, role crossover (launcher receiving scan key or scanner controller receiving job key), replaced/unauthenticated peers, revoked runtime registry bindings, stale supervisor epochs, or lingering key copies after teardown; current exposure authored synthetic state in one trusted test process only. Budget: one bounded stdlib provisioner module, independent tests, and independent `pro` review, at most two correction cycles. No OS IPC/mTLS channels, native scanner/PDFium execution, live DB/broker wiring, new dependencies, or spend.

## Scope and ownership

- Module author owns only `workers/parser/dispatch_provisioner.py`.
- Test author owns only `backend/tests/ingestion/test_dispatch_provisioner.py`.
- Independent reviewer owns only `development/evidence/dispatch-provisioner-review-2026-12-01.md`.
- Root owns this contract, `workers/parser/README.md`, evidence summary, and handover/continuity files.
- Preserve all existing frozen modules (`dispatch_deadline.py`, `digital_pdf.py`, `keyless_pdf.py`, `keyless_transport.py`, `launcher_preflight.py`, `sealed_source.py`, `process_guard.py`, `result_transport.py`, `release_gate.py`) unchanged.

## Exact API and invariants (`workers/parser/dispatch_provisioner.py`)

### Error type and reason codes

`ProvisionerError(ValueError)` with `.code: str` from a fixed, content-free set (`REASON_CODES`):
- `"invalid_argument"` (non-exact types, invalid IDs/digests, unknown key/peer role, malformed expiry)
- `"epoch_mismatch"` (wrong supervisor epoch)
- `"peer_mismatch"` (unregistered, replaced, revoked, or wrong credential digest for peer)
- `"unknown_registry"` (registry binding ID not registered)
- `"registry_revoked"` (registry binding was revoked; irreversible)
- `"duplicate_dispatch"` (dispatch ID already provisioned, even if fenced/torn down)
- `"unknown_dispatch"` (dispatch ID not provisioned)
- `"dispatch_fenced"` (dispatch irreversibly fenced or torn down)
- `"role_unauthorized"` (peer role not permitted to receive requested key role)
- `"already_delivered"` (one-time delivery for `(dispatch_id, key_role, peer_role)` already consumed)
- `"deadline_denied"` (strict `DispatchDeadline.remaining_ns` failed, expired, or gate-wide clock rolled back)

Never include raw key bytes, credential digests, scope strings, user IDs, or raw exception text in `ProvisionerError` messages. Raise outside `except` blocks (or `from None`) so `__cause__` and `__context__` remain `None`.

### Frozen value types

1. `PeerIdentity(frozen=True, slots=True)`:
   - `role: str`: exact `"broker"`, `"launcher"`, or `"scanner_controller"`.
   - `endpoint_id: str`: non-empty exact `str` (1–128 ASCII printable non-whitespace chars).
   - `credential_digest: str`: exact 64-char lowercase hex (`_SHA256`).
2. `RegistryBinding(frozen=True, slots=True)`:
   - `registry_id: str`: non-empty exact `str` (1–128 ASCII printable non-whitespace chars).
   - `scanner_id: str`: exact `str` matching `_SCANNER_ID`.
   - `parser_id: str`: exact `str` matching `_PARSER_ID` (from `workers.parser.digital_pdf`).
   - `policy_revision: str`: non-empty exact `str` (1–64 ASCII printable non-whitespace chars).
3. `KeyDelivery(frozen=True, slots=True)`:
   - `dispatch_id: str`
   - `key_role: str` (`"job"` or `"scan"`)
   - `peer_role: str`
   - `supervisor_epoch: int`
   - `registry_id: str`
   - `key_bytes: bytes` (exact 32 bytes; fresh copy)
   - `remaining_ns: int`

### Role-delivery matrix (strict)

- `key_role == "job"`: allowed `peer_role` in `{"broker", "launcher"}` ONLY. (`"scanner_controller"` MUST be denied with `"role_unauthorized"`.)
- `key_role == "scan"`: allowed `peer_role` in `{"scanner_controller", "broker"}` ONLY. (`"launcher"` MUST be denied with `"role_unauthorized"`.)

### Coordinator: `DispatchProvisioner`

Constructed as `DispatchProvisioner(*, supervisor_epoch: int, peers: Iterable[PeerIdentity], registries: Iterable[RegistryBinding])`:
- `supervisor_epoch`: exact `int`, `>= 1`.
- `peers`: must supply exactly one `PeerIdentity` for each of `"broker"`, `"launcher"`, and `"scanner_controller"` (reject missing/duplicate/non-`PeerIdentity` with `"invalid_argument"`).
- `registries`: must supply at least one `RegistryBinding` with unique `registry_id`s (reject empty/duplicate/non-`RegistryBinding` with `"invalid_argument"`).
- Uses a non-reentrant `threading.Lock` for all state reads/writes.
- Tracks gate-wide monotonically non-decreasing `_last_wall` / `_last_monotonic_ns`: any sample earlier than a previously accepted sample raises `ProvisionerError("deadline_denied")` without mutating the clock state.

Methods (all validate exact `supervisor_epoch` first and exact types for all inputs):

1. `provision_dispatch(*, supervisor_epoch: int, dispatch_id: str, scope_digest: str, registry_id: str, deadline: DispatchDeadline, job_expires_at: datetime, scan_expires_at: datetime, now: datetime, now_monotonic_ns: int) -> None`
   - Validates `dispatch_id` (non-empty exact ASCII printable non-whitespace `str`, <= 128), `scope_digest` (exact `_SHA256`), `registry_id` (must exist and not be revoked — `"unknown_registry"` / `"registry_revoked"`), and `dispatch_id` not previously provisioned (`"duplicate_dispatch"`).
   - Validates `type(deadline) is DispatchDeadline`, UTC datetimes, gate-wide clock non-regression, and `deadline.remaining_ns(stage="parser", now=now, now_monotonic_ns=now_monotonic_ns, job_expires_at=job_expires_at, scan_expires_at=scan_expires_at)` (also implicitly checks `job_expires_at` and `scan_expires_at` against `deadline.expires_at`). On failure raises `"deadline_denied"`.
   - Generates two independent 32-byte keys using `secrets.token_bytes(32)`, stored internally in mutable `bytearray`s so they can be zeroed in place on fence/teardown. Verifies `not _same_signing_key(bytes(job_key), bytes(scan_key))` (regenerating if ever equal).

2. `fetch_key(*, supervisor_epoch: int, dispatch_id: str, scope_digest: str, registry_id: str, key_role: str, peer: PeerIdentity, now: datetime, now_monotonic_ns: int) -> KeyDelivery`
   - Validates `key_role in ("job", "scan")` and `type(peer) is PeerIdentity` (`"invalid_argument"`).
   - Authenticates `peer` against the pinned peer for `peer.role` using constant-time `hmac.compare_digest` on `endpoint_id` and `credential_digest`, and verifies that peer role has NOT been revoked (`"peer_mismatch"`).
   - Checks role-delivery matrix (`"role_unauthorized"`).
   - Checks dispatch exists (`"unknown_dispatch"`), is not fenced/torn-down (`"dispatch_fenced"`), matches `scope_digest` (`hmac.compare_digest`, `"invalid_argument"`), matches pinned `registry_id` (`"invalid_argument"`), and that `registry_id` is not revoked (`"registry_revoked"`).
   - Checks one-time delivery `(dispatch_id, key_role, peer.role)` not already delivered (`"already_delivered"`).
   - Checks gate-wide monotonic clock non-regression and `deadline.remaining_ns(...)` (`stage="scanner"` for `"job"` key; `stage="parser"` for `"scan"` key). On deadline failure, irreversibly fences the dispatch, zeros its stored keys, and raises `"deadline_denied"`.
   - Marks `(dispatch_id, key_role, peer.role)` as delivered and returns `KeyDelivery(..., key_bytes=bytes(key_buf), remaining_ns=remaining_ns)`.

3. `fence_dispatch(*, supervisor_epoch: int, dispatch_id: str) -> None`
   - Requires dispatch exists (`"unknown_dispatch"`). Irreversibly fences the dispatch and zeros/clears its stored key buffers (`job_key` and `scan_key`). Idempotent on an already-fenced dispatch.

4. `teardown_dispatch(*, supervisor_epoch: int, dispatch_id: str) -> None`
   - Requires dispatch exists (`"unknown_dispatch"`). Irreversibly fences the dispatch, marks torn down, and zeros/clears all stored key buffers. Idempotent.

5. `revoke_registry(*, supervisor_epoch: int, registry_id: str) -> tuple[str, ...]`
   - Requires `registry_id` exists (`"unknown_registry"`). Irreversibly marks `registry_id` revoked, irreversibly fences all open dispatches bound to `registry_id` and zeros/clears their stored key buffers. Returns sorted tuple of newly fenced `dispatch_id`s.

6. `revoke_peer(*, supervisor_epoch: int, role: str) -> tuple[str, ...]`
   - Requires `role in ("broker", "launcher", "scanner_controller")` (`"invalid_argument"`). Irreversibly marks that peer role revoked, irreversibly fences all currently open dispatches and zeros/clears their stored key buffers (because a compromised/replaced trusted peer invalidates active dispatch credentials). Returns sorted tuple of newly fenced `dispatch_id`s.

7. Read-only inspection helpers (return booleans only, NEVER key bytes or mutable state):
   - `is_dispatch_fenced(dispatch_id: str) -> bool`
   - `are_keys_erased(dispatch_id: str) -> bool`
   - `is_registry_revoked(registry_id: str) -> bool`
   - `is_peer_revoked(role: str) -> bool`

## Explicit non-claims

- This module models and tests per-dispatch OS-random HMAC key generation, role-scoped one-time delivery, pinned peer/registry authentication, irreversible revocation/fencing, and in-process `bytearray` zeroing on teardown.
- Python `bytes` objects returned to callers cannot be forcibly zeroed by Python garbage collection; true memory-locked key zeroing and confidential authenticated OS local channels (Unix domain sockets / peer credentials / mTLS) remain runtime qualification requirements.
- It is NOT wired into the live broker, launcher, scanner controller, or any HTTP route, and does NOT advance F3 or clear `R039`, `R040`, `RISK-F3-004`, or `RISK-F3-005`.
