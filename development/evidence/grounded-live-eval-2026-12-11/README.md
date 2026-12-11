# Authorized grounded evaluation runner — 11 December 2026

R062/R063/R067/R069/R070/R074. The founder explicitly authorized the isolated eight-case evaluation plan, up to USD 0.25 inside the existing USD 30 ceiling, preserving previous unknown holds and stopping on new uncertainty. This is a scoped phase exception, not a DEV-017/F5 pass or learner activation. No API key, actual evaluation request, home-ledger mutation or spend occurred during implementation/testing.

## Authorization and dispatch

A separately pinned grant permits only the frozen original synthetic pack. The original external-evaluation=false records are not changed. Before credentials, the runner verifies grant bytes, manifest and every frozen source file, prompt snapshot, provider/model/rate version and expiry. Model-visible requests exclude hidden answers, expected actions and internal task labels. There is no arbitrary provider, user text, content path or fallback in the CLI.

Requests are capped at 180 output tokens and 8,192 serialized bytes. The admission estimate uses byte count plus a 2,048-unit framing allowance: at published Haiku 4.5 standard rates the maximum estimate is 11,140 microUSD, under a 20,000-microUSD hold. This is an engineering estimate, not exact tokenization or a vendor billing cap. Native reported usage is priced independently; unreviewed dimensions, exceeded usage bounds or reservation overage stop new sends. Scope totals include failed and uncertain attempts. Historical unknown holds remain charged against the global limit.

## Durable scope and private replay

The shared ledger adds scoped reservations, an owner-only immutable baseline/grant and atomic expected attempt indices. Earlier legacy unknowns are explicitly pinned once. New held/unknown results block later calls and new scopes. Deleted/corrupt scope metadata cannot reset the allowance. Maximum eight attempts, USD 0.25 scope and USD 30/60-request global safety ceilings remain enforced. A started batch is not automatically resumed or retried.

Responses are bounded, checked for credential echoes throughout decoded keys/values, and saved privately before pricing or candidate validation. Files are exclusive, no-follow, owner-only and synced. Some failures cannot produce a receipt, and replay must refuse missing/corrupt data. Replay validates grant/case/request bindings and native usage without keys, network or settlement. Content-only replay never replaces a live timing outcome or promotes unresolved billing. Output reports contain model/rate/grant identifiers, token units, estimated cost, latency and explicit mechanical/operational/unknown/not-run denominators, not response text or provider request IDs.

The hidden-key CLI defaults to offline planning. A live invocation is still an operator action, not something the agent has performed. It checks eligibility before prompting, refuses echo fallback/noninteractive entry and removes a temporarily entered key from its own environment. No key is persisted or requested in chat. Private output stays outside public Git. Scope/accounting controls assume a trusted local host and filesystem; they do not account for unrelated clients/hosts or prove provider invoices.

## Review and limitations

The ledger worker owned operator_budget plus its tests; the runner worker owned grounded_live; root owned independent runner/CLI tests, integration and records; the reviewer was read-only. Review found expiry could move past a slow credential/ledger wait and cleanup could finish after a selected result. Monotonic timing now starts before those waits, per-case deadlines clamp to expiry, and cleanup time is checked before finalizing. Tests exercise slow key entry, reserve delay and late closure. Cancellation/deadlines remain cooperative; DNS/host/process hard termination is not proven.

Replay labels were corrected to separate content-only checks, uncertain billing and operational failures. Unreadable totals are unknown instead of zero after attempts. No educator or native-speaker approval, model quality floor, learning gain, comparative-provider result or production/minor-use clearance is claimed. A mechanical pass still needs semantic review on every case. The source pack is disclosed development data, not an independent held-out set.

## Dated vendor evidence and unknowns

First-party commercial terms state customers retain input rights and prohibit model training on API Customer Content, subject to their terms. Default API retention is up to 30 days with exceptions; account-specific settings/ZDR are not verified. Egypt appears on the supported-region list, subject to account/entity/physical-location conditions. These are vendor statements reviewed for this original synthetic experiment, not legal clearance or a conclusion about real-minor use:

- https://www.anthropic.com/legal/commercial-terms
- https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data
- https://www.anthropic.com/legal/supported-regions
- https://www.anthropic.com/legal/aup
- https://platform.claude.com/docs/en/about-claude/pricing

## Final preparation checks

Full backend: 1,900 passed, 15 skipped in 15.39 seconds. Tools: 195 passed in 4.726 seconds; its printed npm timeout is an intentional negative fixture. Independent combined scoped-ledger/runner/CLI suite: 124 passed, followed by a root reservation-expiry regression covered by the full run. The actual CLI default reported eight not run, zero attempted. Artifact/economics/foundation checks and exact new CI must be recorded separately. No browser/build rerun: no UI or dependency change.

Closing artifact, economics, foundation and whitespace checks all passed. Source hashes match the final tested files. Preparation is ready for the dependent draft PR and CI; actual operator execution is still not run.
