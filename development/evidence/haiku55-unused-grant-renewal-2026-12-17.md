# Unused comparison grant renewal — 17 December 2026

The original eight-case Haiku 5.5 comparison was authorized on 15 December, but its grant expired on 17 December at 00:00 UTC without a candidate request. Full database CI was repaired and all seven checks passed on final source d54d4b768a3b776bba4543231522a7f0c0068392. The expired grant remains closed.

Prepared renewal: a new unused scope grounded-v4-haiku55-20261217, expiry 18 December 2026 00:00 UTC (02:00 Cairo). Preserve the exact requests, frozen v3 cases/policy/rubric, model/settings, tariff, eight-call limit, 384 output-token bound, USD 0.25 inside the existing USD 30 aggregate ceiling, previous holds and no automatic retries. This is replacement timing for the unused comparison, not an additional cohort. The reviewed tariff ends at that same UTC boundary. No date override, ledger reset, learner activation, merge or phase pass.

The proposed grant is prepared privately under work/haiku55-renewal-20261217/proposed-grant.json; only grant identity, expiry and authority wording differ. It is not installed or executable authority. On explicit approval: retain the original expired grant as history, activate the reviewed renewal, validate request hashes/tests, checkpoint, then one operator invocation with a hidden key. No key in chat or Git. Independent semantic review still follows actual outputs.

## Founder decision and activation

After the recommendation to renew, founder instructed “then proceed with it”. The renewal is now installed with the original expired grant preserved alongside it. Only grant identity, expiry and authority wording changed; the pinned grant hash is updated in the runner. New grant SHA-256: `76d8e52be746eaedbd57919f95eeca0aef0d98e061d44cabdb15c583a4e8e9cf`. No live call occurred.

Independent read-only renewal review accepted: exactly the three declared grant fields differ, all request/manifest/settings/budget hashes and bounds remain unchanged, runner pins the new hash. Twenty-one focused tests pass, including public-entrypoint rejection of the preserved old grant before credentials or transport. Dry run validates all eight requests with zero attempts. Private ledger validation confirms both old and new comparison scopes have no grants/reservations. Normal scope lookup first refused absent grants; missing-allowed validation then confirmed unused state without creating reservations. No provider key is available to this process; the operator will enter it hidden at the terminal.
