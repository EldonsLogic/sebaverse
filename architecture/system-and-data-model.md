# Architecture and domain/data model — v1.0

Selected technical design under U11/U12. [Technical baseline](technical-baseline.md) supersedes the earlier framework comparison. Django/DRF + React/TypeScript/Vite + PostgreSQL + private object storage; subject-independent modular core with isolated parsing. At this v1 design snapshot no product schema/migration had executed; current bounded implementation evidence is recorded below and in development/CURRENT-STATE.md. Prior proposal remains in Git history.

## Conceptual entity map

![Domain entity map](data-map.svg)

```mermaid
erDiagram
 Tenant ||--o{ Membership : has
 User ||--o{ Membership : holds
 LearnerProfile ||--o{ GuardianRelationship : governed_by
 GuardianRelationship ||--o{ ConsentRecord : authorizes
 EducationSystem ||--o{ CurriculumSpecification : defines
 Subject ||--o{ SubjectProfileVersion : configures
 CurriculumSpecification ||--o{ CurriculumEditionVersion : versions
 CurriculumEditionVersion ||--o{ ObjectiveVersion : contains
 ObjectiveVersion }o--o{ ConceptVersion : reviewed_mapping
 ConceptVersion ||--o{ PrerequisiteEdge : connects
 CurriculumEditionVersion ||--o{ CollectionManifestVersion : sources
 CollectionManifestVersion }o--o{ MaterialVersion : includes
 MaterialVersion ||--|| RightsRecord : governed_by
 MaterialVersion ||--o{ Chunk : yields
 Chunk }o--|| IndexManifestVersion : indexed_in
 CurriculumEditionVersion ||--o{ CourseOffering : offered_as
 LearnerProfile ||--o{ Enrollment : studies
 CourseOffering ||--o{ Enrollment : admits
 Enrollment ||--o{ Entitlement : requires
 SubjectProfileVersion ||--o{ TutorSession : configures
 Enrollment ||--o{ TutorSession : scopes
 TutorSession ||--o{ TutorTurn : runs
 TutorTurn ||--o{ UsageReceipt : accounts
 ItemFamily ||--o{ ItemVersion : versions
 ItemVersion ||--|| RubricVersion : assessed_by
 TutorSession ||--o{ Attempt : records
 ItemVersion ||--o{ Attempt : answered_in
 Attempt ||--o{ EvidenceEvent : supports
 EvidenceEvent }o--|| KnowledgeProjection : projects_to
 LearnerProfile ||--o{ ReviewSchedule : schedules
 ReleaseManifest ||--o{ TutorTurn : pins
```

The diagram is conceptual, not a claim all relationships are 1:1 physical tables; rights and rubric can be separately versioned/reused. KnowledgeProjection is derived from many events and one event may affect several concept projections; an explicit projection-input link/cursor captures this mapping rather than a restrictive physical foreign key. Curriculum IDs remain nullable for genuinely custom materials, never falsely official. Shared approved content has publication audience records; learner-private content always retains its actual ownership scope.

## Aggregates and invariants

| Aggregate | Minimum fields / constraints |
|---|---|
| User / Tenant / Membership | Immutable ID, status, verified auth relations, locale; tenant role from server, never client or model |
| LearnerProfile | Actor distinct from learner; minimal age band and volunteered preferences; no inferred disability or permanent intelligence label |
| GuardianRelationship / ConsentRecord | Verified adult-child link, purpose/scope, policy version, recorded/revoked times, evidence reference; live checks for sensitive access |
| EducationSystem / Subject / Specification | Country/authority/qualification tags and identifiers; no fixed Egyptian/German enum in core |
| CurriculumEditionVersion / SubjectProfileVersion | Immutable version, status, provenance/reviewer, locale/capability schema; withdrawal overrides pinned session availability |
| ObjectiveVersion / ConceptVersion / Mapping / Edge | Many-to-many mapping, confidence/reviewer, edition and edge provenance; approved graph validation; no silent mastery equivalence |
| CollectionManifestVersion | Explicit source versions + audience; pinned session collection, not all uploads in account |
| MaterialVersion / RightsRecord | Original hash, owner, processing/display/derivative/distribution/training permissions, restrictions/expiry, source and reviewer; private is not public approval |
| ExtractionManifest / Chunk / IndexManifestVersion | Parser/model version, original + normalized text, page/bbox, quality, audience/ACL, embedding model/dimension/hash; no mixed embedding spaces |
| ItemFamily / ItemVersion / RubricVersion | Objectives, source, review state, answer key scope, valid variants, grader/profile version, exposure rules; keys excluded from tutor retrieval |
| Attempt / EvidenceEvent / CorrectionEvent | Learner/item/session IDs, occurrence/receipt times, response reference, assistance/exposure, grader/rubric, accepted score or pending status; unique event and command IDs |
| KnowledgeProjection / MisconceptionHypothesis | Learner/concept-version, evidence cursor, state/uncertainty, independent-family counts, contradictions and expiry; rebuildable, no LLM direct writes |
| ReviewSchedule / ReviewEvent | Due time, strategy/algorithm version, accepted recall result; independent of mastery projection |
| Session / Turn / StreamCheckpoint | Curriculum/profile/item/release versions, state/version, cancellation generation, bounded summary; validated block cursor, no hidden chain-of-thought storage |
| Enrollment / Entitlement | Learner/course/status + grant purpose, start/end, quotas; payment alone does not prove valid consent |
| UsageReservation / CallAttempt / UsageReceipt | Maximum reserve, provider attempt/request ID, actual input/output/cache/audio units, price version/currency, unknown/reconciled state; original units retained |
| PaymentEvent / Notification / Preference | Signed deduplicated payment event; recipient/purpose/channel opt-out; real external effects gated |
| Job / Outbox / AuditEvent | Schema version, scope generation, idempotency, lease/fence, status/retry/deadline; restricted payload/reference |
| ReleaseManifest / EvaluationRun / Incident / Appeal | Immutable lineage, fixture/rubric/model/policy versions, result/reviewer; raw child payload excluded from default evals/logs |

