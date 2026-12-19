# Local server-controlled hint routing

Authority: founder “Continue” on 17 December after the concrete local synthetic prototype request; recorded in APPROVALS.md. Requirements: R068 quality-first routing, R069 deterministic help where code suffices; existing tutoring authority and assistance rules remain. This exception changes the local authored alpha only. No provider key/call, model admission, real learner, saved progress, upload or deployment is included.

Threat and effort: arbitrary question replies can over-help during an active assessment. One bounded service change, transition tests and independent review; original authored lesson text and core grading remain unchanged.

## Behavior

- Explanation-stage questions retain the scripted, scoped source-grounded responder and verified citations.
- A supported question on the active guided item consumes the next hint through the core request_hint transition and returns that authored text. The service determines item/version and eligibility; query text cannot choose a later hint.
- Question help and the Hint button share one ladder and cap. Unsupported/injection/off-lesson requests, no hint, or exhaustion return the existing boundary response without consuming a hint or adding tutor-assistance evidence.
- A supported question records both the actual hint and tutor interaction, so the summary uses hint_and_tutor. Explanation questions retain existing evidence treatment.
- Stale/conflicting commands, invalid live scope, source failure and final response failure cannot commit partial session state. Exact command replay does not consume a second hint.

## Evidence limits

The original hints are AI-reviewed authored demonstration content, not educator-approved. Their wording is unchanged; some contain multiple clauses or questions. This routing change establishes control over reveal order and assistance accounting, not a new claim that all authored hints satisfy the stricter evaluation rubric. The application still runs in scripted_offline mode; generated model explanations are not activated. The next model/app integration remains separately scoped.

Tests exercise real service/API transitions, ordered hints, shared quota, source/scope failure rollback, replay, exhausted/empty ladders and honest summaries. Browser checks exercise the restarted loopback app at 360/390/768/1440 widths. Results and exact checkpoint are recorded in ACTIVE-HANDOFF.md/WORK-LOG.md; no phase pass follows from local success. Database/image CI holds remain independent and unchanged.
