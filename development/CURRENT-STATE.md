# Current development checkpoint

29 November 2026 · canonical `/Users/eldon/Documents/Sebaverse`. Actual clean starting `main` and fetched `origin/main`: `4087f0c85cc7f239d1145c304d34ce1a1e0bd3f4` (PR 13 merged). U29 handover first. See [ACTIVE-HANDOFF.md](ACTIVE-HANDOFF.md).

F0–F2 passed; F3 remains in progress. AUTH-016/018–021 provide tested offline publication preflight, retrieval/citations, grading/evidence, tutor-state and parent/privacy building blocks; these are not a connected application. AUTH-022 records 37 hosted PostgreSQL cases and 7/7 PR checks green; strict standard security policy is unchanged. No current-head hosted rerun is claimed.

The AUTH-017 local Arabic teaching demo is accepted with notes; both correction rounds are consumed. It provides one authored lesson, choices, hints, fresh practice and an honest summary, with no backend/model/storage. Started locally on 29 November at `http://127.0.0.1:5174/demo/index.html`; HTTP 200 observed. Availability lasts only while its process runs. No deployment or new browser acceptance claimed.

Remaining F3 blockers: qualified real scanner, one-source worker authority/ADR disposition, actual Arabic/bilingual extraction fidelity, and remaining runtime/storage/retention acceptance. Existing scanner candidate budgets are exhausted; database synthetic-CI permission does not transfer. Full F4 and later phases remain gated. No real child data, paid calls or public deployment.

Current work: reconcile stale handover; write a bounded worker-authority ADR amendment proposal and learner-visible delivery milestones. No production authority design adopted or runtime enabled. Independent documentation review: accepted with notes, corrected. Fresh checks: foundation 184/184; backend 788 passed, 1 PostgreSQL deselected; Django clean; diff check passed. No runtime/phase acceptance. Next: adopt or revise the reviewed authority disposition before worker implementation, and resolve exhausted scanner route separately. See [delivery milestones](DELIVERY-MILESTONES.md).
