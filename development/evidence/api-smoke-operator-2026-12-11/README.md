# Operator API connection check — 11 December 2026

R062/R067/R070; continuation under the recorded USD30 aggregate Anthropic evaluation ceiling. Threat: accidental requests, leaked credentials or unrecorded charges during development. Budget: stdlib-only small CLI and offline tests, one implementation/review unit. No new dependencies, real key, API call, model response or spend. Default dry run was exercised; live mode was not.

## Scope and acceptance

A fixed generic “Reply exactly OK.” request to claude-haiku-4-5, max8 output tokens; no curriculum, learner data, tools or thinking. This is a connectivity/accounting test only, not a learning evaluation or qualified provider route. Scripted alpha remains unchanged.

Default command reads no key, ledger or socket. Only exact --live enables one request, without retries or fallback. A hidden TTY prompt is available when no environment key exists; non-TTY and echo fallback refuse. Invalid CLI arguments are sanitized. Price validity is checked before reading the key and again before dispatch. TLS uses the reviewed factory from unmerged #57. Fake connection factories are test fixtures only.

Before connect, a private local ledger reserves USD0.01. It records validated provider-native message ID, optional HTTP request ID, model, price version, token buckets and estimated microUSD; no key, prompt or raw reply. Known usage is accounted even if the reply is unexpected or late. Uncertain billing, unsupported dimensions or interrupted attempts remain held/unknown and block future calls. No reset or automatic retry exists. A missing initialized ledger or lock refuses rather than silently resetting. Atomic writes and a shared lock support process restart; this is not a tamper-proof financial system.

The shared path is derived from the OS user's home, not checkout/environment: on macOS ~/Library/Application Support/Sebaverse/provider-evaluation. USD30 and60 requests are ceilings for this tool on one host/OS user, not independent new allowances or a provider-account-wide cap. External calls/other hosts are not covered. Deleting both files/the whole directory can look like first use; no full first-use ancestor durability proof for sudden power loss. Do not delete/reset the directory; reconcile against provider billing.

## Price evidence and limits

Vendor pricing inspected 11 December: Haiku4.5 input USD1/M, output USD5/M, cache5m write USD1.25/M, read USD0.10/M. These are dated vendor claims, not invoices or proof of credits/model access. Version haiku4.5-20261211 refuses outside 11–18 December UTC. No cache is requested; unexpected cache usage must include an understood duration. Integer arithmetic rounds microUSD up. Usage is provider-reported, not independent billing proof.

References:
- https://platform.claude.com/docs/en/about-claude/pricing
- https://platform.claude.com/docs/en/api/messages
- https://platform.claude.com/docs/en/models/haiku-4-5/overview

Gemini remains inactive/free-tier-only; eligibility and data settings are unresolved. Full quality evaluation, content permissions, source validation and production dispatch remain future work. No account balance, real TLS exchange or actual API response schema has been tested here. Deadline/cleanup is cooperative with shrinking socket timeouts, not a hard process/DNS kill guarantee.

## Review and checks

Two concurrent workers owned the budget and its tests, and the response tests; root integrated runner/CLI and separate CLI tests. A separate read-only reviewer checked the final behavior. Corrections: outstanding holds block across restarts, explicit billable-field allowlist, separate message/HTTP IDs, shared OS-user path, exact CLI flags and reply, cache-duration refusal and price-before-key check. Final marker delta independently verified:37 ledger tests pass. Single-file-loss refusal is covered; simultaneous loss limitation above is explicit.

Full backend final:1717 passed/15 skipped in14.01s. The15 skips are not passes or native qualification. Focused operator tests:73 passed in independent review; final local run recorded below. No browser/build rerun: UI/runtime unchanged. All tests use fake credentials/connections; actual command only dry run. PR57 prerequisite head1ed5a593e69337bb68ccbdc860628d98ae4ef8be passed six actual CI checks. This unit CI must be verified on its published head.

## Operator use

From the feature branch, default (safe, no call):

    backend/.venv/bin/python tools/provider_connection_smoke.py

Optional one actual billed API request under the existing ceiling:

    backend/.venv/bin/python tools/provider_connection_smoke.py --live

The command prompts privately if needed. Never paste a key in chat, command arguments, Git or evidence. To inspect the local budget without an API request, use --status. On refusal, preserve the ledger and review the reason; do not retry/reset an unknown request. No live command has been run by the agent.

