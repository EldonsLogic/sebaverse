# Account display synchronization — bounded client plan

Founder authorized continued recommended MVP/checkpoint work. A routed two-tab audit found that A's already-loaded lesson remains visible after B logs out and signs into another fake account. Backend ownership controls remain enforced. Evidence: evidence/account-session-sync-2026-12-21/audit-result.json. Requirements R023/R025/R067/R075. Threat: stale learner display on a shared browser; budget one bounded client unit and two correction cycles.

Entry: source2a88cf3 (draft PR70) passed six checks: actual PostgreSQL three tests including28 account cases/four nested HTTP checks, exact hint replay and owner-filtered fixture cleanup, plus16 separate UI groups/17 accessibility states. This unit changes only account client lifecycle and browser tests. Existing anonymous alpha, backend, schema, providers, dependencies, installs, spending, deployment, merges, native gates/pins/thresholds and phase holds remain.

## Protocol and recovery

Use a working in-memory BroadcastChannel with validated fixed logout-started/session-changed event names. Send no identity, token, permissions or learner data. Messages only invalidate local delivery epochs and clear view/source/retry/credentials; they never authenticate. Logout-started immediately hides peers in uncertain-logout mode. Confirmed logout/login triggers fresh bootstrap and server-authorized listing before display. Failed logout or revalidation stays hidden with retry/logout. If the channel is absent or fails, refuse this bounded account mode explicitly rather than silently using a focus-only fallback.

On pagehide, visibility loss or window blur, remove learner content from rendered/accessibility trees and invalidate request delivery. Coalesce repeated events. A private in-memory draft snapshot may retain only resource/progress UUID, revision and unsent selection/text/query. On pageshow (including persisted restoration), visibility return or focus, require fresh bootstrap and current owner-authorized progress GET or listing. Restore a draft only for the same freshly authorized progress and revision; never auto-submit it. Peer account-change messages clear the snapshot. Source panels and old retry intents are cleared at invalidation; exact same-epoch transport retries retain their original command IDs.

Use synchronous React flushing sparingly only at external lifecycle boundaries to remove content before a page may freeze, never in render/effects. Lifecycle notifications are not reliable on every mobile termination. Test handler behavior explicitly; claim actual bfcache restoration only when persisted=true is observed.

## Limits, acceptance and ownership

This gives prompt clearing and revalidation, not atomic authentication across tabs. Fetch abort does not guarantee cancellation of late Set-Cookie; concurrent login/logout ordering remains a documented limit. Existing server authority and real-account holds remain.

Required regressions: two same-context tabs and other-tab logout/login; clearing before delayed logout; late action/source/login/bootstrap responses; missed notification followed by focus; lifecycle restoration; failed bootstrap/progress recheck; duplicate events; unsupported/failed channel; draft retained only for unchanged authorized progress/revision; owner/revision change clearing; exact ordinary same-epoch retry. Check four RTL widths, keyboard/accessibility/contrast and new-state screenshots. Browser mocks remain distinct from actual HTTP/PostgreSQL evidence.

Root owns controller/catalogue and optional pure helper. A disjoint worker owns browser regressions. Independent plan/source/outcome review is required before accepting the unit. Opus OAuth was available on21December, but one bounded read-only/no-tools plan call timed out without advice. The authorized available reviewer accepted this narrowed plan and its limits. Implementation has not started.

Framework references read21December: [Broadcast Channel](https://developer.mozilla.org/en-US/docs/Web/API/Broadcast_Channel_API), [pagehide](https://developer.mozilla.org/en-US/docs/Web/API/Window/pagehide_event), [pageshow](https://developer.mozilla.org/en-US/docs/Web/API/Window/pageshow_event), [React flushSync](https://react.dev/reference/react-dom/flushSync). API guidance does not establish application correctness.
