# Concrete Remediation Proposal: Five-Match Database Pre-Use Hold

3 December 2026 · Authority: `U43` / `AUTH-027` (assessment only; no files, pins, bindings, thresholds, or runtimes modified).

## 1. Threat, Stage, and Assessment Budget

- **Threat:** Known vulnerabilities in the synthetic-CI PostgreSQL 17 container OS layer (`busybox` and `openssl`).
- **Exposure at current stage:** Loopback-only disposable GitHub Actions runner holding synthetic fixture data only (zero real learners, zero network exposure, zero production deployment).
- **Budget:** One engineering day (assessment only); zero spend; no repetition of exhausted `AUTH-006` (Debian `bookworm`/`trixie`) or `AUTH-014` (`apk-tools-static`) paths.

## 2. Verified Current Five Blocking Findings (Run `47096720911`)

Observed in `Local skeleton phase checks` run `47096720911` (`f2-evidence` artifact `work/f2-security/preuse-result.json` + `image-cves.json`, Grype DB `v6.1.10` built `2026-12-03T06:27:31Z`) against current pinned parent `docker.io/library/postgres@sha256:005c5c37db96c1e6652a79ea31f9886402fba81ac95dc2db897739121dd7f8f2` (`17.12-alpine3.24`, built `2026-11-14`):

| # | Advisory | Severity | Package (Alpine `v3.24/main`) | Installed | Fixed Version | Upstream Fix Built (UTC) | Why Blocked Under `AUTH-022` `--scope synthetic-ci` |
|---|---|---|---|---|---|---|---|
| 1 | `CVE-2026-140044` | `high` | `busybox` | `1.37.0-r31` | `1.37.0-r32` | `2026-12-01T09:54:04Z` | Package not in `SYNTHETIC_CI_UNREACHED_IMAGE_PACKAGES`, not in `AUTH-007`, unreviewed. |
| 2 | `CVE-2026-140044` | `high` | `busybox-binsh` | `1.37.0-r31` | `1.37.0-r32` | `2026-12-01T09:54:04Z` | Same (`busybox` subpackage). |
| 3 | `CVE-2026-140044` | `high` | `ssl_client` | `1.37.0-r31` | `1.37.0-r32` | `2026-12-01T09:54:04Z` | Same (`busybox` subpackage). |
| 4 | `CVE-2026-120666` | `unknown` | `libcrypto3` | `3.5.9-r0` | `3.5.10-r0` | `2026-12-01T15:27:55Z` | `unknown` severity is never exempted by `AUTH-022` (`check_reports.py:287,584`). |
| 5 | `CVE-2026-120666` | `unknown` | `libssl3` | `3.5.9-r0` | `3.5.10-r0` | `2026-12-01T15:27:55Z` | Same (`unknown` severity on `libssl3`). |

All 5 matches have `KEV = false`, and `postgres-core-cves.json` + `system-native-cves.json` both have `blocking = 0`. Upgrading `openssl` to `3.5.10-r0` also fixes all 8 `AUTH-007` OpenSSL High matches (`CVE-2026-95692`, `CVE-2026-107496`, `CVE-2026-95691`, `CVE-2026-88823`), which otherwise expire on `2026-12-18T11:39:06Z`.

## 3. Maintained Official PostgreSQL 17 Options Evaluated (Live-Verified `2026-12-03`)

PostgreSQL `17.12` (released `2026-11-12`; PG 17 EOL `2029-11-08`) is the latest 17.x release. Live `docker-library/official-images` (`library/postgres`, commit `ac9627dcf544a8454f212a12ddeebfcdc0803d3e`) maintains four tag families (`alpine3.21` is EOL `2026-11-01`; `alpine3.22` is not built by official `library/postgres`):

