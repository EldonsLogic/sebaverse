# DEV-010 durable authored-broker attempt ledger

3 December 2026. R040/R046, RISK-F3-004; AUTH-004 synthetic F3 scope. This is durable attempt bookkeeping, not permission to release a source, trusted peer authentication or proof of a complete live revocation fence. No native engine, descriptor, supervisor, registry or source-channel activation. Plan/budget: development/evidence/durable-dispatch-claims-2026-12-03.md.

## Commit and binding

The existing authored-fixture process path starts only at outer autocommit and keeps storage/adapter I/O outside transactions. In its existing dispatch-start transaction it generates a fresh dispatch and internal owner UUID, then inserts the scanner DispatchStageClaim before returning to read the source. Claim insertion failure rolls back dispatch start and prevents source/adapter I/O. Measured source byte count and hash must agree with the committed input before scanning.

After the existing exact clean fixture verdict and reviewed parser selection, the broker takes its existing lifecycle locks and rechecks current dispatch and live authority. It inserts the parser claim only if the original scanner object and persisted scanner row agree with the current upload binding and owner. Both claims commit before parser invocation. Binding snapshots include uploader, upload/resource/quota IDs, dispatch, upload and learner authorization generations, source hash/media/declared+stored bytes and a copied scope. Each stage records its authored asset ID. UUID owner is internal bookkeeping; it authenticates no launcher or external actor.

The table has a global unique dispatch/stage pair and known-stage, generation, size, media/hash and nonempty-asset checks. Normal application code only inserts; no deletion/update/reissue path is added. Ambiguous adapter failures, cancellation, withdrawal and retries leave committed rows spent. A retry gets fresh dispatch/owner IDs and retains earlier history. The parser helper is called only within the broker's live-checked transaction; it is not a standalone authorization service and must not become a source-release ticket.

## Migration and retention limits

Additive migration 0009 preserves existing uploads and leaves older uploads without inferred claims. Empty migration reversal is tested. Nonempty reversal takes a table lock through check/drop and refuses to destroy spent history. Existing manifest obligation reversal is still tested independently so the new guard cannot silently mask it. No fake migration, cleanup of claim rows to force a pass or SQLite substitute.

Claims here exist only in disposable authored databases. Production metadata retention, account-deletion handling and a legal erasure timetable are not approved. Upload/uploader references and claim history are protected from normal row deletion until a future reviewed lifecycle policy; no real users may be enabled on this evidence alone.

## Required evidence and open boundary

Portable manager fakes prove sequencing and comparison only. Actual PostgreSQL must prove committed rows visible from separate connections before I/O, unique concurrent single-winner behavior, constraints, failure/cancellation retention, owner/actor/binding/replay denial, superseded-dispatch preservation, live consent withdrawal/regrant denial, genuine SQL rollback, outer-transaction refusal and guarded schema reversal. Fresh existing pre-use checks must precede DB execution, then independent runtime review binds exact source and receipts.

Canonical consent withdrawal bumps learner generation, but other mutable authority witnesses can change and be restored without that bump. The ledger does not serialize all invalidators across final descriptor readability, pin every consent/entitlement witness, enforce expiry at handoff/commit or recover supervisor loss. Existing production authority and native/source-release gates remain held. Do not describe these claims as installed production safety, scanner qualification, upload readiness or F3 completion.

## Bounded runtime evidence — 4 December 2026

Exact repaired source aa98a0cd9e7a36c0627dbd86cc460de4c74e4e00 passed normal gated run 47212639264, with independent review of source/assertions/metadata/artifact/image and clean teardown. Real wrapper enforces 60 cases including six new groups; individual success names are captured, not separately logged. First fixture failure is preserved and both correction cycles used. [Runtime review](../../development/evidence/durable-dispatch-claims-runtime-review-2026-12-04.json). The non-authorizing and production-retention boundaries above remain unchanged.
