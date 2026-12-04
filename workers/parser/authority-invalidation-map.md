# DEV-010 remaining live permission-revocation and authority-invalidation map

4 December 2026 · R040/R046 · RISK-F3-004 · source baseline `637877c` (stacked branch `antigravity/upload-withdrawal-authority-fence-2026-12-04`).

This note maps every live permission-revocation and ingestion-mutation path currently present in `backend/` against the minimum invalidator coverage in [`production-authority-proposal.md`](production-authority-proposal.md) (lines 29–36). It uses direct source inspection only; it grants no F3, native, scanner, storage, or deployment approval.

## 1. Summary of authority-invalidation coverage

| Category (proposal L31–34) | Existing code writer | Lock order | Bumps generation / fences DB | Routed through `SyntheticAuthorityBridge` / `ReleaseGate` |
| --- | --- | --- | --- | --- |
| Canonical consent withdrawal | `modules/identity/consent.py:35` `withdraw_consent` | `Learner` → `ConsentRecord` | `Learner.authorization_generation += 1`; creates `ConsentCleanupIntent` | Wrapped by `SyntheticAuthorityBridge.withdraw_consent` (`all_dispatches=True`). Direct unwrapped call still possible. |
| Upload withdrawal / deletion | `modules/ingestion/service.py:505` `withdraw` (`WithdrawalFence` L451, `fence_withdrawal_in_tx` L461, `complete_withdrawal` L484) | `UploadQuota` → `Upload` → `Learner` | `Upload.status='withdrawn'`, `Upload.generation += 1`; purges storage & settles | **Added in this unit:** wrapped by `SyntheticAuthorityBridge.withdraw_upload` (`object_id=str(upload_id)`, DB fence under gate, purge outside gate). Direct `service.withdraw` still possible. |
| Consent-cleanup upload fence | `modules/ingestion/cleanup.py:133` `_prepare_target` (`run_batch`, `run_consent_cleanup`) | `UploadQuota` → `Upload` → `Learner` → `ConsentCleanupIntent` | `Upload.status='withdrawn'`, `Upload.generation += 1`; settles withdrawal | Unwrapped (bypasses `ReleaseGate`). Only runs after a `ConsentCleanupIntent` exists. |
| Broker dispatch creation, drift withdrawal, retry, manifest commit | `modules/ingestion/service.py:178` `process` (`_continue_dispatch`, `record_scanner_claim`, `record_parser_claim`) | `UploadQuota` → `Upload` → `Learner` | `_continue_dispatch` sets `status='withdrawn'`, `generation += 1`; retries replace `dispatch_id` | Unwrapped (authored controllers currently drive `SyntheticAuthorityBridge` explicitly). |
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
| Timed-expiry witness pinning across a dispatch | `modules/access/service.py:9` `authorized_resource` (read-only) | None | Evaluates `now` dynamically; does **not** pin original qualifying consent/entitlement witness IDs or cutoffs | Gap remains: a replacement witness could satisfy a later `authorized_resource` call within the same dispatch (proposal L34). |

## 2. Bypass vectors verified in `backend/`

1. **Django admin:** Disabled (`django.contrib.admin` is not in `backend/config/settings.py:INSTALLED_APPS`; no `admin.py` or `admin/` route exists).
2. **HTTP write endpoints:** None exist (`backend/config/urls.py` exposes only GET endpoints: `csrf`, `resource_scope`, `health`, `ready`, and SPA shell).
3. **Management commands:** Only `run_consent_cleanup` exists (`backend/modules/ingestion/management/commands/run_consent_cleanup.py`), gated behind `LOCAL_MODE` + `CONSENT_CLEANUP_ENABLED`, calling `cleanup.run_batch`.
4. **Unwrapped service functions and direct ORM/SQL writes:** No Django signals (`pre_save`/`post_save`/`post_delete`), model `save()` hooks, or DB triggers guard raw ORM/SQL mutations. Direct calls to `identity.consent.withdraw_consent`, `ingestion.service.withdraw`, `ingestion.service.process`, and `ingestion.cleanup.run_batch` bypass `SyntheticAuthorityBridge` and `ReleaseGate`.

## 3. Sequenced path toward a complete upload authority fence

1. **Completed previously (`5406f19` / `637877c`):** `SyntheticAuthorityBridge.withdraw_consent` (canonical consent withdrawal → `all_dispatches=True` gate fence).
2. **This bounded unit (`antigravity/upload-withdrawal-authority-fence-2026-12-04`):** `SyntheticAuthorityBridge.withdraw_upload` — separates `service.withdraw` into `fence_withdrawal_in_tx` (short DB fence under `ReleaseGate.invalidate(object_id=str(upload_id))`) and `complete_withdrawal` (storage purge + `settle_withdrawal` strictly outside `ReleaseGate._lock`). Closes the upload-withdrawal TOCTOU window without adding schema migrations, dependencies, or changes to `release_gate.py`.
3. **Next bounded software units (before any production upload enablement):**
   - Pin original qualifying consent and entitlement witness cutoffs onto the dispatch/registration snapshot so replacement witnesses cannot extend a dispatch's deadline (proposal L34).
   - Route `cleanup._prepare_target` and broker `process()` stage/commit transitions through the same authority-gate boundary, or reject unwrapped direct calls in gated runtimes.
   - Introduce canonical service writers (bumping `Learner.authorization_generation` or invalidating affected dispatches through the gate) for every remaining authority mutation category in Section 1 before exposing any HTTP/admin/maintenance mutation path.
4. **Separate hardware/OS/policy holds (unchanged):** Native scanner/PDF qualification, real descriptor `SCM_RIGHTS` first-readability fence, strict transfer-time deadline, supervisor/peer/key authentication, cgroup v2 worker teardown, production retention/scheduling, and F3 exit remain held.