| Official Tag | Multi-Arch Index Digest | `linux/amd64` Manifest Digest | Image Created (UTC) | Assessment |
|---|---|---|---|---|
| `postgres:17.12-alpine3.24` (default `17-alpine`) | `sha256:f9cf3e1f0066f0eb0c48707d864f0ac5941e9ff454a072077d97a4d278d07d73` | `sha256:e80acae3f1109e8e4533618b594918936f2858c63afc7204c4773148a673add8` | `2026-11-18T21:32:20Z` | **Best base** (Alpine 3.24 EOL `2028-06-01`, smallest package surface), **but built 13 days before Alpine's `2026-12-01` fixes** — unmodified image still ships `busybox 1.37.0-r31` and `openssl 3.5.9-r0`. |
| `postgres:17.12-alpine3.23` | `sha256:57a828ad76b719bbed499fc30f71754bbe37d78c8c4c990a1a2096380b8d7ca5` | `sha256:833be86fa9cbc2e12ca52ecf8afa306a3f20f6f57772037caeae65075aeb4616` | `2026-11-18T21:31:32Z` | Older Alpine branch (EOL `2027-11-01`), same `2026-11-18` pre-fix build date. No advantage over `alpine3.24`. |
| `postgres:17.12-trixie` | `sha256:97fb53376be3e4fb1a8a61421daa69dcc3bf2fa39bda3259f5245f9a455af1a9` | `sha256:e711be2c7ff64c9eb8883fc87571621be6caa2f943d825a49e5d20ac5b0221d7` | `2026-11-24T04:30:34Z` | **Disqualified (`AUTH-006` exhausted):** previously scanned at 4 Critical / 166 High / 24 Unknown; live Debian tracker still lists 15 open OpenSSL CVEs including `CVE-2026-120666` and High `CVE-2026-107496`/`107493`. |
| `postgres:17.12-bookworm` | `sha256:1eff563f6c868b9b433566e9f3cf6e5c79fbd3b95bf70ec7277d376cdbfc50d7` | `sha256:c7a16500f728a9c09731e772f228ee7a29615585e8019772f05b620522f62d03` | `2026-11-24T04:30:45Z` | **Disqualified (`AUTH-006` exhausted):** previously scanned at 9 Critical / 153 High / 24 Unknown; live Debian tracker still lists 6 open OpenSSL CVEs including `CVE-2026-120666` and High `CVE-2026-107496`/`107493`. |

**Why `AUTH-014` (offline `apk-tools-static`) is not repeated:** `apk-tools-static 3.0.9-r0` embedded pre-fix `openssl-libs-static 3.5.9-r0` and required custom offline APK extraction; founder already placed `AUTH-014` on hold.

## 4. Single Recommended Remediation Proposal

**Proposal: Pin the latest official `postgres:17.12-alpine3.24` parent (`sha256:e80acae3f1109e8e4533618b594918936f2858c63afc7204c4773148a673add8`) and apply one exact-version `apk add --no-cache --upgrade` step in the derived synthetic-CI `Dockerfile` for the five patched Alpine `v3.24/main` packages, while keeping the `/usr/local/bin/gosu` stub and all existing Syft/Grype/`check_reports.py` gates intact.**

