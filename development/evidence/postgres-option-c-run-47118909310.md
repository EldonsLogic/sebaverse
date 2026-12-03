# AUTH-031 Option C `r3` Build, Static Inspection & Scan Evidence (`47118909310`)

3 December 2026 · Branch: `antigravity/db-hold-remediation-prep-2026-12-03` · Authority: `U47` / `AUTH-031` (consumed; one attempt only).

- **Run:** https://github.com/EldonsLogic/sebaverse/actions/runs/47118909310 (job `144297349403`, `ubuntu-24.04`, attempt `1`, 1m34s, conclusion: **`success`**)
- **Exact source:** `5b93d5f9a5d6f2a0d342701dcaf6956282ce42f7` on `codex/postgres-option-c-authorized-20261203-r3` (prep review `f8659bc`, [postgres-option-c-r3-prep-review-2026-12-03.json](postgres-option-c-r3-prep-review-2026-12-03.json))
- **Artifact:** ID `15724579615` (`postgres-option-c-evidence`, `144860` bytes, digest `sha256:da35a6682bc82f9a0a412514ce74195e24b5afbeaee610661c2d8795f6f3190b`); compact receipts preserved under [postgres-option-c-run-47118909310/](postgres-option-c-run-47118909310/) (large `image-sbom.json` 812 KB and `image-cves.json` 77 KB retained in CI artifact with SHA-256 hashes bound in [postgres-option-c-review-47118909310.json](postgres-option-c-review-47118909310.json)).
- **Independent verdict:**
  - **Build / Static Inspection / Evidence Integrity:** **`VERIFIED_PASS`**
  - **Security Clearance / Runtime Promotion:** **`NOT_CLEARED_BLOCKED_7_LIBXML2_HIGH`** (successful build/inspection is **not** security clearance).

## Verified Build & Static Inspection (`inspection.json`, `build-receipt.json`)

- **Candidate OCI digests:** `oci_archive_sha256` `2e472deb2128c8ac9cc512e8b32a77a84dddbc07246a53c58580d5421bdcd5e0`, `platform_manifest_digest` `sha256:52eb25f191d3d6814becb4e9f12a4da0e049eee20e5ec38d388083af206fb2bc`, `config_digest` `sha256:ff403734205bc5871299d3a73ceebf28169254880960ec725b6193ca5e0d7dbe`, `layer_count: 11`, `user: postgres`.
- All 5 Alpine `v3.24/main` `.apk` packages (`libcrypto3 3.5.10-r0`, `libssl3 3.5.10-r0`, `busybox 1.37.0-r32`, `busybox-binsh 1.37.0-r32`, `ssl_client 1.37.0-r32`) verified (`signature_verified: true`), installed offline via `--network none` exec-form `/sbin/apk add --no-network --no-scripts --no-cache --upgrade`, `gosu` stubbed, strict `var/log/apk.log` check passed (`apk_log_verified: true`), BusyBox symlinks verified, `total_packages: 45`, zero PostgreSQL startup.

## Actual Syft / Grype / CISA KEV Scan Results (`scan-summary.json`, cross-checked against `image-cves.json`)

- **SBOM artifacts:** `46` (`45` APK packages + `postgresql 17.12`).
- **Total CVE matches:** `16` (down from `47` on current pinned image):
  - `critical: 0`, `high: 7`, `medium: 6`, `low: 3`, `negligible: 0`, `unknown: 0`, `kev_matches: 0`.
- **`previous_5_blocking_cleared: true`** (`CVE-2026-140044` x3 BusyBox High and `CVE-2026-120666` x2 OpenSSL Unknown are **0**).
- **`auth_007_openssl_cleared: true`** (all 8 `AUTH-007` OpenSSL High matches are **0**).
- **Exact 7 remaining `high` findings (ALL in `libxml2 2.13.9-r2`, all fixed in Alpine `v3.24/main` `libxml2=2.13.9-r5`, MIT license):**
  1. `CVE-2026-11979` (fixed `2.13.9-r5`)
  2. `CVE-2026-86138` (fixed `2.13.9-r4`)
  3. `CVE-2026-86139` (fixed `2.13.9-r4`)
  4. `CVE-2026-86140` (fixed `2.13.9-r4`)
  5. `CVE-2026-86142` (fixed `2.13.9-r4`)
  6. `CVE-2026-86143` (fixed `2.13.9-r4`)
  7. `CVE-2026-86144` (fixed `2.13.9-r3`)
- *(Non-High: 6 Medium — 3 `CVE-2025-60876` on BusyBox `1.37.0-r32` no fix listed + 3 on `libxml2 2.13.9-r2`; 3 Low on `libxml2 2.13.9-r2`.)*

## Recommended Next Step (Awaits Explicit Founder Decision — `AUTH-032`)

1. **Option 1 (recommended):** Authorize `AUTH-032` (`r4`) to add the single signed MIT-licensed Alpine `v3.24/main` package `libxml2=2.13.9-r5` (after host SHA-256/RSA/PKGINFO provenance verification and independent preparation review) and run one Option C build-and-scan attempt on `codex/postgres-option-c-authorized-20261203-r4`. This is expected to achieve **0 Critical, 0 High, 0 Unknown, 0 KEV** across the entire PostgreSQL 17 image with zero OpenSSL/`libxml2` exceptions before any `AUTH-007`/`AUTH-022` rebinding or `skeleton.yml` integration proposal.
2. **Option 2:** Keep the 5-package candidate and explicitly decide whether to carry a bounded `AUTH-022` synthetic-CI `libxml2` exception (requires a separate rebinding proposal; does not clear `standard` scope).
