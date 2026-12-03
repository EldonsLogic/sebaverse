# AUTH-033 Live Integration Run Evidence — `47138634194`

- **Date:** 3 December 2026
- **Authority:** `AUTH-033` ([U49](../../sources/skeleton-option-c-integration-instruction.md))
- **Branch:** `antigravity/skeleton-option-c-integration-2026-12-03`
- **Commit SHA:** `e4e0e30b358a6e38567c70836475edc8714893f5` (code commit `a8ed92c7383ba45a0de78a1204403cb669dc628d` + independent prep review [skeleton-option-c-prep-review-2026-12-03.json](skeleton-option-c-prep-review-2026-12-03.json))
- **Workflow:** `Local skeleton phase checks` (`.github/workflows/skeleton.yml`)
- **Run URL:** https://github.com/EldonsLogic/sebaverse/actions/runs/47138634194
- **Conclusion:** **`success`** (`4m11s`, job ID `144367650087`)
- **Artifact:** `f2-evidence` ID `15744055862` (`1,814,471` bytes, digest `sha256:68d0856b40464a4af04cce9c378cd3cad8c188cab705d7e2a293d593e489fc02`)
- **Companion workflows on `e4e0e30`:** `Foundation checks` (`47138634131`, `success`), `Dependency readiness` (`47138634028`, `success`), `Static PostgreSQL remediation experiment` (`47138634196`, `success`)
- **Independent Post-Run Review:** [skeleton-option-c-review-47138634194.json](skeleton-option-c-review-47138634194.json) — **`ACCEPTED_FOR_AUTH_033_SYNTHETIC_CI_SKELETON_INTEGRATION`** (0 defects)

## 1. Option C Offline Build & Strict OCI Inspection

- Host verified all 6 signed Alpine `v3.24/main` APKs (`libcrypto3=3.5.10-r0`, `libssl3=3.5.10-r0`, `busybox=1.37.0-r32`, `busybox-binsh=1.37.0-r32`, `ssl_client=1.37.0-r32`, `libxml2=2.13.9-r5`) against official Alpine RSA key `6165ee59`, SHA-256 hashes, closed dependencies, and script/file inventories (`apk_receipt_sha256`: `e268d97fec90d4d68e4cb8ec26e348c24ec61a1958d40b7f158ad2ef769e38a`).
- Built offline with `--network none`, `--platform linux/amd64`, `--provenance=false`, `--sbom=false`, exec-form `/sbin/apk add --no-network --no-scripts --no-cache --upgrade`, plus `COPY --chmod=0755 gosu-disabled.sh /usr/local/bin/gosu` and `USER postgres`.
- **Derived OCI identity:**
  - `platform_manifest_digest`: `sha256:15361047c2e11d250f35bdd63820d0f23d6bb48c84bf45ade35b5e53ddf169b7`
  - `archive_sha256`: `496bdd98f951bec985e2a045192bfc55df24bc269e07b0cdc73f9823d625d9c0`
  - `layer_count`: `11` (`9` parent layers + `2` Option C layers)
  - Strict inspection flags: `apk_layer_verified: true`, `apk_log_verified: true`, `installed_packages_verified: true`, `busybox_symlinks_verified: true`, `initdb_inputs: []`, `debian_wrappers: []`.

## 2. Pre-Use Gate & Complete Recomputed CVE / KEV Accounting

- `preuse-result.json` (`sha256:6c37ed35...`): `status: "pass"`, `errors: []`, `execution_scope: "synthetic-ci"`, `temporary_exception: null`, `infra/synthetic-openssl-review.json` bound to `null` (retired under `AUTH-033`; zero active High exceptions).
- CISA KEV catalog `2026.11.30` (`1,810` entries checked): **`0` KEV matches** across all 3 reports.
- Independently recomputed counts across all 3 reports:
  - **`image-cves.json`:** `critical: 0`, `high: 0`, `unknown: 0`, `kev: 0`, `low: 0`, `negligible: 0`, **`medium: 3`** (`blocking: 0`) — exact 3 remaining matches are unfixed upstream `CVE-2025-60876` on `busybox`, `busybox-binsh`, and `ssl_client` (`1.37.0-r32`), non-blocking under `AUTH-022` `synthetic-ci` only.
  - **`postgres-core-cves.json`:** `critical: 0`, `high: 0`, `unknown: 0`, `kev: 0`, `medium: 1` (`CVE-2017-8806` on `postgresql 17.12`, reviewed `component_not_present_in_bound_artifact`, `blocking: 0`).
  - **`system-native-cves.json`:** `critical: 0`, `high: 0`, `unknown: 0`, `kev: 0`, `medium: 105`, `negligible: 1` (`blocking: 0`, `unreviewed_nonblocking: 20`, `superseded_awaiting_image_rebuild: 73`).

## 3. Exact Image Binding, Real PostgreSQL 17 Smoke, Browser Checks & Teardown

- Verified ordering: `preuse-result.json` completed at `2026-12-03T15:29:52Z`, `run_postgres_smoke.py` started at `2026-12-03T15:29:56Z`, and `docker-import.json` imported the exact scanned OCI archive (`sha256:15361047...`, `archive_sha256: 496bdd98...`, 11 matching `rootfs` layers) before starting PostgreSQL.
- `postgres-integration.json`: `status: "pass"` on PostgreSQL `17.12` (`PSYCOPG_IMPL=python` with reviewed system `libpq`), passing actual framework migrations, `server major17`, `no pending migrations`, `synthetic session roundtrip/cleanup`, `database readiness200`, and `pytest` DB integration (`1 passed in 13.34s`).
- `postgres-teardown.json`: `status: "pass"`, `errors: []` (relay/container/volumes/internal network/synthetic env removed).
- `local-lifecycle.json` & `browser-report.json`: `status: "pass"`, `127.0.0.1` loopback health `200`, unconfigured DB readiness `503`, Playwright `1.62.1` desktop (`1440x1050`) + mobile (`390x844`) 4 routes each with `0` UI/asset errors, `overflow: false`, `rtl: true`, clean teardown.
- DB-free pytest suite: `1260 passed, 1 deselected in 8.76s`; `make foundation-check`: `301 tests OK in 3.160s`.

## 4. Scope Boundaries

This run verifies the `AUTH-033` `skeleton.yml` synthetic-CI integration ONLY. It does **not** pass F3, authorize uploads, clear `standard` scope for production or real learner data, or merge held PRs #20–23.
