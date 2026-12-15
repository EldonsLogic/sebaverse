# Fresh synthetic-runtime review — 15 December 2026

Task DEV-006 re-verification; requirements R075/R078. Founder explicitly authorized the bounded 105-row current-evidence assessment and independently justified updates, no automatic extension or new exception. Threat: stale dispositions may permit unsafe native/database use; scope is authored synthetic, local/private, no real learners. Budget one engineering day; no new runtime build or privileged proof.

## Actual starting evidence

Hosted run [49582553138](https://github.com/EldonsLogic/sebaverse/actions/runs/49582553138), source49aeb5892f11b80631fcded253d24d5760d75e96, captured current inventories, three Grype reports, static imports, exact OCI identity, notices/provenance and KEV. Its pre-use check actually failed with stale review time before report iteration, so PostgreSQL/browser steps were not executed. This is not a fresh runtime pass. The 22 listed evidence files’ hashes/sizes are in evidence-manifest.json; raw files remain in its f2-evidence artifact.

Current raw reports contain 24 matches: 23 Medium/1 Negligible under the OS/scanner classification, no reported High/Critical/Unknown or KEV. Five native Medium matches have published fixes. KEV catalog 2026.12.11 has 1,826 entries; SHA256 efe803f6ad8c0da7e5989c87c658b3ebc656f59d9b9bbc47e84506ddfc232c22. This records bytes received by the existing CI HTTPS fetch, not a signed origin attestation or new pin policy. No scan match or ignored-match rule was removed. current-findings.json preserves all24 identities/fix metadata.

## Reconciliation instead of blanket renewal

Of 105 historical rows, 92 reference versions absent from the current exact inventories (76 Kerberos/GSS, 13 image, 3 libc). Four historical package rows across two CVEs still occur at newer installed versions and remain visible in raw scans. Five more rows are scanner-unmatched on still-present exact versions: no remediation/not-affected claim is made. Two remaining exact historical matches have released fixes, so those active reviews end without renewal. retired-records.json records all 99 with prior canonical row hashes and reasons. The full original records, dates and rationales remain at the exact cited Git commit/hash; no historical evidence is rewritten.

Six evidence-supported active dispositions remain: five current GnuTLS Medium findings with no reported fix and the PostgreSQL supplier-CPE helper finding. Those six received new current review timestamps after fresh inspection, within the existing 30-day backstop; no arbitrary date copying for the other 99. Dates are bounded by existing fix/scope/artifact rules. No finding identity, severity threshold, native policy code, workload input hash, image pin or runtime asset changed.

Independent runtime_scope_reviewer (AI, gpt-6.2-sol) inspected current runner/client controls and independently replayed 106/106 static symbol hashes/classifications. Current imported boundary is 24 libpq-closure libraries; only libkrb5 imports regcomp/regexec and no wide-scanf imports. This is static classification, not whole-process or per-symbol runtime proof. SCRAM still uses crypto and linked LDAP/GSS libraries remain present. The owned client uses explicit no-TLS/no-GSS/SCRAM, isolated service/config paths, verified loopback/private relay, a fixed synthetic fixture suite, no external/user uploads or provider calls, exact derived OCI, bounded resources and owned teardown. Authored ingestion fixtures are not external uploads. Test/probe inspection is on exact Git source, not inferred from the six scope hashes alone.

The current OCI manifest d7c20328a498b913a79ddb2d124e2e6b17593257a6dcc53b6106e05e484a093f and verified layer inspection show no Debian wrapper or initdb helper inputs; this supports the scoped CVE-2017-8806 component-absence disposition, not generic engine clearance. The GnuTLS dispositions retain conditional synthetic-only limits with current data; no broad library-unreachability claim.

## Risks left visible

The existing AUTH-022 synthetic policy permits unreviewed Low/Medium OS findings, including fix availability where its current code permits; those existing rules are not broadened. All five released fixes remain visible. No current High/Critical/Unknown/KEV finding is excepted. Standard/real-data scope remains strict and unqualified.

Historical Cyrus SRP CVE-2026-129483 has a publisher-CVSS Critical versus earlier Ubuntu/Grype Medium discrepancy. It is now scanner-unmatched at a still-present version, not declared fixed or absent. That caveat is preserved in the retirement ledger; the earlier synthetic inference concerned a fixed libpq client, not a Cyrus SRP server. Retirement is not suppression, severity reclassification or production clearance; any future blocking report classification remains blocked. If publisher applicability changes, reassess rather than infer safety from scanner absence.

Independent tuple/evidence reconciliation by operator_eval_budget verified scanner execution/input/output hashes and alias-aware version/inventory differences. Final proposed-record review and actual hosted replay remain required below. No new provider call, installation or database execution was done locally.

## Pending closing checks

Run existing negative security fixtures and document/foundation checks. After independent acceptance, ordinary CI must verify all current evidence and actually run PostgreSQL/browser smoke on the new exact source. Do not advance the separately authorized model comparison before those checks pass.

## Independent final-record review

operator_eval_budget and runtime_scope_reviewer independently accepted the proposed 6+99 partition after checking all 105 prior canonical row hashes, unchanged live scope bindings, 22 evidence-file hashes/sizes, 24 raw finding tuples and fixes/aliases, current OCI/helper evidence and the exact 30-day bound. Documentation wording was corrected to distinguish four package rows across two CVEs from four advisory families, and listed files from all artifact payloads. The core rationale cites the current build/inspect manifest and empty helper lists. Acceptance is for evidence-backed records and ordinary CI replay, not a gate/runtime verdict. No threshold, new exception or runtime source changed.

## Local verification before replay

Existing foundation and negative-fixture suite: 199 tests passed in 4.035 seconds. Artifact validation, economics, foundation checker, static dependency and whitespace checks passed. The tools suite prints an intentional mocked npm timeout receipt; it is not a new network failure. No product code changed, so the earlier full backend suite was not repeated. Actual hosted pre-use, PostgreSQL and browser checks on the proposed six-record update remain pending.
