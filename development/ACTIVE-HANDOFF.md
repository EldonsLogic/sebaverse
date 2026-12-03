# Handover checkpoint — AUTH-028 pre-use policy block & bounded alternatives — 3 December 2026

Working branch: `antigravity/db-hold-remediation-prep-2026-12-03`, branched from `998495a02f9a9f0eb52b3e520a424e56eba3fb25`. No active writers remain. Zero runtime files, digests, Dockerfiles, security scripts, review JSONs, exception dates, or thresholds were modified.

## Completed in this unit

- Recorded `U44` (`sources/db-hold-prep-instruction.md`) and `AUTH-028` (`development/APPROVALS.md`, preparation only).
- Parallel read-only audits (`Alpine APK Provenance Inspector` + `Policy & Binding Auditor`) verified:
  1. **Bootstrap safety:** Existing pre-use policy (`infra/local/postgres/README.md:7`, `Dockerfile:1`, `build_postgres_candidate.py:58-60,85,146-147`, `derived_image_contract.py:57,76-80`) explicitly prohibits `RUN` inside an un-cleared parent image. Running `apk` inside `17.12-alpine3.24` executes blocked `busybox 1.37.0-r31` and `libcrypto3`/`libssl3 3.5.9-r0`; `apk-tools-static 3.0.11-r0` (`2026-11-30`) also predates `openssl-libs-static 3.5.10-r0` (`2026-12-01`).
  2. **Package provenance:** All 5 target Alpine `v3.24/main/x86_64` `.apk` artifacts verified `Verified OK` against Alpine RSA key `6165ee59` (`207e4696...`), with exact SHA-256 hashes, closed 5-package dependency graph, exact file lists (50 total entries), and control scripts only on `busybox-1.37.0-r32.apk` (`.post-install`, `.post-upgrade`, `.trigger`).
  3. **Network restrictions:** Docker default build network does not restrict egress; any authorized local-APK build must host-download/RSA-verify first and run `docker build --network none`.
  4. **Policy & review bindings:** Enumerated all 9 affected binding surfaces (`images.lock.json`, `Dockerfile`, `proposal.json`, `runtime-source.json`, `synthetic-openssl-review.json` 27-file `source_inputs`, `check_reports.py:283,587`, `build_postgres_candidate.py`, `derived_image_contract.py`/`inspect_postgres_files.py`, `security-reviewed-findings.json`). None were modified or re-dated.
- Documented full findings and three bounded alternatives (Option A: zero-execution static Python OCI overlay; Option B: wait for official post-`2026-12-01` `17.12-alpine3.24` rebuild; Option C: explicit founder waiver for offline `--network none` `RUN /sbin/apk add --no-network --no-scripts`) in `development/evidence/db-hold-prep-policy-block-2026-12-03.md`.

## Preserved refs & next action

- All three consumed execution refs (`codex/worker-proof-authorized-20261203-r2` @ `7693448`, `codex/worker-proof-authorized-20261203` @ `6fc338b`, `codex/cgroup-proof-authorized-20261202` @ `21a5329`), `AUTH-026` evidence + correction note, `main` (`eaf7a88`), and held PRs #20–23 remain untouched.
- **Next action:** Await explicit founder choice among Options A, B, or C in `development/evidence/db-hold-prep-policy-block-2026-12-03.md`.
- **Next command:** `git status -sb && git log -4 --oneline && python3 tools/brief.py DEV-010`.

## Pre-execution update — U45 / AUTH-029 Option C accepted for single build-and-scan attempt (3 December 2026)

Reviewed Option C source commit: `255dc0722ebf167a93195092b00e9d96f528eec6` (hashes bound in `development/evidence/postgres-option-c-prep-review-2026-12-03.json`; independent reviewer verdict `ACCEPTED_FOR_OPTION_C_SINGLE_BUILD_AND_SCAN_ATTEMPT`; 34/34 portable tests pass; all 27 `AUTH-007` files untouched; `codex/postgres-option-c-authorized-20261203` verified absent). Activating single authorized build-and-scan push next.
