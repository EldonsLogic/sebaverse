# Grounded request contract v2 — offline proposal

This version prepares provider-enforced JSON Schema rather than relying on a plain instruction to return JSON. It keeps the same original synthetic v1 cases and strict local evaluator. It does not change v1 scores, responses, source rights, grant or live runner. There is no v2 dispatch code or execution grant.

The policy requests one small hint, no assessed final answer, no invented measurements, an explicit missing-information refusal, and no praise for work not shown. Text is limited by instruction to two short sentences and 45 words, in Egyptian Arabic or English as appropriate. These are teaching goals requiring semantic review, not guarantees from JSON Schema.

The proposed output ceiling is 384 tokens. A larger ceiling prevents premature truncation; the short-text policy aims to reduce actual verbosity. Neither improved quality nor token savings has been measured. The schema constrains action/text/citations and forbids extra object fields. It does not use unsupported string/numeric/array length constraints. Its shape is identical across cases so the provider may reuse a compiled grammar; no cache hit or latency improvement is assumed.

These source IDs/versions are application JSON references. The request does not enable Anthropic's native document-citation feature, which is incompatible with its structured output mode. References still need deterministic membership/version checks and semantic entailment review. Refusals and max-token termination can still yield incomplete or nonconforming output; the strict checker must retain those failures.

Official feature documentation inspected on 12 December 2026 states that JSON output uses `output_config.format`, is available for Haiku 4.5, adds an internal formatting prompt billed as input tokens, and may incur first-schema compilation latency:
https://platform.claude.com/docs/en/build-with-claude/structured-outputs

## Scope and next decision

`proposal.json` binds the original case pack to the new request snapshot. `manifest.json` pins the new builder/tests and unchanged v1 case/rubric files. A next experiment would test the combined repair—format, brevity/missing-data policy and output ceiling—not isolate a single causal change. These are disclosed development cases; success would not establish held-out quality or learning effectiveness.

Proposed execution: eight new calls, at most USD 0.25 inside the existing USD 30 aggregate ceiling, USD 0.02 holds, 384 output tokens, and unchanged 8,192-byte input bound plus a documented 2,048-unit framing estimate. At the reviewed Haiku 4.5 standard rates, the maximum planning estimate is 12,160 microUSD per request, under the 20,000 hold. This is not an exact tokenizer measurement or vendor hard billing cap. A proposed 45-second cooperative case deadline and 360-second batch limit allow initial schema compilation; no automatic retry.

The consumed v1 allowance cannot run v2. A new scoped execution decision, pinned grant and reviewed coordinator adaptation are required before any live call. All earlier holds and receipts must be preserved. No additional calls, model changes, learner UI activation, phase pass or spending are authorized by this proposal. First repair the request contract on the known model; a later matched comparison can assess a cheaper current model with its own price/settings review. Do not infer a winner from nominal rates.

## Separate bounded runner continuation

The original offline proposal and its manifest remain historical preparation. A separately pinned external-evaluation-grant.json plus execution-manifest.json now describe the founder-authorized bounded continuation: same original eight cases, Haiku4.5, maximum384 output, USD0.25 inside existing USD30 and no retries. Expiry is14December2026 00:00UTC. Actual runtime preparation/review and operator command are recorded in development/evidence/grounded-v2-runner-2026-12-12/README.md. This does not rewrite any v1 request or result, and does not activate the learner application. Do not dispatch before closing checks/review.
