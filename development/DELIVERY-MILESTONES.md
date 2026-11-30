# Delivery milestones — 29 November 2026

30 November update: the product has a tested foundation, isolated demonstration and a separately authorized connected local teaching alpha; it is not yet a released adaptive SaaS. There is no defensible overall completion percentage: task counts and test counts are not weighted delivery effort. Three foundation phases have passed; F3 is incomplete. Offline slices of later functionality do not pass those later phases.

| Milestone | What the founder can use | Current state / release conditions |
|---|---|---|
| Local teaching demonstration | Arabic lesson, guided choices, hint, fresh practice, summary/reset | Available locally; one authored deterministic lesson, no persistence or AI |
| Connected local teaching alpha | One authored lesson with real browser-to-Python grading, source checks, hint provenance and summary | AUTH-023 bounded synthetic, memory-only surface; [instructions](CONNECTED-ALPHA.md), actual acceptance in CURRENT-STATE |
| Safe curriculum intake | Submit an authorized synthetic PDF and inspect reviewed extracted content | F3: scanner qualification, worker release authority, fidelity and remaining exit checks outstanding |
| Connected tutoring session | Open reviewed content, answer, receive cited targeted feedback, record distinct assisted/independent evidence, view summary | Existing offline components need approved HTTP/UI/persistence integration and F3→F4 transition |
| AI-assisted tutoring alpha | Bounded adaptive conversation on authorized curriculum | Provider evaluation, usage receipts, spending permission and quality/privacy/safety gates required |
| Pilot | Authorized learners and guardians use supported content | Consent, content rights, operations and actual pilot readiness/authorization required |

Work toward the connected tutoring session through narrow end-to-end slices. Reuse the merged publication, retrieval, evidence, tutor-state and parent-summary contracts; do not rewrite them or restart stack research. Keep one reviewed authored curriculum for initial verification without making a subject an architectural dependency. Every phase still requires its actual exit tests and independent review.

Immediate sequence: (1) implement and qualify the selected worker-authority disposition (the deadline/keyless fixture alone does not qualify actual source release); (2) prepare the exact scanner recovery decision if no currently authorized route exists, with cost and unblock criteria; (3) qualify real ingestion/fidelity and close F3; (4) implement the connected F4 learning loop against the existing contracts. Do not silently bypass uploads, accept unsafe runtimes or start another exception-only feature stream.

No calendar estimate or number of sessions is established. Remaining scanner/runtime work has external dependencies. After a qualified ingestion run and F3 review, estimate the connected slice from named tasks and measured work rather than promise a launch date. Measure progress by usable learner outcomes, not pages of records.
