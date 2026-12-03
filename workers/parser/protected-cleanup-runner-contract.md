# DEV-010 opt-in protected-store consent cleanup

3 December 2026. R040/R046, RISK-F3-005; authored synthetic implementation/tests under AUTH-004/AUTH-015. This extends the legacy/default command contract without enabling production use or a scheduler. Threat and two-correction budget are in development/evidence/protected-cleanup-2026-12-03.md. No new dependency, native asset, schema, model/provider call or paid service.

## Entry and storage binding

The existing run_consent_cleanup command stays local-only and disabled by default. It accepts no root, scope, learner, intent, retry, batch or writer-mode arguments. Existing fixture database/routing checks remain. CONSENT_CLEANUP_PROTECTED_STORE_ENABLED must be the exact boolean True to select protected support; absent/False keeps the old protected-mode/marker refusal. Ambiguous values and opt-in on an unprotected adapter fail closed. The configured adapter must be the exact existing PrivateObjects instance with writer_recovery=True and a previously initialized captured namespace/root. The command must not initialize or repair storage, create files/stripes/namespaces, change permissions or adopt a fresh replacement namespace.

Walk/open the existing private root without following symlinks, require owner and mode 0700 and named/opened identity agreement. For protected mode, validate the existing marker and captured namespace/root against that same directory before selecting any database work. Reuse the existing storage namespace/root validator and recheck it during every guard acquisition. Missing, malformed, replaced or mismatched state is not authority to purge.

Keep the checked directory descriptor open throughout all batches. Existing storage methods receive a borrowed directory= descriptor, never close it, and never reopen store.root for those operations. Pathname replacement after validation cannot redirect an operation: it may continue against the pinned original directory or fail, but must never delete replacement-directory files or credit an unconfirmed purge. Preflight replacement of the captured root is rejected. Existing callers without a borrowed descriptor keep their established behavior.

## Closure and settlement

The legacy adapter retains its plain purge-only surface. The protected consumer view provides writer_recovery=True and delegates closed_writer, closed_manifest_writer and purge_confirmed to existing PrivateObjects protocols using the checked descriptor. It does not implement a new locking scheme or expose arbitrary store paths through command arguments. Even an upload without a persisted binding must use guarded purge, not raw _purge_confirmed, in protected mode.

The existing cleanup consumer owns target scope/cutoff, current lease, lock order, irreversible withdrawal fencing, rechecks, retries and settlement. Source and manifest closure acquire the existing exclusive nonblocking stripe guard, verify committed bindings/namespace/root, remove only their known object names, fsync and confirm absence before credit. For persisted source/manifest bindings, stripe replacement is detected against the committed identity; missing/unsafe stripes and substitution during acquisition fail closed. An unbound target has no persisted historical stripe identity: it uses the existing current exclusive guard and namespace/root checks, without claiming detection of every prior same-UID valid-stripe replacement. A live writer, binding drift, unavailable lock, purge failure, failed sync or stale lease cannot produce a refund. No manual accounting, automatic blocked-intent reopening or source/manifest protocol replacement.

Four batches of 25 targets remain the fixed maximum per invocation, with the same count-only summary and fixed errors. Database/filesystem calls can block; this does not qualify process supervision, installed scheduling, production durability/backups or retention metadata/timetables.

## Required evidence

Portable negatives must preserve old defaults and prove strict opt-in, borrowed-FD lifetime, namespace/root/binding/stripe drift, guarded unbound purge, source/manifest held locks, replacement-directory safety and failed-sync no-success behavior. Actual PostgreSQL tests must invoke the real command/consumer/ORM for current protected obligations, retain charge while a writer is held, complete once after closure on a later normal invocation, preserve post-regrant/other-cohort files and charges, and avoid a second refund on replay. Keep the earlier 49-case probe baseline and legacy refusal cases; new positive fixtures explicitly opt in.

Preparation review and passing portable tests are not actual PostgreSQL acceptance. Existing synthetic CI must freshly clear the exact database image before execution; independent actual evidence review binds source/receipts. Scanner, native PDF fidelity, live source authority/revocation, full retention/scheduling, uploads, real users and F3 remain unqualified until their own gates pass.

## Recorded bounded runtime evidence

Exact source bfa5bc340aac90140b61d47fe52904c67f3f815d passed actual synthetic CI run47165719051 with independent review. The wrapper enforces54 ingestion cases including five current protected-command groups; fresh pre-use gate and exact-image import preceded DB execution, and teardown passed. See [runtime review](../../development/evidence/protected-cleanup-runtime-review-2026-12-03.json) and [task evidence](../../development/evidence/protected-cleanup-2026-12-03.md). This is manual local synthetic qualification only; defaults remain disabled and the broader limits above remain open.