Foreign keys and unique/composite constraints enforce learner/course/edition consistency, not prompt instructions. Actor-owned sensitive records carry tenant/learner scope; global approved content uses explicit publication grants instead of fabricated learner ownership. Money uses integer minor units/decimal rates with currency, never binary floats; usage units remain exact integer/decimal by modality. Time stored UTC with occurrence and receipt separately; UI localizes. Sort replay deterministically by accepted sequence and event-time rules with tie-breaker; corrections append lineage before rebuilding, subject to privacy deletion requirements.

## Privacy, lifecycle and contracts

Contact/auth records, learning evidence, restricted safety/consent audit and routine operations telemetry have distinct access/retention purposes. Transcript/audio retention is not required for mastery projection; use minimal response/evidence references and authorized deletion. Export includes allowed source and curriculum/item/policy versions. Revocation blocks live access and cancels queued work before asynchronous deletion; backups restore deletion tombstones before access.

[API/event contracts](api-and-event-contracts.md) define idempotency, stale workers, cancellation and provider billing uncertainty. [Subject contracts](subject-and-curriculum-contracts.md) define adding subjects without core changes. [Deployment](deployment-and-delivery.md) defines roles/keys and migration rules. Database migrations are code tasks and must test both schema constraints and application authorization; the v1 conceptual map is not itself migration evidence.

## Bounded ingestion implementation record — 4 December 2026

`DispatchStageClaim` is an internal authored-broker attempt ledger linked to existing Upload and original uploader. It stores dispatch/stage, generated internal owner, generation pair, resource/quota/source/media/byte/scope snapshot and stage asset identity. Unique dispatch/stage prevents normal reissue; application inserts only and retains history across errors/retries/withdrawal. Additive migration 0009 refuses nonempty reversal. Claims commit before source/adapter I/O but confer no capability-release permission or launcher authentication. The explicit `SyntheticAuthorityBridge` composes real claim/live checks with short same-process authored capture and wrapped canonical consent withdrawal through the existing release gate. Computation remains outside the gate; conservative invalidation fences all dispatches on that gate. This does not cover broker staging, bypassing authority writers, other processes or native first readability. See the [bounded bridge contract](../workers/parser/synthetic-authority-bridge-contract.md). Explicit cleanup batches also order each committed target preparation under selective object invalidation; file purge, writer recovery and quota settlement remain outside the gate. The legacy cleanup command/default consumer is not globally rerouted. Explicit `process_upload` also gates its six broker DB transitions with durable commit/no-op witnesses, stage and pinned-authority checks; source read, engines, validation and manifest writer operations stay outside. Legacy default processing and other direct authority writers remain bypasses until routed or rejected. Explicit registration samples a gate-local revision before its database snapshot and compares it under insertion, so an intervening fence rejects late registration without pins. This is local ordering only and does not replace the live stage check or native qualification. [Contract](../workers/parser/durable-dispatch-claims-contract.md) · [Actual PostgreSQL evidence](../development/evidence/durable-dispatch-claims-runtime-review-2026-12-04.json).

This mapping is qualified only in disposable synthetic databases. Production retention/account-deletion policy for claim metadata is unresolved; protected references and spent history are not legal clearance to retain real learner data indefinitely. Universal authority invalidation and descriptor-readability fencing remain separate incomplete runtime work; no F3 pass or production schema deployment follows.
