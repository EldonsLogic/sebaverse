# Durable learner journey: first bounded unit

Founder selected the proposed durable sign-in/lesson/return direction with “do the needful and let's move” on 19 December. The session-count range was a provisional planning estimate, not a release promise. A narrow first-release scope remains proposed: this continuation does not silently defer requirements or approve phase gates.

Observed foundation: identity and consent models, live access resolution, immutable learning events and a deterministic tutor state machine exist. The local teaching app still uses synthetic, process-memory sessions. It has no durable account/progress integration. Current PostgreSQL pre-use remains held: the exact BusyBox r32 URL returned HTTP404 on 19 December. No SQLite/localStorage substitute or unsafe runtime is adopted.

The Opus CLI reported signed-in but failed to renew its session, so no Opus review occurred. Founder explicitly selected an available reviewer for this checkpoint. Independent read-only plan advice accepted a checkpoint codec first and deferred ORM/transactional storage until separately reviewed runtime work can proceed.

## Unit contract

Requirements R023/R025/R067/R075, a scoped preparatory sub-slice of DEV-013/DEV-014; no phase advancement. Threat: resumed state could lose assistance, replay or version boundaries. Budget: one standalone codec, independent tests and review; no database, routes, migrations, app activation or external calls.

The internal server codec serializes existing TutorSession, EvidenceEvent and citation references into bounded, exact-schema versioned JSON. It preserves hints, exposure, cancellations, replay receipts and immutable evidence. No pickle, dynamic imports or model-written mastery. Decoder requires fresh server-derived scope plus expected session/objective/version; no authorization flags are persisted or restored. Unknown versions/fields, duplicate keys, invalid primitive types, non-finite numbers, invalid timestamps, inconsistent state and oversized collections fail explicitly without truncation.

Decoding checks structure and scope, not storage integrity. The future repository must admit only trusted server-written checkpoints and atomically bind evidence and command receipts. Do not expose checkpoint restoration to clients. Citation references require live source/rights revalidation before display/use. A codec round trip is not database durability or restart qualification.

Acceptance: round trips through representative actual tutor transitions; identical next-command and replay outcomes; assistance/exposure/ambiguous evidence preservation; scope/objective/session/policy mismatches rejected; malformed/duplicate-key/size/type/time boundaries; fixed non-disclosing errors. Original core, alpha and provider grants remain unchanged.

## Follow-up, not completed by this unit

Qualify the PostgreSQL supplier repair, then review actual append-only progress/checkpoint schema, transactional replay/rollback/concurrency, and identity-backed access. Sign-in and cross-session restoration remain unfinished until genuine runtime tests demonstrate them. No real learner, persistence activation, deployment or further paid model cohort is authorized here.

## 19 December — internal checkpoint codec ready

Prepared `backend/modules/tutoring/checkpoint.py` with independent tests: 74 codec cases plus seven existing tutor cases pass in root's focused run. The available advisor accepted the final source after valid itemless-guided and exposure-history fixes. This is strict internal serialization, not authenticated storage, durable account access or restart recovery. Existing tutor core, alpha, routes, settings and provider manifests are unchanged. Codec preserves assistance, exposure, replay, cancellations, events and reference versions; fresh scope and expected session/objective are required to decode.

No database schema, migration, file persistence, native image, account route or model call was activated. Root document/economics/foundation and whitespace checks pass. Next: run complete backend regression and record its real outcome. Exact BusyBox r35 group data-only assessment proposal is prepared and independently scoped; founder response remains pending, so no APKs were fetched or pins changed.

## 19 December — checkpoint codec closing verification

Source `ebed5337a7439e0d845d457b243a0d20c53dc8e4` passed root's full backend regression: 2,150 passed, 15 skipped. Focused codec: 74 passed; combined codec/core: 81 passed. The 15 skips do not establish PostgreSQL runtime acceptance. Independent available advisor accepted final source/tests after itemless-guided and exposure-history corrections. No existing core, UI, routes, database settings or provider source changed, so the preceding 184-browser result remains historical UI evidence rather than a new browser run.

This unit implements internal checkpoint serialization only. No account sign-in, saved progress, database restart or storage durability is claimed; the alpha still keeps sessions in memory. All old scopes/results/holds remain. Exact BusyBox r35 data-only assessment remains the recommended pending founder choice; no APK was downloaded, key changed, pin updated, native image run or security threshold weakened. Next: obtain that choice, perform only its bounded assessment if authorized, then prepare the separately reviewed PostgreSQL/schema/transactional integration. Reports: `work/durable-journey/backend-tests.txt`; contract and supplier proposal: `development/evidence/durable-journey-2026-12-19/`.
