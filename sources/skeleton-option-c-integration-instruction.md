# Founder instruction U49 — AUTH-033 `skeleton.yml` Option C integration & `AUTH-007` retirement

- Source ID: `U49`
- Date: 3 December 2026
- Authority granted: `AUTH-033`
- Proposal approved: `development/evidence/skeleton-integration-and-auth-007-retirement-proposal-2026-12-03.md`
- Branch: `antigravity/skeleton-option-c-integration-2026-12-03`

## Verbatim Scope & Conditions

1. Implement the concrete integration proposal in `development/evidence/skeleton-integration-and-auth-007-retirement-proposal-2026-12-03.md` on the dedicated integration branch `antigravity/skeleton-option-c-integration-2026-12-03`, retaining the reviewed six-package provenance (`libcrypto3=3.5.10-r0`, `libssl3=3.5.10-r0`, `busybox=1.37.0-r32`, `busybox-binsh=1.37.0-r32`, `ssl_client=1.37.0-r32`, `libxml2=2.13.9-r5`), offline build restrictions (`--network none`, `--no-network`, `--no-scripts`, exec-form `/sbin/apk`), and strict image inspection.
2. Use parallel agents with disjoint file ownership and fresh independent review.
3. Retire `AUTH-007`'s active exception configuration (`infra/synthetic-openssl-review.json`) while preserving its historical authorization and evidence. Keep `standard`-scope checks unchanged. Do not introduce a High exception, extend expiry dates, or broaden `AUTH-022`.
4. After local checks and independent preparation review pass, run `.github/workflows/skeleton.yml` on the integration branch. PostgreSQL startup, synthetic migrations, and smoke tests may proceed ONLY after fresh scans and the existing pre-use gate pass for the exact image being started. Fail closed if new blocking findings appear.
5. Independently review the actual CI artifacts (`f2-evidence`), database tests, and teardown. Report the three remaining Medium matches (`CVE-2025-60876` on BusyBox `1.37.0-r32`) honestly. A successful integration does not automatically pass F3 or authorize uploads.
6. No held-PR merges (#20–23), production deployment, real learner data, or paid spend. Preserve all seven consumed experiment refs unchanged. Do not repeat failed runs automatically; diagnose failures and follow the project's bounded-repair rules.
7. Keep handover records current throughout, commit/push verified checkpoints, and verify remote SHAs.
