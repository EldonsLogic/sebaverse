# Synthetic authenticated resume — backend checkpoint

Founder authorized continued recommended MVP tasks/checkpoint decisions while unavailable, until the platform usage limit. This is a bounded synthetic local slice of DEV-008/DEV-013/DEV-014 (R023/R025/R057/R060/R067/R075). Existing real-learner, spending, deployment, phase-gate and per-PR merge restrictions remain. Threat: login/resume could expose another learner's state or erase assistance; budget one backend unit, independent reviews and two correction cycles before surfacing a genuine blocker.

## Result

Pre-provisioned fake learner A signs in, starts an authorized lesson, uses help/answers, logs out and signs in from another client/process to resume identical state. Fake learner B, another tenant, stale sessions and revoked grants cannot access A. The original 30-minute progress deadline does not renew on login/resume. Expired or generation-invalid attempts are terminal in this first slice; no reset/restart policy is invented. Signup, email and real-account activation are outside it.

## Existing components

Reuse pinned Django 5.2.20 authentication and database sessions; existing User/Tenant/Membership/Learner/guardian/consent/course/resource authority; complete alpha checkpoint and deterministic teaching core. A synthetic learner marker restricts the new mode to explicitly provisioned fixtures. Dedicated local/PostgreSQL opt-in settings/URLs stay separate from the anonymous alpha; require an environment secret and database configuration. No new package or native pin.

Owned progress rows contain UUID, learner/resource foreign keys, pinned lesson/version, authorization generation, core session ID, complete snapshot and original UTC expiry. One row per learner/lesson/version prevents another resource from creating a fresh attempt. The row UUID is a public identifier, never a credential. Its derived internal selector binds the snapshot; anonymous cookies/stores cannot address these separate rows.

## Reviewed orchestration

Extract only initial teaching-session construction from legacy start. New start_owned performs atomic create-or-resume inside one owned operation: return existing valid progress; create only when none exists. It does not call legacy start or substitute tokens silently. Legacy behavior stays unchanged.

A server-only ContextVar adapter selects store, fresh scope and durable revision allocation together. Reject nested/conflicting adapters; reset the token in finally. Codec restore/replay uses the adapter's currently authorized scope, not persisted flags. Validate snapshot against row UUID, learner/resource, lesson/version, generation, core session ID and original deadline.

Acquire the existing transaction advisory lock, then the canonical learner row, current actor/authority facts in fixed model/PK order, auth session and owned progress row. This preserves learner-before-consent ordering used by canonical withdrawal. Requery actor active status rather than trusting a cached request object. Reuse authorized_resource and require learner ownership/role, the synthetic marker and matching edition. Lock positive memberships/enrollment/entitlement/guardian/consent facts; recheck time-sensitive authority before returning/committing. Genuine concurrent withdrawal/generation tests must prove the fence.

Login/logout use Django rotation/flush and deliberate CSRF bootstrap. Account APIs require exact same origin, HttpOnly cookies and current authenticated synthetic owner. Rate limits are persistent, bounded and use generic failures. Logout removes auth access while retaining owner-qualified progress. Listing, resume and replay use the same current permission checks; no client role/tenant/consent claims or anonymous fallback.

## API and ownership

API surface: bootstrap; POST login/logout; authorized lesson/progress listing; POST start(resource); GET state/source(progress UUID); POST act/ask(progress UUID). No owned reset/restart route. Picker navigation does not mutate or erase saved progress.

Root owns the ContextVar/initial-construction extraction, account HTTP/settings and integration records. A disjoint worker owns synthetic marker/owned progress models, migration and owned store/authority adapter. A second worker owns real PostgreSQL HTTP-session fixtures/probe and negative tests. Independent plan/source/outcome review. Arabic UI follows backend runtime proof as a separate bounded unit.

## Required proof

Negative tests first: other actor/tenant/learner/resource, guessed ID, marker absent, inactive actor, revoked consent/entitlement, stale generation/version/source, copied snapshot and expired session. Verify CSRF/login fixation/logout invalidation, conflicting and concurrent starts/actions, rollback/commit failure, stable deadlines and no assistance/exposure reset. Actual isolated PostgreSQL uses fresh clients/processes through the existing gated CI runner; browser-mocked UI tests never substitute for that backend evidence. No host installation or real credentials are needed.

The available independent plan reviewer required the explicit owned-start path, complete adapter selection, row binding, lock order and terminal expiry/generation rules above. Opus CLI is signed out; use the previously authorized available reviewer without claiming Opus or human review.

Sources for established framework behavior: [Django authentication](https://docs.djangoproject.com/en/5.2/topics/auth/default/), [database sessions](https://docs.djangoproject.com/en/5.2/topics/http/sessions/), [CSRF](https://docs.djangoproject.com/en/5.2/ref/csrf/). These guide implementation; they do not prove this application's correctness or production clearance.
