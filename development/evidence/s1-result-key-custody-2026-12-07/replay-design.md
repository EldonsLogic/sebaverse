# Durable scan-result invocation spend: design review and spec (AUTH-048 S1)

Read-only review, 2026-12-07. Inspected HEAD `d200fda` plus an uncommitted working tree (envelope v3 / keyring edits by another agent were in flight in `workers/parser/scan_result_envelope.py`, `scanner_controller.py`, `keyring.py`). Line numbers refer to what was on disk. No DB, no network; PostgreSQL claims are documented behaviour, not run here.

## 0. Invariant
**The gate's `record_clean_scan` is called at most once per `invocation_id`, ever, and only after a durable spend row has been confirmed committed.** A spent row is never deleted, updated or reinterpreted to allow reuse before `expires_at + SKEW`; after that the envelope cannot verify anyway (`scan_result_envelope.verify_scan_result` requires `now + 1 <= expires_at`, L~152 of the v2 file).

## 1. Table
`ingestion.ScanResultInvocation` (migration `0010_scan_result_invocation`):

| field | type | notes |
|---|---|---|
| id | BigAutoField | |
| invocation_id | CharField(32), **unique** | CHECK `^[0-9a-f]{32}$` (`_INVOCATION`, envelope L~73) |
| dispatch_id | UUIDField, **unique (recommended)** | one spent clean-scan result per dispatch; durable form of gate L395-396 and ADR-014 L36 "retry requires a new dispatch and scan" |
| scanner_id | CharField(96) | CHECK non-empty |
| key_id | CharField(32) | CHECK `^[0-9a-f]{32}$` (`keyring.KEY_ID_PATTERN` L43); only if envelope v3 lands first, else omit and add with v3 |
| expires_at | DateTimeField (UTC) | from signed `payload['expires_at']` |
| spent_at | DateTimeField | DB `now()` default or app UTC |

- **No FK** to `DispatchStageClaim`/`Upload`. A PostgreSQL FK check takes `FOR KEY SHARE` on the referenced row, which conflicts with the `select_for_update()` (FOR UPDATE) held inside gate callbacks (`authority_bridge.py:230-237, 361-368`). Not a deadlock (see 4) but needless blocking and coupling to 0009 reversal. The claim is already verified at L389-395 before spend.
- **No `outcome` column in S1.** Row existence *is* the spend; replay safety never needs the gate's outcome; recording it needs a second transaction that can itself fail or be ambiguous, so the column would be advisory at best, and its presence invites a later `WHERE outcome='refused'` re-enable bug. QUALITY-BAR/AGENTS forbid speculative features. If audit later needs it: nullable `outcome` with CHECK in (`accepted`,`refused`), set once by `UPDATE ... WHERE outcome IS NULL`, and the spend check stays existence-only (documented and tested: a `refused` row still refuses).

## 2. Ordering in `record_clean_scan` (authority_bridge.py:378-417)
1. Pre-spend, no row (all existing): type check L387; `_committed_claim` L389; registration lookup/`matches_scanner` L390-392 (restart lands here: `authority_denied`); dispatch check L394; `verified_scan_result` L396-401 (signature, binding, registry, expiry -> `invalid_argument`); `scan_expires_at` bound L403-405; build `ScanAttestation` L406-410.
2. In-memory pre-check under `_invocation_lock` (keep, see 6): check-and-add `invocation_id`.
3. **Spend**: `_spend_invocation(payload, dispatch_id, scanner_id)` (module-level seam so DB-free unit tests can monkeypatch) =
   `with transaction.atomic(durable=True): ScanResultInvocation.objects.create(...)` plus an `on_commit` confirm flag, matching L254-276/L425-434. `_command` (L48-66) already guarantees autocommit and no outer atomic, so `durable=True` cannot raise `RuntimeError` for nesting and the INSERT really commits at block exit. Catch `IntegrityError` **outside** the atomic block (inside it the transaction is aborted; Django rolls back on exit) and `raise ReleaseGateError('invalid_argument') from None`. Any other exception (OperationalError/InterfaceError on commit) propagates and `_command` maps it to `authority_denied` with no chained context (L59-66). Proceed only if the confirm flag is set.
4. Gate call L416-417, no DB inside. Its errors propagate unchanged.
5. (No outcome update in S1.)

Never log or chain the DB error: PostgreSQL's unique_violation DETAIL contains `Key (invocation_id)=(...)`.

