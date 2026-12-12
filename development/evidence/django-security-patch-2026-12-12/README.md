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
