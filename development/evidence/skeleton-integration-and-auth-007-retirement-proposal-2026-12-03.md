# Concrete Proposal: `skeleton.yml` Integration & `AUTH-007` Obsolete-Exception Retirement

3 December 2026 · Prepared under `U48` / `AUTH-032` after run `47133102989` (`da0cc0a05244867d98aeb536e4f3b46fcdb22697`) achieved independently verified **`0 Critical, 0 High, 0 Unknown, 0 KEV, 0 Low`** (only 3 unfixed `Medium` `CVE-2025-60876` matches on BusyBox `1.37.0-r32`). **Not activated — requires explicit founder decision (`AUTH-033`).**

## 1. Objective

Replace the blocked `sha256:005c5c37...` static PostgreSQL 17 image in `.github/workflows/skeleton.yml` with the reviewed Option C 6-package offline `/sbin/apk` remediation (`postgres:17.12-alpine3.24@sha256:e80acae3...` + signed `libcrypto3 3.5.10-r0`, `libssl3 3.5.10-r0`, `busybox 1.37.0-r32`, `busybox-binsh 1.37.0-r32`, `ssl_client 1.37.0-r32`, `libxml2 2.13.9-r5`, plus `gosu` stub), and **retire the obsolete `AUTH-007` OpenSSL exception** cleanly while keeping `standard` scope strictly unchanged and `AUTH-022` `--scope synthetic-ci` non-blocking for the 3 unfixed Medium OS matches.

## 2. Exact Affected Files & Changes

1. **Image & derived-build contract:**
   - `infra/images.lock.json`: update `postgres` index digest to `sha256:f9cf3e1f0066f0eb0c48707d864f0ac5941e9ff454a072077d97a4d278d07d73` and `linux/amd64` manifest digest to `sha256:e80acae3f1109e8e4533618b594918936f2858c63afc7204c4773148a673add8`.
   - `infra/local/postgres/Dockerfile`, `proposal.json`, `runtime-source.json`, `README.md`: adopt the reviewed Option C 4-instruction exec-form `Dockerfile` + `manifest.json` + `alpine-6165ee59.rsa.pub` provenance contract (keeping `gosu-disabled.sh` unchanged).
   - `tools/security/build_postgres_candidate.py`, `inspect_postgres_files.py`, `derived_image_contract.py`, `summarize_postgres_candidate.py`: integrate the verified `postgres_option_c.py` host-download/RSA-verify/offline-`--network none`-build/strict-2-layer-OCI-inspection contract (including strict `var/log/apk.log` regular-file/size/ownership/mode validation and BusyBox symlink verification).
2. **`AUTH-007` retirement & `AUTH-022` preservation (`tools/security/check_reports.py`, `infra/synthetic-openssl-review.json`):**
   - Remove `infra/synthetic-openssl-review.json` (all 8 `3.5.9-r0` OpenSSL High matches are **0** in run `47133102989`; `AUTH-007` is obsolete and would otherwise expire `2026-12-18`).
   - Keep `standard` scope (`default`) **100% unchanged** (blocks all High/Critical/Unknown/KEV/unreviewed/superseded findings).
   - Keep `AUTH-022` `--scope synthetic-ci` non-blocking for unreviewed `negligible`/`low`/`medium` OS findings (covering the 3 unfixed Medium `CVE-2025-60876` BusyBox matches without any High exception or expiry renewal); keep `SYNTHETIC_CI_UNREACHED_IMAGE_PACKAGES` disabled when no active exception exists (`exception_summary is None`), since zero High findings remain!
3. **Workflow & tests:**
   - `.github/workflows/skeleton.yml`: invoke host APK verification + offline Option C build/inspection before Syft/Grype/`check_reports.py --scope synthetic-ci` and `SEBAVERSE_SECURITY_SCOPE=synthetic-ci python3 tools/run_postgres_smoke.py`.
   - Update `tools/tests/{test_postgres_candidate,test_postgres_files,test_derived_image_contract,test_openssl_exception,test_auth_022_synthetic_ci,test_security_reports}.py` to verify the retired `AUTH-007` path, strict `standard` scope, and 2-layer Option C contract.

## 3. Validation Sequence & Rollback

- **Local pre-push:** `make foundation-check`, `python3 -m unittest discover -s tools/tests -p 'test_*.py'`, `git diff --check`, and fresh independent code review before pushing.
- **CI verification (dedicated integration branch, no held-PR merges):** `.github/workflows/skeleton.yml` builds & inspects the derived OCI archive, runs Syft `1.57.1` + Grype `0.121.3` + `check_reports.py --scope synthetic-ci` (expecting `status: "pass"`, `blocking: 0`, `unreviewed: 0`, `critical/high/unknown/kev: 0`), then executes `run_postgres_smoke.py` (PostgreSQL 17.12 startup + Django migrations + smoke tests + clean teardown), followed by independent review of `f2-evidence`.
- **Rollback:** `git revert <integration_commit>` restores the exact prior `sha256:005c5c37...` static-only configuration with zero persistent state or schema impact. Once Docker Official Images publishes a post-`2026-12-01` rebuild of `postgres:17.12-alpine3.24` containing all 6 patched packages, the `RUN /sbin/apk` layer can be removed in a single commit.

## 4. Exact Approval Scope Requested (`AUTH-033`)

Authorize implementing this proposal on a new integration branch (`antigravity/skeleton-option-c-integration-2026-12-03`), retiring `infra/synthetic-openssl-review.json`, and running `.github/workflows/skeleton.yml` (including synthetic-CI `run_postgres_smoke.py` ONLY after `check_reports.py --scope synthetic-ci` passes with `blocking=0`) with independent review of the live `f2-evidence` artifact. No held-PR merges, no `standard`-scope weakening, no production deployment, no real learner data, and no spend.