## 3. Crash / failure matrix
| event | resulting state | same envelope usable again? | recovery for the legitimate upload |
|---|---|---|---|
| refusal in step 1 | no row, gate untouched | n/a (envelope never valid here) | controller error path (below) |
| crash/kill before INSERT commits | PG rolls back on backend exit: no row; gate untouched | yes, once, but gate was never called, so invariant holds; expiry bounds it to 120 s | same as below |
| ambiguous commit (connection lost during COMMIT) | row may or may not exist; caller gets `authority_denied`; gate not called | if committed: no (unique). If not: one later presentation may spend, still first gate call. In-process the memo also refuses it | same |
| spend committed, gate raises `unknown_dispatch`, `dispatch_invalidated`, `teardown_pending`, `scan_binding_mismatch` (incl. scanner not released, L393, or `clean_scan` already set, L395-396), `deadline_denied` (L403-418), `epoch_mismatch` (L384), `reconciliation_required` (L382) | row persists; gate `record.clean_scan` stays None (gate does **not** fence on these, unlike `release_stage`) | **no** (row; with unique dispatch_id, no other result for this dispatch either) | same |
| crash after spend commit, before gate | row persists; gate gone with process | no | same |
| restart within TTL | `_registrations`, `_used_invocations` and gate `_dispatches` all lost (L176-181; gate L244-251). `record_clean_scan` refuses at L391 (`authority_denied`) before spend. If the same scanner claim is **re-registered** (possible: `register_claim` L300-346 needs only `status=='processing'` + matching binding, and gate `duplicate_dispatch` L327 is in-memory) and re-released, replay hits the durable row -> `invalid_argument` | no | same |
| gate lost but bridge kept (or vice versa) | not separable in code: one bridge wraps one gate (L173-178); a new gate needs a new bridge | no | same |

**Recovery path, as it exists in code (verified by reading):** a `ReleaseGateError` raised from `record_clean_scan` inside the controller's `scanner.scan` escapes `_process` via `abort_errors` (service.py L327-328; bridge L203) and leaves the upload `processing` with the old `dispatch_id`. `start_scanner` requires `quarantined` (service.py L281-283), so **no new dispatch for the same upload is reachable** from that state; probe precedent ends such cases with `withdraw_upload` (postgres_probe.py L1141-1145, L1180-1182). The ADR-014 "new dispatch + new scan" path exists only when the controller fails with a *non-gate* exception: `FAIL_SCAN_OR_PARSE` -> `quarantined` -> `process_upload` mints a new dispatch (service.py L302-306, L288; probe L1298-1312, attempts cap 3). So refusal-after-spend is **recoverable only by withdraw + re-upload** under today's controllers. This is pre-existing (any gate error does it), not created by durable spend, but must be documented in S1 or the fixture controller should convert post-spend gate refusals to a scan failure. Decision needed; not decided here.

## 4. Concurrency
- PostgreSQL: a second INSERT on the same unique key waits for the first transaction's outcome (index-level wait, independent of READ COMMITTED, which is Django's PG default; no isolation is set in `backend/config/environment.py`), then raises `unique_violation` (23505 -> Django `IntegrityError`) if the first committed, or succeeds if it rolled back. Exactly one spend commits; the loser gets `invalid_argument` and never reaches the gate.
- Same process, two threads: `_thread` is thread-local (L39), so both may enter; the memo lock decides first; if bypassed, the DB decides as above (Django connections are per thread).
- Two bridges/processes on one DB: DB decides; memo irrelevant.
- Lock ordering: spend holds no gate lock and takes only the unique-index entry (no FK), and commits before the gate lock is taken. Gate callbacks (DB under gate lock) never touch this table. No hold-and-wait cycle, so no deadlock; if one ever appears, PG `deadlock_detected` -> refusal.

## 5. Retries
"Retry" = new dispatch (new `dispatch_id`, new scanner claim, new release) and a new controller scan with a new `invocation_id`. Re-presenting an envelope is never a retry: same invocation -> unique row; same dispatch with a new invocation -> unique `dispatch_id` (if adopted) and gate L395. An envelope from a previous dispatch fails binding before spend (unit test L826-831).

