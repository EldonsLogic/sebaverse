# Synthetic same-process authority bridge

DEV-010, R040/R046, RISK-F3-004. This contract describes an internal authored-fixture experiment under AUTH-004. It does not enable an upload endpoint or qualify the production source-release fence. Current execution evidence and correction budget live in `development/evidence/synthetic-authority-bridge-2026-12-04.md`.

## Participants and ordering

A trusted fixture controller supplies one `ReleaseGate` and supervisor epoch to `SyntheticAuthorityBridge`. Registration reads a committed scanner stage claim and locks the actual upload using the existing quota → upload → learner order. It derives provenance, authority binding, and the deterministically selected qualifying consent and entitlement witnesses (`order_by('-expires_at', 'pk').first()`) from the database. Registration rejects any `DispatchDeadline` whose `expires_at` exceeds `min(consent_expires_at, entitlement_expires_at)` and pins both witness IDs and original expiry cutoffs on the registration snapshot. Registration releases database locks before entering the gate; a later release must recheck the snapshot, so registration alone grants no authority.

A stage release enters the existing gate, validates the persisted claim, scanner ancestry, current live upload, and the exact pinned consent and entitlement witnesses (same IDs, unchanged original expiry timestamps, still qualifying, and `checked_at < authority_cutoff`) against the original registration, commits its read transaction, then invokes a short capture callback while retaining the gate. Replacement, renewed, or competing witnesses cannot rescue or extend a dispatch whose pinned witness expired, was revoked, or was mutated in place. The callback must return exactly `True` and must not run scanner or parser computation. Fixture controllers run computation after the bridge returns. The original broker has already staged source bytes before this callback; this boundary proves authored recipient capture ordering and witness-pinned authority checks at the `authority_check` edge, not denial of broker reads or enforcement at the precise OS descriptor transfer / first-readability instant.

Wrapped `withdraw_consent` runs the existing canonical mutation under the same gate. Its commit callback succeeds only after the outermost database transaction commits. All dispatches on that gate are conservatively invalidated, including unrelated learners. Failed or ambiguous mutation follows existing reconciliation/fencing semantics; a failed operation is not an automatic reconciliation or a restored capability. New consent cannot revive an old registered snapshot.

Wrapped `withdraw_upload` separates upload withdrawal into a short database fence (`fence_withdrawal_in_tx`) and out-of-gate storage purge/settlement (`complete_withdrawal`). Only the short durable database fence runs inside `ReleaseGate.invalidate(object_id=str(upload_id), commit_check=...)`, selectively fencing dispatches for that upload while leaving unrelated uploads on the same gate live. Storage purge and `settle_withdrawal` execute strictly after the gate lock is released. Denied, failed or rolled-back fence attempts trigger `reconciliation_required` and fence matching dispatches for that `object_id` without mutating the database. An `authority_denied` failure during out-of-gate purge leaves the upload fenced in the database and invalidated on the gate until retry. See [`authority-invalidation-map.md`](authority-invalidation-map.md) for the full map of remaining unwrapped and ORM-only invalidation paths.

Bridge operations reject caller-owned transactions, manual autocommit disablement and same-thread callback reentry. Other threads may wait for a short capture, but must not wait for scanner or parser computation. Trusted callbacks must not call the underlying nonreentrant gate directly.

## Fixture provenance

The gate accepts a bounded ASCII parser provenance token while retaining the existing expected-eight shape, types, hashes, UUID and size/generation/PDF constraints. Native digital PDF, keyless transport and scanner/controller validators remain unchanged. An authored parser token is not a native parser identity or an approved native asset.

The exact three-field authored clean scan reply may become a gate attestation only through the trusted fixture controller, bound to its registered scanner/source snapshot and expiry. This is not signed native scanner verification. Durable claim rows remain immutable attempt accounting; an owner UUID is not authenticated worker identity.

## Remaining qualification

Direct canonical calls, existing unwrapped adapters, ORM/admin/SQL mutations, other authorization invalidators, other gate instances, processes and hosts are outside this boundary. Full production routing must address each bypass. Actual descriptor transfer, deadline at first readability, supervisor/epoch/key authentication, worker isolation and physical stop/erasure remain unqualified. Pending teardown records an obligation only.

The previous restricted-worker proof remains bound to its original staged source hashes. Changes to `release_gate.py` do not extend that proof to a new import closure. No privileged experiment or consumed trigger may be repeated under this contract. Native scanner/PDF fidelity, production retention and scheduling, full uploads and the F3 phase remain held.
