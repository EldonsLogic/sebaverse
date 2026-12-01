# Independent security and code review of dispatch provisioner seam

1 December 2026 · Task: `DEV-010` · Requirements: `R039`, `R040`, `R041`, `R046` · Risk: `RISK-F3-004` · Role: Independent Security & Code Reviewer (subagent).

**Verdict:** `ACCEPTED_FOR_BOUNDED_PROVISIONER_SEAM_ONLY`

## Reviewed files and SHA-256 hashes

Active branch: `agent/dispatch-provisioner-2026-12-01` (base `HEAD` `bb6afca`). Verified via `git status --short` and `git diff --stat` that none of the existing frozen modules (`dispatch_deadline.py`, `digital_pdf.py`, `keyless_pdf.py`, `keyless_transport.py`, `launcher_preflight.py`, `sealed_source.py`, `process_guard.py`, `result_transport.py`, `release_gate.py`) were modified.

| File | SHA-256 |
| --- | --- |
| [`workers/parser/dispatch_provisioner.py`](../../workers/parser/dispatch_provisioner.py) | `af6b5e85ed3566f0c2dfd4a80669333dfd5e8f03ce21349cdcabe5dff4b4c552` |
| [`backend/tests/ingestion/test_dispatch_provisioner.py`](../../backend/tests/ingestion/test_dispatch_provisioner.py) | `9f68b12d42d8cdfd0cca5120c8c8f137e501911e653707fed5554ae787867e15` |
| [`workers/parser/dispatch-provisioner-contract.md`](../../workers/parser/dispatch-provisioner-contract.md) | `447c5f14cd0dccac0682b68da4d4a5967ba5f69584e3086a5f8c4c2524d7e8c7` |

## Verification runs

- `PYTHONPATH=.:backend backend/.venv/bin/pytest -v backend/tests/ingestion/test_dispatch_provisioner.py` -> exit code `0`, `25 passed in 0.04s` (CPython 3.12.13 on macOS `darwin`, pytest 9.2.0).
- Standalone adversarial security probe via `PYTHONPATH=.:backend backend/.venv/bin/python -` -> exit code `0` (`ALL_PROVISIONER_PROBES_OK`), independently confirming:
  - `repr(PeerIdentity)` omits `credential_digest` (`field(repr=False)`) and `repr(KeyDelivery)` omits `key_bytes` (`field(repr=False)`).
  - Direct references to internal `bytearray` buffers (`job_key` and `scan_key`) are overwritten with 32 `0x00` bytes in place across all five fencing paths (`fence_dispatch`, `teardown_dispatch`, `revoke_registry`, `revoke_peer`, and `fetch_key` failure with `deadline_denied`) before references are cleared to `None`.
  - Out-of-range `now_monotonic_ns` (`-1` and `2**63`) fails closed with `ProvisionerError("deadline_denied")`, leaves `__cause__ is None` and `__context__ is None` (with no `DispatchDeadlineError` leakage in formatted tracebacks), fences the target dispatch on `fetch_key`, and does not mutate `_last_wall` or `_last_monotonic_ns`.
  - Direct `KeyDelivery(...)` construction enforces the role-delivery matrix and exact types (`EvilBytes`, `bytearray`, `bool`, `EvilInt`, and wrong lengths rejected with `invalid_argument`), and `ProvisionerError` rejects unknown reason codes with `ValueError("invalid_reason_code")`.

## Adversarial audit summary

### Blocking findings

None.

### Verified invariants

