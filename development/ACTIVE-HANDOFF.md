# Active handoff — 11 December 2026

## Operator connection-check unit — 11 December
PR #57 authenticated factory code `1ed5a593e69337bb68ccbdc860628d98ae4ef8be` passed all six CI checks; still unmerged. New branch `codex/api-smoke-operator-2026-12-11` adds a dry-run-default, explicit --live one-request Anthropic check and private per-OS-user persistent evaluation budget. Root owns api_smoke.py/tools command/CLI tests/records; operator_eval_budget owns local ledger/tests; api_smoke_tests owns response tests; reviewer independent. All source ownership now released to root for integration.

No real key or provider request has run. The only actual command executed was default dry run. This tool sends only “Reply exactly OK.”, max 8 output tokens, reserves USD0.01 durably before send; known native usage settles against the reviewed Haiku4.5 rates. USD30 aggregate and60-request safety ceiling, one outstanding request; held/unknown blocks after crash, no reset API. Shared OS-user directory across checkouts, not a provider-account-wide/multi-host cap. Unknown billable fields fail closed.

The operator's explicit --live invocation may consume the already approved evaluation budget; the agent has not invoked it. Hidden TTY input temporarily populates only the CLI process environment; warning/fallback echo refuses. No child data/curriculum transmitted. Actual source rights review for tutoring content, full quality evaluation and production authority remain separate.

Next: finish final checks, commit/push this unit and open a draft PR targeting #57; inspect actual CI before reporting it green. No merge authorization. See evidence/api-smoke-operator-2026-12-11/README.md for acceptance, tests and remaining limits. The earlier authenticated-factory unit is preserved in Git and evidence/provider-authentication-2026-12-11/.

## Safe API diagnostics follow-up

Expose fixed failure stages and validated numeric HTTP status without raw response bodies, headers or exception strings. Non200 remains unresolved billing; existing hold/refusal behavior unchanged. Root owns source, separate worker owns six added tests; independent review verified32 focused tests. Full backend1723/15, tools195 and document checks pass. PR58 original head3a0c636 all6CIpass; inspect correction CI after push. Private operational details remain outside public Git. No API request or accounting reset by this change.

## Read-only API access diagnostic

Added explicit --check-access: one authenticated GET /v1/models?limit=1 using hidden TTY input, verified TLS, no request/response body, no inference or ledger access. Only safe numeric HTTP status/error category emitted. New module and CLI/tests independently reviewed,27focusedtests passed. Root has not invoked a real authenticated check. User may run backend/.venv/bin/python tools/provider_connection_smoke.py --check-access and share only the resulting JSON. No existing budget record reset or runtime change.

## Explicit one-time diagnostic retry

Added optional --live --retry-unknown-once within the existing evaluation ceiling. Allows one new10000-microUSD reservation only when the ledger has exactly one unknown10000 hold. Preserves original hold, same30USD/60-request cap; transaction locking and second entry make allowance single-use. No automatic retry, reset or historical billing claim. Root owns implementation/CLI+integrationtests; separate worker owns ledger tests, independent review. No actual provider request/ledger mutation by agent. Next operator output should be safe JSON only.

## Native response compatibility correction

Accept documented optional output_tokens_details (inclusive subset, not additional billed tokens), Haiku4.5 no-geo sentinel and null/empty text citations. Reject malformed breakdown/US/fast/premium/unknown billable fields. Added fixed validation_detail codes without raw bodies/exception values. Independent49 focused tests pass. Exact previous response was not retained; no historical cause/charge claim or ledger settlement. No further live requests or retry allowance added. Preserve unresolved holds; existing one-time allowance remains consumed when used. Next: review final CI and reconcile billing evidence before any further inference attempt.

## Authorized final verification preparation

Founder explicitly authorized one final schema verification withprivate receipt; seeAPPROVALS. New --live --verify-schema-once requires exactlytwo unknownUSD0.01 entries, reserves thirdUSD0.01 and permanentlyconsumes path. Captures boundedparsedJSON under privateOSuser ledgerdirectory, no-follow/exclusive0600; refuses keyecho anywhere in decodedvalues/keys/headerid. No rawmetadata output or Gitreceipt. --replay-last is offline and never settles/writes usage. Some failures (HTTPnon200, malformed/unsafe/oversize body) cannot yield a receipt; no automaticretry. No agent-run actualkey/API/ledgermutation. Code/testownership: ledgerworker onlyoperator_budget+tests; responseworker onlytest_api_smoke; rootrunner/CLI+tests/docs; separateindependentreviewer. Prior905a274 all6CIpass. Nextoperatorcommand: backend/.venv/bin/python tools/provider_connection_smoke.py --live --verify-schema-once . Onfailure do not generateagain; use --replay-last and localprivateevidence. Preserve all earlierholds.

## Bounded operator recovery mode

Latest explicit founder testing continuation recorded inAPPROVALS. Added --diagnose-live: one fixedprompt/max8 call, newUSD0.01 reservation only for exactlythree unknownUSD0.01entries; preserves history/cap60requests/USD30, singlefourthentry consumes. Mandatoryprivatecapture and offline --replay-last unchanged. No keyavailable/collected or actualcall by agent. Testsworker ownsledger+tests; responseworker onlysmoketests; rootrunner/CLI/tests/docs; independentreview. No actualprivateoperationaldata committed. Next operatorcommand backend/.venv/bin/python tools/provider_connection_smoke.py --diagnose-live ; share onlyJSON, no repeat. If private_receipt_saved true, inspect offline rather than generatingagain.
