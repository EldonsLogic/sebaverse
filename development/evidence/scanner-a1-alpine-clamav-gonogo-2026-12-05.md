# DEV-010 — Scanner Unit A1 go/no-go: Alpine v3.24 ClamAV metadata, 5 December 2026

Authorized by the founder in chat ("Yes, authorize A1") for the question in [scanner-pdf-recovery-decision-2026-12-05.md](scanner-pdf-recovery-decision-2026-12-05.md). Scope kept: read only the signed `APKINDEX` metadata; no package downloaded, nothing installed, built, executed or scanned, no CI, no budget renewed, consumed refs untouched. Single pass, no retries. Raw files were kept in session scratch only (not in Git); the hashes below identify them.

## What was fetched (data only)
- `https://dl-cdn.alpinelinux.org/alpine/v3.24/main/x86_64/APKINDEX.tar.gz` sha256 `5417b3dac26b2e97d213626810f93ce4a037bd5f0fa0dd859e6eb45c012b3801`, 528,783 bytes
- `https://dl-cdn.alpinelinux.org/alpine/v3.24/community/x86_64/APKINDEX.tar.gz` sha256 `5680ddd8ae5c0d7900d01b300868a8a07df57476acd4770a62a0afb9bce08e54`, 2,521,017 bytes
- Alpine signing key from the official URL already pinned in `infra/local/postgres-option-c/manifest.json`; sha256 `207e4696d3c05f7cb05966aee557307151f1f00217af4143c1bcaf33b8df733f` matches that pinned value.

## Signature result
Both indexes carry `.SIGN.RSA.alpine-devel@lists.alpinelinux.org-6165ee59.rsa.pub`. Splitting the gzip stream and verifying the control segment with `openssl dgst -sha1 -verify` against the pinned key returned **Verified OK** for main and community. This authenticates the index, not any package payload; payload signatures are A2 work. Index repository snapshot: `v3.24.4-269-g5504df8c8b3`.

## Result: ClamAV package set
`clamav`, `clamav-libs`, `clamav-scanner`, `clamav-daemon`, `freshclam`, `clamav-clamdscan` and `clamav-libunrar` are all **1.4.7-r0**, community, license GPL-2.0-only, origin `clamav`, same source commit `b1b3bfe3756fbac5029deaba411987817c059d89` in the index. 1.4.7 is the LTS line the earlier research identified as current; the same earlier research says 1.5.5 is latest. Current support status under the official end-of-life policy was not re-read in this unit.

`clamav-libs` (14,269,149 bytes) depends on `libcrypto.so.3`, `libssl.so.3`, `libxml2.so.2`, libcurl, json-c, libmspack, pcre2, bzip2, zlib, libgcc. Index versions of the two blocking libraries: **libcrypto3/libssl3 3.5.10-r0, libxml2 2.13.9-r5**, the same fixed versions reviewed for PostgreSQL under AUTH-032/033 (main).

Resolved closure (32 packages, zero unresolved dependencies, computed by script from the verified indexes): brotli-libs 1.2.1-r0, busybox 1.37.0-r32, c-ares 1.34.9-r0, ca-certificates-bundle 20261020-r0, clamav family 1.4.7-r0 (7), json-c 0.18-r1, libbz2 1.0.8-r6, libcrypto3 3.5.10-r0, libcurl 8.23.0-r0, libgcc 15.2.0-r5, libidn2 2.3.8-r0, libmspack 0.11_alpha-r1, libncursesw/ncurses-terminfo-base 6.6_p20260516-r0, libpsl 0.21.5-r3, libssl3 3.5.10-r0, libstdc++ 15.2.0-r5, libunistring 1.4.2-r0, libxml2 2.13.9-r5, musl 1.2.6-r3, musl-fts 1.2.7-r7, nghttp2-libs 1.70.0-r0, pcre2 10.49-r0, xz-libs 5.8.5-r0, zlib 1.4-r0, zstd-libs 1.6.0-r1. Licenses are GPL-2.0, LGPL-2.1, MIT, BSD, Apache-2.0, MPL-2.0, curl, Zlib, X11, mixed GPL/LGPL: all open source; commercial use obligations (GPL/LGPL notices and source offers) need the A2 notice inventory. Zero spend.

## Verdict: GO to A2 (conditional), not a qualification
The index shows a viable closure whose two previously blocking libraries are at fixed versions. Nothing here shows the scanner is safe or qualified.

Not known and carried into A2:
1. Package payload signatures and checksums (only the index is verified); the `C:` values are SHA-1 control-segment checksums, not the SHA-256 identity A2 must record.
2. Install scripts/triggers of `clamav-daemon`, `freshclam`, `clamav-scanner` (user/group creation); with `--no-scripts` those are skipped and the needed uid/gid and directories must be designed and reviewed.
3. Advisory dispositions for libraries new to this repo's scans: libcurl 8.23.0, nghttp2, libmspack 0.11_alpha (separate package, which is useful), pcre2, c-ares, libidn2, xz, zstd, brotli, and bundled Rust crates inside libclamav (embedded code, which Syft/Grype may miss; an embedded-component inventory is required).
4. Base: a newly pinned Alpine 3.24 base image digest, reviewed separately (not the PostgreSQL image). Note `busybox` has the open Medium `CVE-2025-60876` seen on the PostgreSQL image.
5. Definitions: official signed `cvd`, rights, freshness, read-only offline promotion; `freshclam` must not run in the worker.
6. Source/patches/notices: Alpine `aports` build recipe for `clamav` and patch set, not read.
7. Current official ClamAV EOL/support status for 1.4.7 and whether CVEs fixed in later 1.4.x exist that Alpine lacks.

## Decision requested next
Authorize **A2** as specified in the recovery decision (one engineering day, two static correction cycles, one CI scan attempt on a new reserved ref after recorded independent preparation review, stop on any High/Critical/KEV/unknown). Alternatives unchanged: wait for a fixed Fedora OpenSSL package, or the official static installer route. A2 is not started.