## 6. In-memory memo and the broker path
- **Keep `_used_invocations`** as a fast, fail-closed pre-check (add before the DB spend; never sufficient alone). Bound it: store `invocation_id -> expires_at` and drop entries past `expires_at + SKEW`. Existing unit tests L736-823 keep working.
- **`_process` must not spend.** It binds the envelope to its own dispatch and the durable one-use scanner/parser claims (unique `(dispatch_id, stage)`, models.py L131; `record_parser_claim`), calls `scanner.scan` once per dispatch (L316-318), and in the bridge flow the controller passes **the same envelope** that `record_clean_scan` already spent back to `_process` (probe L244-246). A durable spend in `_process` would refuse every legitimate bridge run. Replay into `_process` for another dispatch fails binding; for the same dispatch the parser claim is unique.

## 7. Migration and rollback
Forward: CreateModel + constraints. Reverse: `RunPython(noop, refuse_unexpired_reverse)` modelled on 0009 L6-14: on PostgreSQL `LOCK TABLE ... IN ACCESS EXCLUSIVE MODE`, then refuse if any row has `expires_at + SKEW > now()`. Reverse loses only expired spend history (harmless: those envelopes cannot verify). Safe rollback = code rolled back together with schema, after `MAX_TTL_SECONDS` (120) + `SKEW` since the last spend, or after all signers are stopped and that drain has elapsed. **A supervisor-epoch change is not sufficient**: the envelope does not bind the epoch, and a new bridge/gate can re-register the same dispatch (section 3). `SKEW` does not exist in code; propose `RESULT_CLOCK_SKEW_SECONDS` (value is a decision; UNVERIFIED).

## 8. Pruning
Delete only `expires_at < now() - SKEW`, using the same clock family as the verifier. Not needed for S1 (synthetic, tiny rows); defer with a tracked follow-up. Never prune by outcome or by dispatch state.

## 9. Tests
DB-free (pytest, monkeypatch `_spend_invocation`, `test_authority_bridge.py` `scan_bridge` fixture):
1. spend called exactly once, before the gate, with the right fields; every pre-spend refusal (BAD_CASES, late expiry, wrong dispatch, unknown registration) leaves spend uncalled.
2. spend raising IntegrityError -> `invalid_argument`, gate not called, no `__cause__`/`__context__`.
3. spend raising OperationalError (ambiguous) -> `authority_denied`, gate not called, memo still refuses re-presentation.
4. confirm flag false -> refusal, gate not called.
5. spend OK, gate raises each of the 7 codes -> code propagates; same envelope then refused without calling spend or gate again.
6. fresh bridge (simulated restart) with spend reporting duplicate -> refused (memo empty).
7. no secret logging: caplog and exception text contain no invocation_id, signature or key bytes.
8. memo pruning by expiry.

PostgreSQL probe (CI only; SQLite must not substitute; new stage name e.g. `scan-invocation-spend` added to `allowed_stages` and expected-name set; bump `count == 90` in `test_postgres_integration.py:98`):
1. `spend-survives-new-bridge-and-gate`: spend via bridge A, construct new gate+bridge B, re-register same claim, re-release scanner, replay -> `invalid_argument`, gate `clean_scan` None.
2. `spend-race-two-connections`: two threads (each own connection, `connection.close()` after) with a barrier, same envelope -> exactly one gate call, one row, loser `invalid_argument`. Plus a holding variant: thread 1 inserts inside an open transaction and waits; thread 2 blocks; thread 1 commits -> thread 2 refused; repeat with rollback -> thread 2 succeeds.
3. `spend-then-gate-refusal`: invalidate dispatch (and separately clean_scan already set, deadline) after spend -> row persists, replay refused, upload left `processing`, `withdraw_upload` recovers; non-gate failure path re-dispatches with a new invocation.
4. `ambiguous-commit`: patch `connection.commit` to (a) commit then raise OperationalError -> refusal, row present, replay refused; (b) raise before committing -> refusal, row absent, gate never called.
5. `unique-dispatch`: second distinct invocation for the same dispatch refused by DB.
6. `migration-reverse-guard`: reverse refused with unexpired row; allowed after rows expire (insert past-expiry rows directly).
7. constraint negatives: bad invocation_id/key_id format, empty scanner_id.

UNVERIFIED: actual PG behaviour (no local PostgreSQL); final envelope v3 field layout (in flight); SKEW value; whether `connection.commit` patching reproduces Django's atomic exit path exactly (check Django version's `Atomic.__exit__`).
