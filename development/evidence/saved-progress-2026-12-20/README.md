# Saved progress and process-restart recovery

The explicit PostgreSQL option now preserves complete synthetic alpha lessons through process restart: hints, assistance/exposure records, summary inputs, navigation, feedback, command receipts and tutor counters. It stores opaque cookie hashes and bounded snapshots rather than raw tutor questions. One serialized transaction governs updates, replay and durable revisions; failed writes/commits refuse without memory fallback. Original expiry survives process recovery; explicitly starting a new lesson retains the existing fresh-cookie/TTL behavior.

Founder approved this slice directly. Contract: ../../saved-progress-contract.md. R023/R025/R067/R075; scoped DEV-013/DEV-014 preparation/runtime slice, no phase closure. Root owns store/service/settings/model/migration; alpha_snapshot worker owned codec/tests, progress_runtime_tests worker owned isolated PostgreSQL probe/hook. Available independent plan/source/outcome reviewer was an AI agent, not a human or Opus. All agents used disjoint ownership.

## Actual validation
Source93f8547 passed all six standard push/PR CI checks. Its pre-use receipt is pass/errors[]; actual PostgreSQL test step reports2passed in30.37seconds, followed by runtime pass and teardown. One test is the established migration/readiness/authorization/resilience/ingestion smoke; the new test asserts19completed saved-progress cases. Case names and source/report hashes are in runtime-outcome.json. No standalone per-case JSON receipt was saved: successful probe stdout is captured by pytest. The asserted count and reviewed probe source plus actual passing test are the evidence.

The19cases cover empty alpha migration reversal/restoration, independent-interpreter hinted-state/replay recovery, ask→directhint recovery, isolation/revision uniqueness, write/commit failure, reset/navigation/replacement rollback, synthetic scope and real material-withdrawal refusals, version drift, cross-cookie snapshot swaps, conflicting commands,20-session capacity races, simultaneous duplicate commands, summary assistance after restart, corruption and expiry. The scope-withdrawal fixture is not real account/consent qualification.

Root local backend2175passed/16skipped; alpha336passed; tools211passed. CI DB-free backend2189passed/2deselected. Browser184checks passed at360/390/768/1440; desktop/phone screenshots inspected. JS248.28kB(gzip77.41),CSS13.16kB(gzip2.93); typecheck/build, Django system/migration drift, document/economics/foundation/whitespace checks pass. The only learner copy change truthfully describes a temporary30minute local session.

## Review and corrections
Independent plan/source reviews accepted. The initial canonical reply check rejected a valid old reply after another hint; existing tests caught this and the fix admits only already-revealed authored hints. A test module name collision was corrected before the full suite. First CI on1dcfa48 stopped on an exact settings hash mismatch before native use. A narrow independently reviewed six-record binding amendment preserved every review/expiry date, condition, disposition and other input hash; source-binding-review.md preserves this failure and rationale. Security tests49passed; no gate/threshold/expiry waiver.

Independent closing review read actual CI logs, checked the19count assertion and verified the minimal binding diff. It accepts synthetic process-restart recovery, not account/cross-device durability.

## Delivery limits and next step
DraftPR67 is stacked on PR66 and unmerged. The8GBMac preview remains default memory mode; no local database/model installation or API calls occurred. Durable mode requires explicit local PostgreSQL configuration after native pre-use qualification; it is verified in disposable CI here. It remains a30minute synthetic session, not a student account. Expired rows are unreadable and pruned by successful operations/reset; no background retention worker is introduced.

Recommended next product slice: reviewed authenticated learner-session integration and a resume journey, carrying this complete store contract forward. Existing upload/scanner/parser/real-learner/deployment/provider/phase holds remain. Raw logs/artifacts stay ignored under work/saved-progress-ci-50626384427/ and the named GitHub run. Closing records change no product code and get their own normal CI.
