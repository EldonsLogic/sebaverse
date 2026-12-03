# AUTH-029 Option C Build-and-Scan Run (`47109443610`) — Failed in Static OCI Inspection

3 December 2026 · Branch: `antigravity/db-hold-remediation-prep-2026-12-03` · Authority: `U45` / `AUTH-029` (consumed; one attempt only).

- **Run:** https://github.com/EldonsLogic/sebaverse/actions/runs/47109443610 (job `144263936333`, `ubuntu-24.04`, attempt `1`, conclusion: **`failure`**)
- **Exact source:** `255dc0722ebf167a93195092b00e9d96f528eec6` on `codex/postgres-option-c-authorized-20261203` (pushed once after independent preparation acceptance `fe49685`)
- **Independent verdict:** **`FAILED_IN_STATIC_OCI_INSPECTION_NOT_CLEARED`** ([postgres-option-c-review-47109443610.json](postgres-option-c-review-47109443610.json))
- **Artifact:** ID `15721780459` (`postgres-option-c-evidence`, 1110 bytes, digest `sha256:e874401b4cfb6aa3c3f1b91fbdd745d98e5b4388b94d5ba03260f54f00a29843`), containing `apk-verification.json`, preserved under [postgres-option-c-run-47109443610/](postgres-option-c-run-47109443610/).

## What Succeeded vs. Exact Failure Cause

1. **Succeeded on Ubuntu 24.04:**
   - 34/34 portable unit tests (`test_postgres_option_c.py`) passed.
   - Host downloaded and cryptographically verified all 5 Alpine `v3.24/main/x86_64` `.apk` packages (`signature_verified: true`, exact SHA-256 + RSA `6165ee59` + `.PKGINFO`).
   - Offline `--network none` exec-form `RUN --mount=type=bind,source=apks,target=/tmp/sebaverse-apks,readonly ["/sbin/apk", "add", "--no-network", "--no-scripts", "--no-cache", "--upgrade", ...]` succeeded (`DNS: transient error` proved zero network egress; upgraded all 5 packages: `libcrypto3 3.5.9-r0 -> 3.5.10-r0`, `libssl3 3.5.9-r0 -> 3.5.10-r0`, `busybox 1.37.0-r31 -> 1.37.0-r32`, `ssl_client 1.37.0-r31 -> 1.37.0-r32`, `busybox-binsh 1.37.0-r31 -> 1.37.0-r32`; `OK: 225.3 MiB in 45 packages`), stubbed `gosu`, and exported OCI manifest `sha256:a4c65360...`.
   - Static OCI layout/blob digest, manifest/config/parent-layer lineage, and final `COPY` layer (`usr/local/bin/gosu`) checks passed.
2. **Exact failure cause:**
   - `tools/proofs/postgres_option_c.py:640` raised `ValueError: Unexpected non-directory member in APK layer: lib/apk/db/scripts.tar.gz`.
   - `APK_DB_ALLOWED_PATHS` allowed `lib/apk/db/scripts.tar`, whereas Alpine 3.24 (`apk-tools 3.x`) writes `lib/apk/db/scripts.tar.gz`.
   - Downstream Syft/Grype/KEV scanning (Steps 8–9) was `skipped`; PostgreSQL was never started. Option C image clearance is **not** established.

## Bounded Recovery Proposal (Awaits Founder `AUTH-030` — Not Executed)

`AUTH-029` is consumed; `codex/postgres-option-c-authorized-20261203` remains frozen at `255dc0722ebf167a93195092b00e9d96f528eec6` alongside all three prior consumed refs (`7693448`, `6fc338b`, `21a5329`).

**Proposed minimal recovery (`AUTH-030`):**
1. Update `tools/proofs/postgres_option_c.py` to add `"lib/apk/db/scripts.tar.gz"` to `APK_DB_ALLOWED_PATHS` and collect all unexpected APK-layer members into a sorted list before raising (so any other unexpected file would be reported in full).
2. Add portable unit tests in `tools/tests/test_postgres_option_c.py` covering `lib/apk/db/scripts.tar.gz` and multi-member error reporting.
3. Switch `.github/workflows/postgres-option-c-scan.yml` trigger to new absent ref `codex/postgres-option-c-authorized-20261203-r2`, obtain fresh independent preparation review, and run **one** authorized build-and-scan attempt under `AUTH-030` (still no PostgreSQL startup, no `AUTH-007` rebinding, no held-PR merges).
