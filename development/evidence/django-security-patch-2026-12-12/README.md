# Compatible Django security patch — prepared, not adopted

Requirements: R019/R076; unchanged dependency security and commercial-use checks. Threat: newly disclosed Django vulnerabilities in the development backend; no real learner data. Budget: one compatible patch investigation, no new runtime/security exception.

PR #61 dependency runs 48971437934 and 48971515429 failed on seven Django 5.2.19 advisories. Its other four checks passed. The official [security release](https://www.djangoproject.com/weblog/2026/dec/02/security-releases/) and [5.2.20 notes](https://docs.djangoproject.com/en/5.2/releases/5.2.20/) identify their fixes. This is not a v2 contract failure.

## Prepared and checked

`proposed.patch` changes only backend/pyproject.toml and backend/uv.lock from Django 5.2.19 to 5.2.20. Applied and tested over 80b94db78cf7c86cfe446d6d32e14d669a0c8268, then saved as a patch and removed from the active source files pending the binding decision. No other lock entry or dependency requirement changed (19 entries independently compared by api_smoke_tests).

Independent read-only release/rights review (api_smoke_tests, AI) verified BSD-3-Clause terms, unchanged dependency requirements, Python 3.12 compatibility, and both artifact hashes against [Django published checksums](https://www.djangoproject.com/download/5.2.20/checksum/) and [PyPI metadata](https://pypi.org/pypi/Django/5.2.20/json). The checksum signature was not independently verified. Notices remain required; existing sqlparse support status is a separate risk.

A wheel-only uv sync installed only Django 5.2.20. Full backend on the patched files: **1,907 passed, 15 skipped in 15.25 seconds**. Exact patched graph audited using the existing pinned pip-audit 2.10.1: **18 registry packages, no known vulnerabilities**, exit 0; raw report saved as patched-audit.json. The audit warned about --no-deps/no full requirement hashes; install hashes were enforced by uv.lock. This audit is time-bound, not proof of absence of defects. No source build, model call or scoped runtime probe occurred.

## Binding constraint and concrete next decision

Independent read-only enforcement review (operator_smoke_review, AI) found that all 105 current scoped review rows bind these two files, and tools/security/check_reports.py validates every row before matching findings. The historic AUTH-007 exception is retired; existing active scoped rows still matter. Merely changing the two source hashes would not be an independent runtime review.

Founder previously prohibited unapproved rebinding. No security row, finding, threshold, date, expiry or permission has been changed. Existing snapshot/license/audit files remain unchanged and historical; the patch is not adopted. PR #61 therefore still has a dependency failure.

Requested next scope: apply this exact patch; regenerate truthful current dependency/notice/advisory evidence; independently assess the changed Django/lock surface against the existing synthetic-only runtime restrictions; update only genuinely justified affected bindings, preserving dates/expiries/findings/thresholds and all real-data restrictions; run all existing required checks. Stop rather than rebind if the review cannot support it. No proof-trigger activation, new exception, real data, merge or deployment is included.

Local environment: backend/.venv now has reviewed Django 5.2.20 while committed pins remain 5.2.19. Do not call the local environment lock-synchronized or report dependency readiness. A future authorized adoption must reconcile this before its closing tests. The 1,907 result belongs to HEAD plus proposed.patch, not the restored source snapshot.

## Authorized adoption checkpoint

Founder explicitly authorized doing the necessary work after the exact patch/scoped-binding question. Applied proposed.patch unchanged. Independent AI reviewer operator_smoke_review accepted the final source and two-hash rebind: all 105 rows differ only in backend/pyproject.toml and backend/uv.lock hashes; other inputs, findings, dates, expiry, dispositions and thresholds are unchanged. This preserves existing synthetic restrictions and does not claim native reachability. Historical smoke runner, F1 audit and F1 snapshot remain byte-identical.

api_smoke_tests independently updated only the Django license row from installed metadata and rehashed all 11 notices. Only AUTHORS content changed (44,026 bytes). Root refreshed current lock/license snapshot metadata. Current audit now has an explicitly selected, hash-bound repository path; old snapshots retain the historical default. operator_eval_budget authored that checker/test change; operator_smoke_review independently checked the selector and graph enforcement with no blockers.

Final applied backend: 1,907 passed, 15 skipped in 17.54 seconds. Tools: 199 passed; focused dependency tests: 12 passed. Foundation/document/economics/static dependency checks and whitespace pass. Migration drift: no changes. uv pip check: all installed packages compatible; first attempt hit a restricted cache path, rerun with task-local UV_CACHE_DIR passed. Full local dependency runtime check does not pass because host npm is 10.9.9 instead of pinned 10.8.2; no host package manager was changed. Hosted locked toolchain/native/PostgreSQL checks must pass before advancing. The printed npm timeout refusal is the deliberately simulated test_registry_timeout_records_failure_receipt negative fixture, not a new live network failure; the 199-test suite returned OK. No new provider request, key or ledger write.
