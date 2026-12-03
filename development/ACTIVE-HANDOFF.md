# Handover checkpoint — AUTH-030 Option C r2 run 47113432449 complete enumeration (`var/log/apk.log` only) — 3 December 2026

Working branch: `antigravity/db-hold-remediation-prep-2026-12-03`. No active writers remain. All 27 `AUTH-007` files, `main` (`eaf7a88`), and held PRs #20–23 remain untouched.

## Completed in this unit

- Recorded `U46` (`sources/db-hold-option-c-r2-instruction.md`) and `AUTH-030` (`development/APPROVALS.md`), applied minimal `lib/apk/db/scripts.tar.gz` + collect-all-unexpected-members fix (`4643702`), independently reviewed (`ACCEPTED_FOR_OPTION_C_R2_SINGLE_BUILD_AND_SCAN_ATTEMPT`, 36/36 portable tests, 288 foundation tests), and pushed once to `codex/postgres-option-c-authorized-20261203-r2`.
- Run `47113432449` (attempt 1) succeeded through 36/36 tests, host APK verification, offline `--network none` exec-form `/sbin/apk` build (manifest `sha256:f9846424...`), OCI lineage, `COPY gosu`, and `lib/apk/db/scripts.tar.gz`, then failed in static OCI inspection with complete enumeration: `unexpected non-directory members: ['var/log/apk.log']` (zero leftover `.apk` files). Syft/Grype and PostgreSQL did not run. Preserved under `development/evidence/postgres-option-c-run-47113432449/`.

## Preserved refs & next action

- **Do NOT touch any of the 5 consumed execution refs:** `codex/postgres-option-c-authorized-20261203-r2` (`4643702`), `codex/postgres-option-c-authorized-20261203` (`255dc07`), `codex/worker-proof-authorized-20261203-r2` (`7693448`), `codex/worker-proof-authorized-20261203` (`6fc338b`), `codex/cgroup-proof-authorized-20261202` (`21a5329`).
- **Next action:** Await explicit founder choice between Option 1 (`AUTH-031`: add `"var/log/apk.log"` to `APK_DB_ALLOWED_PATHS`, review, and run one build-and-scan attempt on new absent `codex/postgres-option-c-authorized-20261203-r3`) or Option 2 (wait for official post-`2026-12-01` `postgres:17.12-alpine3.24` rebuild).
- **Next command:** `git status -sb && git log -4 --oneline && python3 tools/brief.py DEV-010`.