### Exact target versions and digests
- **Parent multi-arch index:** `docker.io/library/postgres@sha256:f9cf3e1f0066f0eb0c48707d864f0ac5941e9ff454a072077d97a4d278d07d73` (`17.12-alpine3.24`)
- **Parent `linux/amd64` platform manifest:** `sha256:e80acae3f1109e8e4533618b594918936f2858c63afc7204c4773148a673add8`
- **Pinned Alpine `v3.24/main` package upgrades (verified via Alpine RSA signatures by the container's own `/sbin/apk`):**
  - `busybox=1.37.0-r32`, `busybox-binsh=1.37.0-r32`, `ssl_client=1.37.0-r32`
  - `libcrypto3=3.5.10-r0`, `libssl3=3.5.10-r0`
- **Derived `Dockerfile` (4 lines):**
  ```dockerfile
  FROM docker.io/library/postgres@sha256:e80acae3f1109e8e4533618b594918936f2858c63afc7204c4773148a673add8
  RUN apk add --no-cache --upgrade busybox=1.37.0-r32 busybox-binsh=1.37.0-r32 ssl_client=1.37.0-r32 libcrypto3=3.5.10-r0 libssl3=3.5.10-r0
  COPY --chmod=0755 gosu-disabled.sh /usr/local/bin/gosu
  USER postgres
  ```
- **Bonus cleanup:** Upgrading `libcrypto3`/`libssl3` to `3.5.10-r0` eliminates all 8 `AUTH-007` OpenSSL High matches (`3.5.9-r0`), allowing clean retirement of the temporary `AUTH-007` OpenSSL exception (which otherwise expires `2026-12-18`) rather than extending it.
- **Note on unmeasured residual matches:** The exact post-upgrade Grype match count (including whether any `libxml2` High or other OS finding remains under `--scope synthetic-ci`) is **unmeasured** until an authorized CI build+scan runs on the derived OCI archive. If `libxml2` still has an unreached High match after retiring `AUTH-007`, `check_reports.py:587` (`and exception_summary is not None`) must be decoupled from the retired `AUTH-007` OpenSSL file so `AUTH-022`'s `SYNTHETIC_CI_UNREACHED_IMAGE_PACKAGES` continues working without extending `AUTH-007`.

### Licensing & `U39` compliance
- **PostgreSQL 17.12:** PostgreSQL License (OSI-approved permissive; zero spend; commercial use permitted).
- **OpenSSL (`libcrypto3`/`libssl3` `3.5.10-r0`):** `Apache-2.0` (commercial use permitted, zero spend).
- **BusyBox (`busybox`/`busybox-binsh`/`ssl_client` `1.37.0-r32`):** `GPL-2.0-only` (already present in the approved `17-alpine` image; commercial internal/SaaS use permitted at zero spend; standard GPLv2 source/notice obligations apply only if container images are distributed externally).
- **Zero new dependencies, scanners, or paid services.**

### Affected files & required review-binding changes
1. **Image & recipe pins:**
   - `infra/images.lock.json` — update index digest to `sha256:f9cf3e1f...` and `linux/amd64` digest to `sha256:e80acae3...`.
   - `infra/local/postgres/Dockerfile` — update `FROM` digest and add the single pinned `RUN apk add --no-cache --upgrade ...` line.
   - `infra/local/postgres/proposal.json` and `infra/local/postgres/runtime-source.json` — update `parent_platform_manifest` and `recipe_sha256`.
   - `infra/local/postgres/README.md` — document the pinned `apk` security upgrade and rollback to static-only once Docker Official Images rebuilds `17.12-alpine3.24` after `2026-12-01`.
2. **Build/inspection/policy scripts & bindings:**
   - `tools/security/build_postgres_candidate.py` — allow the exact pinned `RUN apk add --no-cache --upgrade ...` line in the Dockerfile contract (replacing `--network none` with bounded build-time access to Alpine's signed `v3.24/main` repository only during the `RUN` layer).
   - `tools/security/inspect_postgres_files.py` and `tools/security/derived_image_contract.py` — verify that the `RUN` layer only updates the five enumerated APK packages (and `/lib/apk/db/*`), and that the final `COPY` layer still modifies only `/usr/local/bin/gosu`.
   - `tools/security/check_reports.py` and `infra/synthetic-openssl-review.json` — retire `AUTH-007` OpenSSL exception (no longer needed once `3.5.10-r0` is installed) and keep `AUTH-022` `synthetic-ci` policy active without extending any expiry date; preserve `standard` scope strictly unchanged.
3. **Unit tests:**
   - Update `tools/tests/test_postgres_candidate.py`, `tools/tests/test_postgres_files.py`, `tools/tests/test_derived_image_contract.py`, `tools/tests/test_openssl_exception.py`, and `tools/tests/test_auth_022_synthetic_ci.py` to test the updated contract and negative cases (unpinned `apk upgrade`, unexpected modified files, `standard`-scope strictness).

### Validation commands
- **Local (pre-push):**
  ```sh
  make foundation-check
  python3 -m unittest discover -s tools/tests -p 'test_*postgres*.py' -v
  python3 -m unittest discover -s tools/tests -p 'test_*security*.py' -v
  python3 -m unittest tools/tests/test_auth_022_synthetic_ci.py tools/tests/test_openssl_exception.py -v
  ```
- **CI (one authorized verification run on a dedicated branch, no held-PR merge):**
  - `.github/workflows/skeleton.yml` builds `postgres-derived.oci.tar`, inspects layers, runs Syft `1.57.1` + Grype `0.121.3` + `python3 tools/security/check_reports.py --scope synthetic-ci`, and executes `SEBAVERSE_SECURITY_SCOPE=synthetic-ci python3 tools/run_postgres_smoke.py`.
  - Independent read-only review of the live `f2-evidence` artifact (`preuse-result.json`, `image-cves.json`, `image-sbom.json`) confirming `blocking=0`, `unreviewed=0`, `busybox=1.37.0-r32`, and `libcrypto3`/`libssl3=3.5.10-r0`.

### Rollback steps
- Revert the single remediation branch/commit (`git revert <sha>`), restoring `infra/images.lock.json`, `infra/local/postgres/*`, `tools/security/*`, and `infra/synthetic-openssl-review.json` to the exact prior static-only `sha256:005c5c37...` pin. Zero database migrations, external deployments, or persistent state are affected.
- Once Docker Official Images publishes a post-`2026-12-01` rebuild of `postgres:17.12-alpine3.24` containing `busybox 1.37.0-r32` and `openssl 3.5.10-r0`, drop the `RUN apk` line and return to the 3-line `--network none` static `Dockerfile` on that new official digest.

## 5. Alternative Considered (Wait-Only Fallback)

- **Wait for Docker Official Images to rebuild `postgres:17.12-alpine3.24` after `2026-12-01`:** Keeps the 3-line `--network none` static `Dockerfile`, but upstream rebuild timing is uncontrolled, `Local skeleton phase checks` and `RISK-F3-005` PG runtime acceptance remain blocked in the meantime, and `AUTH-007` expires on `2026-12-18`.

## 6. Authorization Boundary

- **Completed under existing authorization (`U43` / `AUTH-027`):** Assessment only — forensic inspection, live upstream digest/advisory verification, and this proposal.
- **Requires explicit founder decision (`AUTH-028`) before any edit:**
  1. Authorize updating the pinned parent to `postgres:17.12-alpine3.24@sha256:e80acae3f1109e8e4533618b594918936f2858c63afc7204c4773148a673add8` and adding the single pinned `RUN apk add --no-cache --upgrade` layer for the 5 fixed Alpine `v3.24/main` packages in `infra/local/postgres/Dockerfile` (with corresponding contract updates in `tools/security/{build_postgres_candidate,inspect_postgres_files,derived_image_contract,check_reports}.py` and retirement of `AUTH-007`).
  2. Authorize one CI verification run of `.github/workflows/skeleton.yml` on a new dedicated remediation branch (keeping `standard` scope strict, zero threshold weakening, zero held-PR merges, and independent review of `f2-evidence`).

## 7. Independent Review Summary

- **Reviewer:** `Independent DB Proposal & Correction Reviewer` (Antigravity read-only subagent)
- **Verdict:** **`ACCEPTED_FOR_ASSESSMENT_PROPOSAL_ONLY`**
- **Non-blocking implementation notes for `AUTH-028`:**
  1. `tools/security/build_postgres_candidate.py:146-153` enforces `len(manifest["layers"]) == len(parent_layers) + 1` and `[:-1]` prefix checks (and `built_static_not_cleared` is checked by `derived_image_contract.py:61` and `summarize_postgres_candidate.py:28`); update those to `+ 2` / `[:-2]` when adding the `RUN apk` layer.
  2. If `check_reports.py:587` (`and exception_summary is not None`) is decoupled from the retired `AUTH-007` OpenSSL file for any residual `libxml2` High match, preserve `AUTH-022`'s bounded 30-day cap rather than making `SYNTHETIC_CI_UNREACHED_IMAGE_PACKAGES` unbounded.
