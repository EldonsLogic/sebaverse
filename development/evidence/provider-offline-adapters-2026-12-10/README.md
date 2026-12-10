# Offline provider adapter preparation — 10 December 2026

Requirements R062 (portable provider boundary), R067 (server authority), R070 (usage limits). The founder authorized the specific simulated-response implementation with “do the needful”. This is an isolated offline preparation unit; DEV-017/F5 and DEV-013/F4 remain unpassed.

Threat and budget: avoid accidental API content disclosure or spend and misleading usage accounting in a synthetic-only loopback stage. No new dependencies, credentials, network client, runtime activation or model evaluation. One bounded implementation unit, independent review and appropriate tests.

## Implemented boundary

`backend/modules/providers/offline.py` constructs bounded Claude Messages and Gemini generateContent request bodies and normalizes authored vendor-shaped responses. All receipts explicitly say `origin=simulated`. Model aliases are test configuration, not evidence of current account availability. Decoding does not establish factual correctness, grounding, safety, content export rights or consent to transmit.

`backend/modules/providers/offline_budget.py` is a single-process synthetic reservation ledger shared across providers. It serializes cap checks, refuses all repeated command identities, retains unknown billing exposure and settles each reservation once. Proven non-dispatch releases money but still consumes the attempt allowance. Usage over reservation is recorded and halts new reservations. It has no tariff calculation, provider dispatch, persistent storage, restart recovery or live billing reconciliation; a caller-provided settlement label is only a test harness assertion.

Existing provider mocks/contracts and the teaching alpha remain unchanged. No receipt is an invoice, benchmark or model-quality result. The original 24 evaluation cases remain historical/regression material; no new case has reached a model.

## Evidence and source scope

Official API references inspected on 10 December 2026:
- Anthropic Messages: https://platform.claude.com/docs/en/api/messages
- Gemini generateContent: https://ai.google.dev/api/generate-content

The live documentation can evolve. This unit deliberately supports only authored complete text-response envelopes; streaming, tools, thinking content and other modalities are not enabled. Account/model/terms/pricing verification remains necessary before live work. No SDK or upstream implementation code was copied.

## Ownership

Root: offline budget, its tests and records. `/root/provider_codecs`: pure codec file. `/root/provider_codec_tests`: independent codec tests. Final reviewer reads the integrated diff. Agents share no writable source files.

## Remaining live boundary

No keys needed yet. Any future live integration needs separately recorded provider/content rights, privacy mode, request/time/spend limits and versioned tariffs; secure key setup; real cancellation/deadline handling; durable or explicitly single-run budget lifecycle; session/authorization revalidation; output evidence review; and UI mode labeling. A supplied key alone authorizes none of these.

## Actual verification

- Focused tests after final correction: 52 passed.
- Full backend before final Gemini validation correction: 1470 passed, 15 skipped (11.84 s). Final full run is reported separately below.
- Artifact, economics and foundation checks passed; foundation negative-fixture suite: 14 passed.
- Independent `/root/offline_final_review`: one blocking gap reproduced (Gemini prompt safety block/tool usage accepted). Fixed with five regression cases; independent recheck requested. No budget correctness blockers.
- No UI or teaching-runtime code changed, so browser/build checks were not repeated. No live transport/cancellation, pricing, session integration, account terms or model quality was tested. All remain unimplemented/unrun, not passed.

## Final local result and re-review

Final full backend: 1475 passed, 15 skipped in 11.71 s, after the Gemini correction. Full tools unittest suite: 195 passed in 4.361 s; its printed npm-timeout failure record is an intentional mocked negative fixture (`test_npm_audit.py`), not an actual registry request failure. Focused provider/budget tests: 52 passed. `/root/offline_final_review` independently reran those 52 tests and verified both fixes with no remaining offline-scope blockers. Documentation/economics/foundation and 14 foundation fixture checks passed. No production phase gate changed. Remote CI will be checked against the committed snapshot; local results do not claim CI success.

Published as draft [PR #53](https://github.com/EldonsLogic/sebaverse/pull/53), code commit `d3cfb209d852fa4f62b4f42c8728c8936a40989c`, remote verified. Standard CI pending at the record checkpoint; query final PR head checks rather than assuming success.