## Tested source hashes

- `backend/modules/providers/api_smoke.py`: `d97f0547fd929f376b9b79c778e175e8ecccb3c7ee999e10f0374ddb519de155`
- `backend/modules/providers/operator_budget.py`: `9cc952794e2c5d11c3b2168aa76dd5eea29c193641d7a0ac8da45ca34c509fcf`
- `tools/provider_connection_smoke.py`: `e9fb48ff9bb3f1b8602151286e4385434fbad43e7b7b2754c499e6094aa63b47`
- `backend/tests/resilience/test_api_smoke.py`: `8254eb63fe624937e9edc22368ac47a6046b8eb29178707fcac3c770893f7933`
- `backend/tests/resilience/test_operator_budget.py`: `16078b4489ca0e484a2ac2cce7c90db3379bf4e752f51ae15e5da7afec81552e`
- `backend/tests/resilience/test_provider_smoke_command.py`: `b96b2ea0ca92582f84b861c21345c3e4fe13cef8987d8baffa3c024bb2f911c6`

Final root verification: resilience311 passed in2.63s; tools195 passed in4.363s (printed npm timeout is an intentional negative fixture). validate_project, model_economics and check_foundation all exit0; git diff --check clean. Tools suite includes foundation negative fixtures. No migration or web change in this unit.

## Diagnostic correction

The original generic failure reason covered too many stages. Add fixed stage labels and a validated numeric HTTP status for non200 responses. Never expose response bodies, raw headers or exception values; do not release unresolved holds. Six synthetic negative cases cover400/401/429, invalid statuses and response-header timeout. Separate test author and read-only reviewer verified32 focused tests; full backend1723 passed/15 skipped in14.33s; tools195 passed; artifact/economics/foundation and whitespace checks pass. No real provider request or ledger reset was performed by this correction. CI on this delta must be checked after publication. The original hash list above identifies the original snapshot.

## Read-only access check

--check-access performs one authenticated GET /v1/models?limit=1, not a Messages inference request. Official endpoint inspected11December: https://platform.claude.com/docs/en/api/models . Fixed host/TLS verification, hidden key prompt, mutually exclusive CLI mode, no retry/redirect, response body/headers unread and no ledger import/access. Return only safe status/error categories. This diagnoses current access, not a historical billing outcome or model-specific generation permission. Agent ran only mocked tests, no real key/authenticated request. Separate test author15cases plus root2CLIcases; independent27focusedtests passed. Existing unknown holds remain intact. Cooperative socket timeout, no hard DNS/process-kill guarantee.

User command: backend/.venv/bin/python tools/provider_connection_smoke.py --check-access . Share only output JSON. No --live retry is implied.

Final access-check regression:1740 backend tests passed/15 skipped in14.27s; documentation/economics/foundation checks and git diff --check pass. No web/dependency/migration changes. New CI will run after push; no pass inferred.

## Explicit diagnostic retry allowance

Optional --live --retry-unknown-once is one new operator-selected request within the existing cap, not an automatic retry or new allowance. It requires exactly one existingunknownUSD0.01 hold and reserves a separateUSD0.01. Original record remains untouched. The second entry consumes this path permanently, even when the new result settles successfully; concurrent invocations admit one winner. Empty/held/settled/multiple entries, wrong original/new amount and nonboolean selection refuse. SameUSD30/60request ceiling and permission/data boundaries apply. Existing normal mode stays blocked until reconciliation. No real key/ledger/provider request by agent.

Separate worker added12 ledger cases and repeated concurrency10times; root added CLI/API wiring tests. Independent review found original hold amount was not checked; root added it and a regression. Final review/checks below. This amends the original no-manual-retry tool behavior explicitly; no automatic retries were added.

Final retry verification: independent99 focused tests pass after correction; root final full backend1758 passed/15 skipped in15.15s; tools195 passed in5.083s (npmtimeout is intentionalfixture). Document/economics/foundation and whitespace checks pass. No browser/dependency/migration changes. No real retry or ledger mutation by agent. CI on published delta must be inspected separately.

## Native schema compatibility — evidence, not a historical diagnosis

