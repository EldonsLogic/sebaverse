# Simulated HTTP exchange preparation — 10 December 2026

Requirements R062/R067/R070. Founder requested continuation after PR #53. This bounded unit extends offline preparation only; no API sends, credentials, live transport factory, paid budget, runtime or UI activation, deployment or F4/F5 transition. Threat/budget: accidental dispatch and unbounded/ambiguous network outcomes in a synthetic no-user stage; one small implementation/review unit, no new dependencies.

## Boundary

The exchange requires an explicitly injected connection factory, with no socket/default HTTPS factory or key loader. The default refuses. Tests inject local fake connections and authored byte responses. The module prepares POST paths for the exact selected provider, bounds request/response sizes, rejects redirects/non-success codes, parses strict JSON and closes connections on all paths. It has no authentication headers and cannot by itself make an authenticated API call. Injecting arbitrary application code is a trusted test seam, not a security boundary against hostile code in the process.

A total monotonic deadline is checked around each operation and remaining socket time is reduced before each operation. Cancellation is cooperative between operations. This does not establish a hard wall-clock kill for DNS, a malicious/blocking connection factory, repeated internal reads in an HTTP implementation, or an uncooperative synchronous call. Real execution remains gated and needs a separately verified bounded network implementation.

Once request transmission is attempted, exceptions/cancellation/timeouts conservatively carry unknown billing. Pre-dispatch failure is not billed. Receiving valid JSON or HTTP 200 does not establish a supported tutor response, safe output, actual model usage or billing accuracy. No retries or fallback provider routing.

## Sources inspected

Official Python 3.12 references inspected 10 December:
- https://docs.python.org/3.12/library/http.client.html
- https://docs.python.org/3.12/library/json.html

No upstream implementation copied. Existing Claude/Gemini codecs remain synthetic; exact provider/model/account terms and live response compatibility still need separate verification.

## Ownership and review

`/root/transport_engine` owns only the exchange module. `/root/transport_tests` owns only its tests. Root integrates records and verifies final changes; a separate read-only reviewer examines the integrated source. `.claude/` remains unrelated untracked material.

## Dependency and next boundary

This branch extends unmerged draft PR #53. Publish as a dependent PR, not as if the prerequisite were on main. Keep both unmerged. Pricing, shared durable accounting, authenticated transport, provider content rights and safe secret setup, session/state revalidation, live evaluation scope and budget remain separate work. No actual model ran, and learner-visible capability is unchanged.

## Actual final verification

Final backend: 1516 passed, 15 skipped in 11.37 s. Resilience suite: 118 passed. Independent final review reran the 41 new transport/composition tests successfully. Full tools suite: 195 passed (4.388 s); its printed npm-timeout record is an intentional negative fixture. Document/economics/foundation checks and 14 negative foundation fixtures passed.

Initial independent review reproduced success after cleanup crossed the deadline. Root moved success publication after cleanup and rechecked cancellation/deadline, adding two regression cases. Independent `/root/transport_final_audit` verified the final correction and composition tests: no remaining blocker for simulated scope. Earlier full run 1514/15 preceded this correction and is superseded by 1516/15.

No browser or build suite repeated: there are no web, service or teaching-runtime changes. No sockets, secrets, live provider receipts, live billing, account terms or model quality tested. CI status must be read for the published head; local tests are not CI results.

Publication: [draft PR #54](https://github.com/EldonsLogic/sebaverse/pull/54) depends on #53. Code snapshot `8ecc8a4be3f902b481d3355ad10326a81e2ac047` verified on origin. CI pending when recorded; query actual final head for result.
