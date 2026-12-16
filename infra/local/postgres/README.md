# Option C derived PostgreSQL image recipe (AUTH-033)

DEV-006 / AUTH-033 (founder source U49); R054/R075/R078/R094/R097/R098. This recipe integrates the Option C offline verified APK bootstrap into `infra/local/postgres/` for synthetic F2 CI. Every built OCI archive must still pass fresh cataloging, vulnerability scanning, and pre-use policy checks before PostgreSQL execution.

## Derivation summary

- **Parent image**: `docker.io/library/postgres@sha256:e80acae3f1109e8e4533618b594918936f2858c63afc7204c4773148a673add8` (`17.12-alpine3.24`, `linux/amd64`, index `sha256:f9cf3e1f0066f0eb0c48707d864f0ac5941e9ff454a072077d97a4d278d07d73`).
- **Offline APK upgrade**: `Dockerfile` runs exec-form `/sbin/apk add --no-network --no-scripts --no-cache --upgrade` over a read-only bind mount of 7 host-verified Alpine v3.24 `x86_64` packages declared in `manifest.json` (`libcrypto3-3.5.10-r0`, `libssl3-3.5.10-r0`, `busybox-1.37.0-r32`, `busybox-binsh-1.37.0-r32`, `ssl_client-1.37.0-r32`, `libxml2-2.13.9-r5`, `krb5-libs-1.22.4-r0`). It never invokes `/bin/sh` and builds with `--network none`.
- **Host-side verification**: Each APK is checked for exact size, SHA-256, RSA signature against `alpine-6165ee59.rsa.pub`, allowed dependencies, allowed control scripts, and expected data entries before build.
- **Non-root `gosu` replacement**: `/usr/local/bin/gosu` is replaced with the authored deterministic stub `gosu-disabled.sh` (mode `0755`, exits `126`) and the image selects `USER postgres`. Root startup is intentionally unsupported.

## Evidence and limitations

- Isolated Option C verification receipt: `development/evidence/postgres-option-c-run-47133102989.md` (derived manifest `sha256:afd405642a3b9178deae47054b32379b4ea0dfb3dc5a080d0df9d53a5bdb1e14`).
- Replacing files in upper OCI layers does not remove historical bytes from lower parent layers; no whole-archive eradication, redistribution clearance, or production hardening is claimed.
- Observed OCI output digests can differ across builds; each actual build artifact must be bound and verified independently. No reproducible-release build claim is made.
- Active synthetic OpenSSL exception config (`infra/synthetic-openssl-review.json`, AUTH-007) has been retired; historical docs and evidence remain preserved.

## Exact maintained-package repair (16 December 2026)

The seventh APK replaces the installed Kerberos library package. Parent and the preceding six package pins remain unchanged. Preparation evidence and the exact release notices are under `development/evidence/krb5-repair-assessment-2026-12-16/`. The historical receipt above describes its original artifact, not this changed recipe. Every new image must pass the unchanged current artifact-bound pre-use gate. Include the preserved notices with any distributed OCI archive.
