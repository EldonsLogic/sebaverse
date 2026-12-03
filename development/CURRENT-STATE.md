# Current checkpoint — 3 December 2026

Branch `antigravity/db-hold-remediation-prep-2026-12-03`. Under `U45` / `AUTH-029` (consumed), Option C source `255dc0722ebf167a93195092b00e9d96f528eec6` (independently accepted in `fe49685`) ran once as GitHub Actions run `47109443610` (attempt 1, Ubuntu 24.04) on `codex/postgres-option-c-authorized-20261203`.

**Actual result:** **`failure`** in Step 7 (`Build OCI archive offline ... and statically inspect`). Independent review verdict: **`FAILED_IN_STATIC_OCI_INSPECTION_NOT_CLEARED`** (`development/evidence/postgres-option-c-run-47109443610.md`, `development/evidence/postgres-option-c-review-47109443610.json`).
- **Succeeded:** 34/34 portable tests; host RSA/SHA-256/PKGINFO verification of all 5 Alpine `v3.24/main` `.apk` packages (`apk-verification.json`, artifact `15721780459`); offline `--network none` exec-form `/sbin/apk add --no-network --no-scripts --no-cache --upgrade` build (DNS blocked; upgraded all 5 packages; stubbed `gosu`; exported OCI manifest `sha256:a4c65360...`); OCI layout, parent-layer lineage, and final `COPY gosu` checks.
- **Exact failure cause:** `inspect_oci_archive()` rejected `lib/apk/db/scripts.tar.gz` because `APK_DB_ALLOWED_PATHS` listed `lib/apk/db/scripts.tar` whereas Alpine 3.24 (`apk-tools 3.x`) writes `scripts.tar.gz`. Syft/Grype and PostgreSQL did not run; image is not cleared.

Preserve ALL FOUR consumed execution refs unchanged (never push, rerun, delete, or recreate): `codex/postgres-option-c-authorized-20261203` (`255dc07`), `codex/worker-proof-authorized-20261203-r2` (`7693448`), `codex/worker-proof-authorized-20261203` (`6fc338b`), `codex/cgroup-proof-authorized-20261202` (`21a5329`). All 27 `AUTH-007` files, `main` (`eaf7a88`), and held PRs #20–23 remain untouched.

Next: seek explicit founder authorization (`AUTH-030`) to add `lib/apk/db/scripts.tar.gz` to `APK_DB_ALLOWED_PATHS`, collect all unexpected APK-layer members before raising, add unit tests, obtain fresh independent review, and run **one** build-and-scan attempt on new absent ref `codex/postgres-option-c-authorized-20261203-r2`.
