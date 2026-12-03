# Current checkpoint — 3 December 2026

Preparation branch `antigravity/db-hold-remediation-prep-2026-12-03`, based on `998495a` (`antigravity/worker-cleanup-recovery-2026-12-03`). Recorded `U44` / `AUTH-028` (preparation only).

**Explicit pre-use policy block (`development/evidence/db-hold-prep-policy-block-2026-12-03.md`):** Existing Sebaverse pre-use policy (`infra/local/postgres/README.md:7`, `Dockerfile:1`, `build_postgres_candidate.py:58-60,85,146-147`, `derived_image_contract.py:57,76-80`) explicitly forbids `RUN` inside an un-cleared parent image. Executing `RUN apk ...` inside `postgres:17.12-alpine3.24` executes both blocked `busybox 1.37.0-r31` (`CVE-2026-140044` High) and `libcrypto3`/`libssl3 3.5.9-r0` (`CVE-2026-120666` Unknown + `AUTH-007` High). Live Alpine `v3.24/main` also confirms `apk-tools-static 3.0.11-r0` (`2026-11-30`) predates `openssl-libs-static 3.5.10-r0` (`2026-12-01`).

Parallel read-only inspections verified all 5 target Alpine `v3.24/main/x86_64` `.apk` artifacts (`Verified OK` against Alpine RSA key `6165ee59`, closed 5-package dependency graph, exact SHA-256 hashes, only `busybox-1.37.0-r32.apk` carries `.post-install`/`.post-upgrade`/`.trigger` scripts) and enumerated all 9 affected review-binding surfaces (including `AUTH-007` 27-file `source_inputs` and `AUTH-022` `check_reports.py:587` coupling).

Per `U44`, no recipe, digest, security script, or review binding was modified and no gate was weakened. All three consumed execution refs (`7693448`, `6fc338b`, `21a5329`), `AUTH-026` evidence + correction note, `main` (`eaf7a88`), and held PRs #20–23 remain untouched.

Next: founder chooses among Option A (zero-execution static Python OCI overlay, no `RUN`, `--network none`), Option B (wait for Docker Official Images' post-`2026-12-01` `17.12-alpine3.24` rebuild, recommended conservative default), or Option C (explicit founder waiver for one offline `--network none` `RUN /sbin/apk add --no-network --no-scripts` layer in disposable synthetic-CI).

U45/AUTH-029 Option C preparation accepted (`255dc0722ebf167a93195092b00e9d96f528eec6`, 34/34 portable tests, review JSON recorded); pushing once to absent `codex/postgres-option-c-authorized-20261203` for the single authorized build-and-scan attempt (no PostgreSQL startup).