Official SDK Usage includes optional output_tokens_details, whose thinking_tokens are included in authoritative output_tokens. TextBlock includes nullable citations. Earlier strict fixtures omitted these supported forms. Correct parser to accept absent/null/exact validated breakdown and absent/null/empty citations. Add not_available no-geo sentinel only for already allowlistedHaiku4.5; US/fast/paid tiers/tool usage/unknown billable fields remain refused. Cache count explicitnull remains conservative refusal, not silentlyzero. No copied SDK code/dependency.

Primary references inspected11December:
- https://raw.githubusercontent.com/anthropics/anthropic-sdk-python/main/src/anthropic/types/usage.py
- https://raw.githubusercontent.com/anthropics/anthropic-sdk-python/main/src/anthropic/types/output_tokens_details.py
- https://raw.githubusercontent.com/anthropics/anthropic-sdk-python/main/src/anthropic/types/text_block.py
- https://platform.claude.com/docs/en/manage-claude/data-residency
- https://platform.claude.com/docs/en/manage-claude/usage-cost-api

The org-report sentinel documentation and fixed older-model pricing support the narrow inference, but no historical Messages body was saved. Therefore do not claim a particular field caused a previous failure or reconstruct a usage receipt. Added safe fixed validation_detail labels for future diagnosis. Root owns implementation and one redaction regression; test worker added compatibility cases, independent reviewer verified49 focusedtests pass. Existing holds, cap and retry consumption unchanged. No further provider request or new retry allowance.

Final schema correction verification:1774backend passed/15skipped in19.27s; independent49API tests passed. Artifact/economics/foundation checks pass; no web/build/dependency/migration change. No additional livecall, retryallowance or historical receipt reconstruction. Next requires a bounded execution choice before further inference verification.

## Authorized final verification and private replay

Founder explicitly chose the onefinalverification option after the attempt-budget checkpoint. SameUSD30 aggregate ceiling, thirdUSD0.01 reservation, fixedgenericprompt/max8output. Exactlytwo prior unknownUSD0.01entries are required, all stayunchanged. Transactionlock/singlethirdentry prevents duplicate or repeatedallowance; no reset or automaticretry.

Explicit --live --verify-schema-once saves parsed200JSON before usagevalidation to the private OSuser ledger directory, exclusive/no-follow/0600 and fsynced. Payloadnode/bytebounds apply. Every decodedstring/key and HTTPrequest-ID is checked for the fullcredential substring; credential echo refuses capture instead of writing it. Response/log/path notprinted or committed. Not everyfailure producesreceipt: HTTPnon200, malformed/truncatedJSON, oversizeddata, secret echo and filesystemerrors remainfailclosed. Private receipt is localhost evidence, not cryptographicvendorbilling proof.

--replay-last reads latestboundfile, validates reservation/model/wrapper/usage and emits only token/costsummary; no key/network/newrequest/settlement. It can support offline repair without further modelspend. Independent review found noblocker; response57tests, ledger73tests and CLI21tests use only temporaryfixtures/fakeconnections. Prior905a274 allsixGitHubchecks passed (skeleton48871314235/48871325575). No actualkey/API invocation by agent.

Final private-receipt preparation checks: full backend1810 passed/15skipped in16.18s; independent combined151tests passed in2.68s. Document/economics/foundation and whitespace checks pass. --help only executed, not --live/--verify-schema-once/--replay-last on actualledger. LatestCI must be checked separately; preceding905a274 sixchecks green.

## Bounded operator recovery continuation

Explicit founder testing continuation recorded inAPPROVALS. --diagnose-live prepares one newUSD0.01 reservation within the unchangedUSD30/60request cap, only for exactlythree previousunknownUSD0.01holds. Their rows remainuntouched; one fourthentry consumes the recovery allowance. Fixedgenericprompt/max8, mandatoryprivatecapture, no automaticretry and no ledgerreset. No agentkey/API invocation. Separateledgerworker87tests, responseworker61tests and rootCLI25tests pass; final review/checks follow. Actual operational details remain private outsideGit.

Final recovery verification: independent173focused tests passed in2.71s; rootfullbackend1832 passed/15skipped in14.34s. Artifact/economics/foundation/whitespace checks pass. No agentactualkey/providerrequest or realledger mutation. No web/dependency/migration changes. Publishcheckpoint then inspect newCI separately.
