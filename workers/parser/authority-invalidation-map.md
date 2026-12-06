# DEV-010 remaining live permission-revocation and authority-invalidation map

5 December 2026 · R040/R046 · RISK-F3-004 · baseline `b404db1`, with the current registration-ordering unit tracked separately.

This note maps every live permission-revocation and ingestion-mutation path currently present in `backend/` against the minimum invalidator coverage in [`production-authority-proposal.md`](production-authority-proposal.md) (lines 29–36). It uses direct source inspection only; it grants no F3, native, scanner, storage, or deployment approval.

## 1. Summary of authority-invalidation coverage

| Category (proposal L31–34) | Existing code writer | Lock order | Bumps generation / fences DB | Routed through `SyntheticAuthorityBridge` / `ReleaseGate` |
| --- | --- | --- | --- | --- |
| Canonical consent withdrawal | `modules/identity/consent.py:35` `withdraw_consent` | `Learner` → `ConsentRecord` | `Learner.authorization_generation += 1`; creates `ConsentCleanupIntent` | Wrapped by `SyntheticAuthorityBridge.withdraw_consent` (`all_dispatches=True`). Direct unwrapped call still possible. |
| Upload withdrawal / deletion | `modules/ingestion/service.py:505` `withdraw` (`WithdrawalFence` L451, `fence_withdrawal_in_tx` L461, `complete_withdrawal` L484) | `UploadQuota` → `Upload` → `Learner` | `Upload.status='withdrawn'`, `Upload.generation += 1`; purges storage & settles | **Added in this unit:** wrapped by `SyntheticAuthorityBridge.withdraw_upload` (`object_id=str(upload_id)`, DB fence under gate, purge outside gate). Direct `service.withdraw` still possible. |
| Consent-cleanup upload fence | `modules/ingestion/cleanup.py:133` `_prepare_target` (`run_batch`, `run_consent_cleanup`) | `UploadQuota` → `Upload` → `Learner` → `ConsentCleanupIntent` | `Upload.status='withdrawn'`, `Upload.generation += 1`; settles withdrawal | Explicit `SyntheticAuthorityBridge.run_cleanup_batch` supplies a gated preparation callback; direct legacy `run_batch`, `_prepare_target` and management command remain unwrapped. Only runs after a `ConsentCleanupIntent` exists. |
| Broker dispatch creation, drift withdrawal, retry, manifest commit | `modules/ingestion/service.py:178` `process` (`_continue_dispatch`, `record_scanner_claim`, `record_parser_claim`) | `UploadQuota` → `Upload` → `Learner` | `_continue_dispatch` sets `status='withdrawn'`, `generation += 1`; retries replace `dispatch_id` | Explicit `SyntheticAuthorityBridge.process_upload` accepted at source188b3db spans six short DB boundaries; legacy `service.process` stays unwrapped. Authored adapter controllers still register/release/attest explicitly. |
| Tutoring job cancellation / lease expiry / reconciliation | `modules/operations/service.py:148,158,194` `recover_expired`, `cancel`, `reconcile_not_billed` | `Budget` → `Job` → `Learner` (→ `Attempt`) | `Job.fence += 1` (separate tutoring `Job` domain, not upload `DispatchStageClaim`) | Separate domain; checks `Learner.authorization_generation`. |
| Consent grant creation / replacement / expiry mutation | **None** (ORM `ConsentRecord` only) | — | No service writer | Unbridged; no model signals or DB triggers. |
| Actor or learner disablement | **None** (ORM `User.is_active`, `Learner.active` only) | — | No service writer | Unbridged; checked at live read (`authorized_resource`). |
| Tenant activation change | **None** (ORM `Tenant.active` only) | — | No service writer | Unbridged; checked at live read. |
| Membership & role change | **None** (ORM `Membership.active`, `role`, `tenant` only) | — | No service writer | Unbridged; checked at live read. |
| Guardian relationship verification / revocation (incl. supporting guardians) | **None** (ORM `GuardianRelationship` only) | — | No service writer | Unbridged; checked at live read. |
| Teacher assignment change | **None** (ORM `TeacherAssignment.active` only) | — | No service writer | Unbridged; checked at live read. |
| Enrollment & entitlement change / revocation / units | **None** (ORM `Enrollment`, `Entitlement` only) | — | No service writer | Unbridged; checked at live read. |
| Course & curriculum edition activation / version drift | **None** (ORM `Course.*` only; `curriculum/` is DB-free validation) | — | No service writer | Unbridged; checked at live read. |
| Scoped resource purpose / kind / active / edition change | **None** (ORM `ScopedResource.*` only) | — | No service writer | Unbridged; checked at live read. |
| Timed-expiry witness pinning across a dispatch | `modules/access/service.py` `authorized_witnesses` + `modules/ingestion/authority_bridge.py` (`register_claim`, `release_stage`) | `UploadQuota` → `Upload` → `Learner` (→ `DispatchStageClaim`) | Pins original qualifying `ConsentRecord` and `Entitlement` IDs and original `expires_at` cutoffs; rejects overlong `DispatchDeadline`, replacement witnesses, competing-witness failover, and in-place expiry extension | **Added in `antigravity/timed-expiry-witness-pinning-2026-12-04`:** enforced at `register_claim` and `release_stage` `authority_check` under `ReleaseGate._lock`. Distinct from OS descriptor transfer / first-readability instant enforcement (remains held). |

