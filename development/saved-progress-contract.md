# Synthetic local saved progress and restart recovery

Founder authorized complete lesson-state persistence and restart recovery on20December, preserving hints, summaries and replay history. This is a scoped synthetic-loopback slice of DEV-013/DEV-014, requirements R023/R025/R067/R075. It does not close their phase gates or authorize real learners/accounts/deployment/provider calls. Threat: a restart could erase assistance/exposure, replay an action or produce an incorrect summary. Budget one bounded storage unit, independent review and at most two correction cycles before a new decision.

## Design and ownership
Root owns explicit PostgreSQL store/model/reversible migration, service/settings integration and records. A disjoint worker owns the complete alpha checkpoint and tests; another owns real PostgreSQL subprocess/restart tests and the existing gated integration hook. Available independent plan reviewer accepted the bounded design with explicit constraints; this is not an Opus review. No new dependency, container workflow, native pin, security threshold or source-rights policy change.

The existing in-memory default stays available. Explicit local opt-in selects PostgreSQL; DB failure is unavailable rather than a fallback. The database stores only a hash of the opaque synthetic demo cookie and the complete bounded session snapshot, expiring at the original UTC deadline for process recovery and same-cookie operations. Explicitly starting a new lesson replaces the cookie and gets a fresh 30-minute deadline, preserving the existing behavior. Expired rows are unreadable and pruned by successful operations/reset; this prototype has no background retention worker. It retains at most20sessions. No raw tutor-question text is needed: ask receipts bind a digest. The current alpha remains fixture-scoped and does not gain real account authorization.

An operation acquires the existing process lock, then a bounded transaction-scoped PostgreSQL advisory lock. All state reads, pruning, start/navigation/reset/command/replay writes and durable revision allocation use that transaction. The response and replacement cookie are exposed only after commit. No process-local mutable mirror stands in for durable state. This simple serialized design fits the20session synthetic cap; production concurrency/performance is not inferred.

The outer checkpoint wraps the existing strict core codec and preserves pinned lesson identity/version, feedback/navigation, every AttemptEvidence field, command receipts, answer history, pending hints and tutor counters/reply. Resolve lesson content from the current registry; restore no scope flags or executable objects. Cross-check authored item/rubric/evidence/replay relationships, enforce strict schema/types/size, preserve source checks and original expiry.

## Acceptance
- Existing lessons/hints/grading/summary contracts and default-mode browser experience pass unchanged.
- Actual separate processes recover a hinted lesson and its final summary without losing assistance/exposure or duplicating replay history.
- Expired, corrupt, wrong-cookie, stale-version/source or denied-scope restore refuses. Source/consent checks in the synthetic profile are re-evaluated; this does not qualify real account permissions.
- Duplicate and concurrent commands settle once, conflicting reuse refuses, revisions remain allocated across processes and capacity is bounded.
- Write/commit failure rolls back checkpoint and replay state, including reset/navigation/replacement; no memory fallback. Reversible migration and genuine PostgreSQL startup/teardown remain gated by existing pre-use checks.
- Document exact tested snapshot, actual results and skipped/not-run tests; use an independent closing review. No saved-progress claim from codec/unit tests alone.

Current delivery is a backend synthetic persistence option. The8GBMac requires no local model or new database installation: real PostgreSQL proof runs in the already-authorized isolated CI. The normal local preview remains memory-based unless an explicitly qualified database is supplied.