1. **Role-delivery matrix and key separation:** `"job"` keys are deliverable only to `{"broker", "launcher"}` (`"scanner_controller"` is denied with `role_unauthorized`), and `"scan"` keys are deliverable only to `{"scanner_controller", "broker"}` (`"launcher"` is denied with `role_unauthorized`). `KeyDelivery.__post_init__` enforces the same matrix. Each `provision_dispatch` call generates two fresh 32-byte keys with `secrets.token_bytes(32)`, stores them in separate mutable `bytearray` buffers, and verifies `not _same_signing_key(bytes(job_key), bytes(scan_key))` (zeroing and regenerating `scan_key` on collision).
2. **One-time delivery and lock discipline:** `DispatchProvisioner` serializes all state reads and writes (including all four read-only inspection helpers) under one non-reentrant `threading.Lock()`. Checking `(key_role, peer.role) in entry.delivered`, verifying clocks and deadlines, and recording `entry.delivered.add((key_role, peer.role))` execute atomically within the same lock hold, preventing double delivery across concurrent races.
3. **Peer and registry authentication and revocation:** `fetch_key` authenticates `peer` against the startup-pinned `PeerIdentity` via `hmac.compare_digest` on both `endpoint_id` and `credential_digest`, and rejects revoked peer roles with `peer_mismatch` before role-matrix or dispatch lookup. `revoke_registry` irreversibly marks the registry revoked and fences/zeros only currently open dispatches bound to that `registry_id`. `revoke_peer` irreversibly marks the peer role revoked, fences/zeros all currently open dispatches across all registries, and blocks future `fetch_key` calls for that role.
4. **In-place key erasure:** `_fence_entry` marks `entry.fenced = True`, overwrites every byte of both `job_key` and `scan_key` `bytearray` buffers with `0` via `_zero_buffer`, and sets both attributes to `None` across `fence_dispatch`, `teardown_dispatch`, `revoke_registry`, `revoke_peer`, and `fetch_key` deadline denials.
5. **Clock monotonicity and strict deadline enforcement:** `_check_clock_non_regression` rejects any gate-wide wall or monotonic clock rollback (`now < _last_wall` or `now_monotonic_ns < _last_monotonic_ns`) before `_advance_clock` runs. Failing clock checks or `DispatchDeadline.remaining_ns` checks (`stage="scanner"` for `"job"`, `stage="parser"` for `"scan"`) in `fetch_key` irreversibly fence the dispatch, erase both keys, and raise `deadline_denied` without mutating stored clock watermarks.
6. **Exception privacy and exact types:** `ProvisionerError(ValueError)` accepts only the 11 fixed strings in `REASON_CODES` and is always raised outside `except` blocks, keeping `__cause__ is None` and `__context__ is None` with zero key, digest, endpoint, or scope leakage in exception messages. Exact `type(...) is ...` checks reject `bool` for `int`, subclasses of `int`, `str`, `bytes`, `datetime`, `DispatchDeadline`, `PeerIdentity`, and `RegistryBinding`, as well as naive, non-UTC, and `fold == 1` datetimes.
7. **U36 and U39 compliance:** Pure Python standard library plus existing internal `workers.parser` helpers (`digital_pdf` and `dispatch_deadline`); zero new dependencies, zero spend or paid tools, and zero private external design references.

### Non-blocking observations

1. **Contract wording vs `_PARSER_ID` symbol:** [`workers/parser/dispatch-provisioner-contract.md`](../../workers/parser/dispatch-provisioner-contract.md) states that `RegistryBinding.parser_id` matches `_PARSER_ID` (from `workers.parser.digital_pdf`), whereas [`workers/parser/digital_pdf.py`](../../workers/parser/digital_pdf.py) exports `PARSER_ID: str` and `_SCANNER_ID: re.Pattern` and does not define `_PARSER_ID`. `dispatch_provisioner.py` defines `_PARSER_ID = _SCANNER_ID` (`re.compile(r"[A-Za-z0-9._-]{1,96}")`), which accepts `digital_pdf.PARSER_ID` along with any valid `[A-Za-z0-9._-]{1,96}` parser token. If `RegistryBinding` is intended to allow only the exact current `digital_pdf.PARSER_ID` constant, that check can be tightened; otherwise, the contract wording can note the shared `[A-Za-z0-9._-]{1,96}` pattern.
2. **`PeerIdentity.endpoint_id` in `repr()`:** `PeerIdentity` hides `credential_digest` with `field(repr=False)` and `KeyDelivery` hides `key_bytes` with `field(repr=False)`, while `PeerIdentity.endpoint_id` uses default `repr=True` (`PeerIdentity(role=..., endpoint_id=...)`). `ProvisionerError` never emits `endpoint_id`, and if local socket paths should also be omitted from object `repr()` in logs or tracebacks, `field(repr=False)` can be added to `endpoint_id`.
3. **In-memory table and Python `bytes` boundaries:** `DispatchProvisioner._dispatches` retains fenced/torn-down entries indefinitely in process memory to preserve `duplicate_dispatch` no-revival semantics; production broker/DB integration will require persistent state and retention bounds. Likewise, transient `bytes` created by `secrets.token_bytes(32)`, `bytes(job_key)`/`bytes(scan_key)` in `_same_signing_key`, and `KeyDelivery.key_bytes` cannot be forcibly zeroed by CPython garbage collection.

## Explicit non-claims

- This review covers only the bounded pure-stdlib coordination model in [`workers/parser/dispatch_provisioner.py`](../../workers/parser/dispatch_provisioner.py) and its synthetic unit tests in [`backend/tests/ingestion/test_dispatch_provisioner.py`](../../backend/tests/ingestion/test_dispatch_provisioner.py).
- It does **not** establish or verify OS local channel confidentiality or peer-credential authentication (Unix domain sockets / `SO_PEERCRED` / mTLS), memory-locked C key zeroing, live broker/database/HTTP route wiring, or native scanner/PDFium execution.
- It does **not** advance phase `F3` or close `R039`, `R040`, `RISK-F3-004`, or `RISK-F3-005`.
