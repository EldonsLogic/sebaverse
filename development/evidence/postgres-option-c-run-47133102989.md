# AUTH-032 Option C `r4` Build, Static Inspection & Scan Evidence (`47133102989`)

3 December 2026 · Branch: `antigravity/db-hold-remediation-prep-2026-12-03` · Authority: `U48` / `AUTH-032` (consumed; one attempt only).

- **Run:** https://github.com/EldonsLogic/sebaverse/actions/runs/47133102989 (job `144347869422`, `ubuntu-24.04`, attempt `1`, 1m41s, conclusion: **`success`**)
- **Exact source:** `da0cc0a05244867d98aeb536e4f3b46fcdb22697` on `codex/postgres-option-c-authorized-20261203-r4` (prep review `f8187ed`, `postgres-option-c-r4-prep-review-2026-12-03.json` on unmerged `antigravity/skeleton-option-c-integration-2026-12-03`)
- **Artifact:** ID `15738686286` (`postgres-option-c-evidence`, `140638` bytes, digest `sha256:e1b1140c3c10feeae7c0c877ac518ac7c297bb13d8eab7f9b74f0a97c4eed8cf`); compact receipts preserved under `postgres-option-c-run-47133102989/` on unmerged `antigravity/skeleton-option-c-integration-2026-12-03` (large `image-sbom.json` 812 KB and `image-cves.json` 32 KB retained in CI artifact with SHA-256 hashes bound in `postgres-option-c-review-47133102989.json`).
- **Independent verdict:** **`ACCEPTED_FOR_OPTION_C_ZERO_HIGH_CRITICAL_UNKNOWN_KEV_CANDIDATE_SCAN`** (`postgres-option-c-review-47133102989.json` on unmerged `antigravity/skeleton-option-c-integration-2026-12-03`). Zero PostgreSQL startup occurred; `skeleton.yml` integration and `AUTH-007` retirement are proposed separately and **not** activated.

## Verified Build & Static Inspection

- **Candidate OCI digests:** `oci_archive_sha256` `cfcf731a2b6702d918d688aaa7cd6900049a2a60b5189f67c8aa0637c034760f`, `index_digest` `sha256:138b889a03f7c9512ce34ba9f5cc66867a41490a31cdd2d87323e8cdc623ec13`, `platform_manifest_digest` `sha256:afd405642a3b9178deae47054b32379b4ea0dfb3dc5a080d0df9d53a5bdb1e14`, `config_digest` `sha256:03ec78034a7f15b8bb6a5e484f38965465660bfefc7bdffc698a213772b8746e`, `layer_count: 11`, `user: postgres`, `total_packages: 45`, `apk_log_verified: true`.
- All 6 Alpine `v3.24/main` `.apk` packages verified (`signature_verified: true` against Alpine RSA key `6165ee59`) and confirmed in `image-sbom.json`: `libcrypto3 3.5.10-r0`, `libssl3 3.5.10-r0`, `busybox 1.37.0-r32`, `busybox-binsh 1.37.0-r32`, `ssl_client 1.37.0-r32`, `libxml2 2.13.9-r5`.

## Complete Syft / Grype / CISA KEV Findings (Cross-Checked Against `image-cves.json`)

- **SBOM artifacts:** `46` (`45` APK packages + `postgresql 17.12`).
- **Total CVE matches:** **`3`** (down from `47` on current pinned image and `16` on `r3`):
  - **`critical: 0`**, **`high: 0`**, **`unknown: 0`**, **`kev_matches: 0`**, **`low: 0`**, **`negligible: 0`**, **`medium: 3`**.
- **`previous_5_blocking_cleared: true`**, **`auth_007_openssl_cleared: true`**, **`remaining_actionable: []`**.
- **Exact 3 remaining Medium findings (reported honestly; no upstream fix published):**
  1. `CVE-2025-60876` (`Medium`) on `busybox 1.37.0-r32` (`fix.state=""`, `kev=false`)
  2. `CVE-2025-60876` (`Medium`) on `busybox-binsh 1.37.0-r32` (`fix.state=""`, `kev=false`)
  3. `CVE-2025-60876` (`Medium`) on `ssl_client 1.37.0-r32` (`fix.state=""`, `kev=false`)

## Next Concrete Proposal

See `skeleton-integration-and-auth-007-retirement-proposal-2026-12-03.md` on unmerged `antigravity/skeleton-option-c-integration-2026-12-03` for the concrete `skeleton.yml` integration and `AUTH-007` retirement plan (awaits explicit founder `AUTH-033`; not activated).
