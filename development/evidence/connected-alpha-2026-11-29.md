# AUTH-023 connected local teaching alpha

29 November 2026 · U37 · bounded DEV-013/014 slice. Threat: client-written grades/state, source or scope leakage, cross-session mutation and misleading learning claims. Exposure fixed original synthetic lesson, loopback only. Budget two engineering days and at most two correction cycles. No provider/upload/DB/new dependency/real-user/deployment permission.

Root owns contract, approvals, task/roster/handovers and integration. Actual gpt-6.2-sol medium agents: launcher_core owns backend/teaching_alpha and backend/tests/teaching_alpha; launcher_tests owns web/alpha, web/src/teaching_alpha and web/vite.alpha.config.mjs; launcher_review owns tools/browser/alpha-smoke.mjs and evidence/connected-alpha-review-2026-11-29.md. Disjoint source ownership; reviewer independently examines production changes and root reviews authored test tooling. No commits/pushes by workers.

Implementation, tests and acceptance pending. Existing frontend-only demo, normal app/router/build, scanner/runtime holds and every full phase gate remain unchanged. No speculative mastery/retention or live AI claim.
