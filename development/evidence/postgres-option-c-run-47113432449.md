# AUTH-030 Option C Recovery Run (`47113432449`) — Complete APK-Layer Enumeration (`var/log/apk.log` only)

3 December 2026 · Branch: `antigravity/db-hold-remediation-prep-2026-12-03` · Authority: `U46` / `AUTH-030` (consumed; one attempt only).

- **Run:** https://github.com/EldonsLogic/sebaverse/actions/runs/47113432449 (attempt `1`, `codex/postgres-option-c-authorized-20261203-r2` @ `46437022299fca3505564c8fc4dcfc1e62d87aef`, conclusion: **`failure`**)
- **Status:** **`FAILED_IN_STATIC_OCI_INSPECTION_NOT_CLEARED`** (Syft/Grype and PostgreSQL did not run; evidence preserved under [postgres-option-c-run-47113432449/](postgres-option-c-run-47113432449/)).

## Exact Observed Result

1. **Succeeded:** 36/36 portable tests; host RSA/SHA-256/PKGINFO verification of all 5 Alpine `v3.24/main` `.apk` packages; offline `--network none` exec-form `/sbin/apk` build (DNS blocked; upgraded all 5 packages; stubbed `gosu`; exported OCI manifest `sha256:f9846424...`); OCI layout, parent-layer lineage, final `COPY gosu` layer, and `lib/apk/db/scripts.tar.gz` check.
2. **Exact failure (complete enumeration):**
   - `ValueError: APK layer validation failed (unexpected non-directory members: ['var/log/apk.log'])`
   - Because `inspect_oci_archive()` now collects **all** leftover `.apk` members and **all** unexpected non-directory members in one pass, this confirms **`var/log/apk.log` (Alpine `apk`'s transaction log) is the sole remaining unexpected file in the entire APK layer** and there are **zero** leftover `.apk` files.

## Bounded Next Option (Awaits Explicit Founder Decision — `AUTH-031`)

Because two Option C CI attempts (`AUTH-029` run `47109443610` and `AUTH-030` run `47113432449`) have now been used, no automatic retry was performed. All five consumed execution refs remain frozen untouched (`4643702`, `255dc07`, `7693448`, `6fc338b`, `21a5329`).

- **Option 1 (recommended to complete the Syft/Grype scan):** Authorize `AUTH-031` to add `"var/log/apk.log"` to `APK_DB_ALLOWED_PATHS` (1 line + 1 unit test), independently review, and run **one** final build-and-scan attempt on new absent ref `codex/postgres-option-c-authorized-20261203-r3` (same boundaries: zero PostgreSQL startup, zero `AUTH-007` rebinding, zero held-PR merges).
- **Option 2 (conservative pause):** Stop Option C retries here and wait for Docker Official Images' next post-`2026-12-01` rebuild of `postgres:17.12-alpine3.24`.
