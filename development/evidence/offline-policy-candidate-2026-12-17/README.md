# Offline policy candidate

DEV-017 scoped follow-up, R063/R068/R069. Threat: source-correct responses still answer in the wrong language or perform multiple reasoning steps for the learner. Budget: one candidate-only change, synthetic regression checks and independent review; no provider calls.

The candidate prepares requests separately from every frozen evaluator/version. It preserves the completed V4 model settings, sources, learner prompts and schema, while clarifying explicit response language for every action and one inferential task per hint. Refusals retain enough explanation to identify missing information. The builder neither rewrites saved responses nor attaches to the live CLI. Existing grants remain consumed; no new grant or automatic retry is created.

Acceptance: deterministic request snapshot; baseline/input immutability; explicit supported-language validation; unchanged schema/content/model settings outside the policy; no answer keys or private receipts in requests; original V4 freeze tests pass. Tests verify preparation contracts, not teaching improvement. All eight development cases have been inspected, so any future measurement on them is disclosed regression evidence, not a held-out quality estimate. Fresh evaluation design and authorization remain separate.

Two disjoint authors own candidate module and tests. Root owns records. Independent reviewer checks final policy and code. This candidate does not alter the current alpha, qualifying model roster, security gates or database image supply hold.

## Preparation measurements
Snapshot f785a63247533ee75f0fe339c5a0ede7adf917f01ac29e2e3bf2e5e166f55c84. Maximum serialized request 4,608 UTF-8 bytes with the measured JSON serializer; appended policy adds 784–795 bytes per request. These are byte counts, not token counts or measured billing. The candidate trades additional instruction context for an unproven quality improvement; no savings claimed. Root resilience run before final test-only additions: 609 passed. Final checks follow below.

## Offline policy candidate checkpoint — 17 December
Prepared a separate language/single-inference request builder, preserving completed V4 settings and all frozen requests/grants/results. Two disjoint authors plus independent read-only review; accepted with minor coverage gaps now covered. Root final resilience suite: 612 passed; author focused candidate/frozen V4: 14 passed. Document/economics/foundation and whitespace checks pass. Candidate is preview-only; no live CLI, grant, credential or app integration. Snapshot/byte overhead in evidence/offline-policy-candidate-2026-12-17/README.md. Next recommended decision: freeze this candidate for a separately bounded future diagnostic with fresh transfer cases; do not reuse the consumed grant or claim quality from preparation tests. No automatic dispatch.
