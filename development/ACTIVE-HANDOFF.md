# Handover checkpoint — AUTH-029 Option C run 47109443610 failed in static OCI inspection — 3 December 2026

Working branch: `antigravity/db-hold-remediation-prep-2026-12-03`. No active writers remain. All 27 `AUTH-007` files, `main` (`eaf7a88`), and held PRs #20–23 remain untouched.

## Completed in this unit

1. **AUTH-029 Option C implementation & independent preparation acceptance (`255dc07` -> `fe49685`):**
   - Parallel workers implemented `tools/proofs/postgres_option_c.py` and `tools/tests/test_postgres_option_c.py` (34/34 portable tests pass) alongside `infra/local/postgres-option-c/{manifest.json,Dockerfile,alpine-6165ee59.rsa.pub}` and `.github/workflows/postgres-option-c-scan.yml`.
   - Fresh independent preparation reviewer caught 3 pre-flight bugs (`KEV_URL`, `etc/apk/world`, `summarize-scan` defaults), all fixed and re-verified (`ACCEPTED_FOR_OPTION_C_SINGLE_BUILD_AND_SCAN_ATTEMPT`).
2. **Single authorized build-and-scan run (`47109443610`) & independent live-run review:**
   - Pushed exact `255dc0722ebf167a93195092b00e9d96f528eec6` once to `codex/postgres-option-c-authorized-20261203`.
   - Run `47109443610` (attempt 1, job `144263936333`) finished with **`failure`** in Step 7 (`ValueError: Unexpected non-directory member in APK layer: lib/apk/db/scripts.tar.gz`).
   - Host APK verification (artifact `15721780459`, `sha256:e874401b...`) and offline `--network none` exec-form `/sbin/apk` build (upgrading all 5 packages, stubbing `gosu`, exporting OCI manifest `sha256:a4c65360...`) both succeeded; Syft/Grype (Steps 8–9) and PostgreSQL did not run.
   - Independent live-run reviewer (`Independent Option C Run 47109443610 Reviewer`) verified live metadata, artifact digest, and all 4 consumed refs, issuing verdict **`FAILED_IN_STATIC_OCI_INSPECTION_NOT_CLEARED`**.
   - Preserved evidence in `development/evidence/postgres-option-c-run-47109443610.md`, `development/evidence/postgres-option-c-review-47109443610.json`, and `development/evidence/postgres-option-c-run-47109443610/`.

## Preserved refs & next action

- **Do NOT touch any of the 4 consumed execution refs:** `codex/postgres-option-c-authorized-20261203` (`255dc07`), `codex/worker-proof-authorized-20261203-r2` (`7693448`), `codex/worker-proof-authorized-20261203` (`6fc338b`), `codex/cgroup-proof-authorized-20261202` (`21a5329`).
- **Next action:** Await explicit founder `AUTH-030` approval for the minimal inspector fix (`lib/apk/db/scripts.tar.gz` + collect-all-unexpected-members + unit tests + fresh review) and one build-and-scan attempt on new absent ref `codex/postgres-option-c-authorized-20261203-r2`.
- **Next command:** `git status -sb && git log -4 --oneline && python3 tools/brief.py DEV-010`.