## 2. Bypass vectors verified in `backend/`

1. **Django admin:** Disabled (`django.contrib.admin` is not in `backend/config/settings.py:INSTALLED_APPS`; no `admin.py` or `admin/` route exists).
2. **HTTP write endpoints:** None exist (`backend/config/urls.py` exposes only GET endpoints: `csrf`, `resource_scope`, `health`, `ready`, and SPA shell).
3. **Management commands:** Only `run_consent_cleanup` exists (`backend/modules/ingestion/management/commands/run_consent_cleanup.py`), gated behind `LOCAL_MODE` + `CONSENT_CLEANUP_ENABLED`, calling `cleanup.run_batch`.
4. **Unwrapped service functions and direct ORM/SQL writes:** No Django signals (`pre_save`/`post_save`/`post_delete`), model `save()` hooks, or DB triggers guard raw ORM/SQL mutations. Direct calls to `identity.consent.withdraw_consent`, `ingestion.service.withdraw`, `ingestion.service.process`, and `ingestion.cleanup.run_batch` bypass `SyntheticAuthorityBridge` and `ReleaseGate`.

## 3. Sequenced path toward a complete upload authority fence

1. **Completed previously (`5406f19` / `637877c`):** `SyntheticAuthorityBridge.withdraw_consent` (canonical consent withdrawal → `all_dispatches=True` gate fence).
2. **Completed (`1201db3` / `a7ba22d`, draft PR #28):** `SyntheticAuthorityBridge.withdraw_upload` — separates `service.withdraw` into `fence_withdrawal_in_tx` (short DB fence under `ReleaseGate.invalidate(object_id=str(upload_id))`) and `complete_withdrawal` (storage purge + `settle_withdrawal` strictly outside `ReleaseGate._lock`).
3. **Completed prior witness unit (`a920153`, PR #29):** Pin original qualifying consent and entitlement witness IDs and original `expires_at` cutoffs onto the dispatch registration (`authorized_witnesses` + `PinnedWitnesses`), rejecting overlong `DispatchDeadline`, replacement/renewed witnesses, competing-witness failover, and in-place expiry extension at `register_claim` and `release_stage` (`authority_check`). Distinct from enforcement at the OS descriptor transfer / first-readability instant.
4. **Next bounded software units (before any production upload enablement):**
   - Explicit cleanup target preparation accepted at source65e61997 uses `run_cleanup_batch`; direct legacy and management-command paths remain unwrapped. Explicit broker `process_upload` accepted at source188b3db spans six DB boundaries; the legacy default still needs rejection or routing before any globally gated runtime.
   - Introduce canonical service writers (bumping `Learner.authorization_generation` or invalidating affected dispatches through the gate) for every remaining authority mutation category in Section 1 before exposing any HTTP/admin/maintenance mutation path.
5. **Separate hardware/OS/policy holds (unchanged):** Native scanner/PDF qualification, real descriptor `SCM_RIGHTS` first-readability fence, strict transfer-time deadline, supervisor/peer/key authentication, cgroup v2 worker teardown, production retention/scheduling, and F3 exit remain held.

## 4. Current bounded ordering correction

Registration revision is sampled before the bridge DB snapshot and compared under final gate insertion, closing the local snapshot→registration invalidation ordering gap. It does not replace stage live checks or qualify other processes. The existing source ledger and accepted cleanup/broker proofs remain separate. Test and acceptance status: [registration authority fence](../../development/evidence/registration-authority-fence-2026-12-05.md).

Native recovery remains a separate scoped decision: current recorded scanner hold is [Fedora source rights disposition](../../development/evidence/fedora-source-rights-disposition-2026-12-01.md), and current PDF component hold is [independent review](component-independent-review.md) with direct-candidate.json disabled. Do not reuse exhausted assessment budgets or treat these local software fixes as native enablement.


> Correction note (6 Dec 2026): the public legacy `service.process` described here was removed; see development/evidence/ingestion-remove-legacy-process-2026-12-06.md. The findings above are preserved unchanged.
