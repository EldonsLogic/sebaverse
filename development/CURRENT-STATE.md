# Current checkpoint — 3 December 2026

Branch `antigravity/db-hold-remediation-prep-2026-12-03`. Under `U46` / `AUTH-030` (consumed), Option C `r2` source `46437022299fca3505564c8fc4dcfc1e62d87aef` ran once as GitHub Actions run `47113432449` (attempt 1, Ubuntu 24.04) on `codex/postgres-option-c-authorized-20261203-r2`.

**Actual result:** **`failure`** in static OCI inspection with complete APK-layer enumeration: `ValueError: APK layer validation failed (unexpected non-directory members: ['var/log/apk.log'])` (zero leftover `.apk` files; `lib/apk/db/scripts.tar.gz` passed; `var/log/apk.log` is the sole remaining unexpected path). Syft/Grype and PostgreSQL did not run; image not cleared. Evidence: `development/evidence/postgres-option-c-run-47113432449.md`.

Preserve ALL FIVE consumed execution refs unchanged (never push, rerun, delete, or recreate): `codex/postgres-option-c-authorized-20261203-r2` (`4643702`), `codex/postgres-option-c-authorized-20261203` (`255dc07`), `codex/worker-proof-authorized-20261203-r2` (`7693448`), `codex/worker-proof-authorized-20261203` (`6fc338b`), `codex/cgroup-proof-authorized-20261202` (`21a5329`). All 27 `AUTH-007` files, `main` (`eaf7a88`), and held PRs #20–23 remain untouched.

Next (two Option C attempts used; awaits explicit founder choice): Option 1 — authorize `AUTH-031` to add `"var/log/apk.log"` to `APK_DB_ALLOWED_PATHS` (1 line + test + review) and run one final build-and-scan attempt on new absent `codex/postgres-option-c-authorized-20261203-r3`; or Option 2 — pause Option C and wait for Docker Official Images' next post-`2026-12-01` `postgres:17.12-alpine3.24` rebuild.
