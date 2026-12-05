# DEV-010 — Scanner A2 notice inventory and definitions design note, 5 December 2026

AUTH-034. Static preparation only: nothing installed or run. Package facts come from the signature-verified Alpine v3.24 indexes and the 24 apks checked against the pinned Alpine key (`infra/local/scanner-alpine/manifest.json`). License strings are Alpine's declared SPDX-style labels, not independent legal review.

## Package licenses and install scripts
| Package | Version | Repo | Declared license | Control scripts (skipped by --no-scripts) |
|---|---|---|---|---|
| clamav-scanner | 1.4.7-r0 | community | GPL-2.0-only | none |
| clamav-libs | 1.4.7-r0 | community | GPL-2.0-only | none |
| freshclam | 1.4.7-r0 | community | GPL-2.0-only | .pre-install |
| brotli-libs | 1.2.1-r0 | main | MIT | none |
| c-ares | 1.34.9-r0 | main | MIT | none |
| json-c | 0.18-r1 | main | MIT | none |
| libbz2 | 1.0.8-r6 | main | bzip2-1.0.6 | none |
| libcrypto3 | 3.5.10-r0 | main | Apache-2.0 | none |
| libcurl | 8.23.0-r0 | main | curl | none |
| libgcc | 15.2.0-r5 | main | GPL-2.0-or-later AND LGPL-2.1-or-later | none |
| libidn2 | 2.3.8-r0 | main | GPL-2.0-or-later OR LGPL-3.0-or-later | none |
| libmspack | 0.11_alpha-r1 | community | LGPL-2.1-only | none |
| libpsl | 0.21.5-r3 | main | MIT | none |
| libssl3 | 3.5.10-r0 | main | Apache-2.0 | none |
| libunistring | 1.4.2-r0 | main | GPL-2.0-or-later OR LGPL-3.0-or-later | none |
| libxml2 | 2.13.9-r5 | main | MIT | none |
| nghttp2-libs | 1.70.0-r0 | main | MIT | none |
| pcre2 | 10.49-r0 | main | BSD-3-Clause | none |
| xz-libs | 5.8.5-r0 | main | GPL-2.0-or-later AND 0BSD AND Public-Domain AND LGPL-2.1-or-later | none |
| zlib | 1.4-r0 | main | Zlib | none |
| zstd-libs | 1.6.0-r1 | main | BSD-3-Clause OR GPL-2.0-or-later | none |
| busybox | 1.37.0-r32 | main | GPL-2.0-only | .post-install, .post-upgrade, .trigger |
| busybox-binsh | 1.37.0-r32 | main | GPL-2.0-only | none |
| ssl_client | 1.37.0-r32 | main | GPL-2.0-only | none |

Base image `alpine:3.24` (3.24.4-r0) adds musl (MIT), ca-certificates-bundle (MPL-2.0 AND MIT), apk-tools, alpine-baselayout and others, unchanged except the six stale packages the build upgrades (libcrypto3, libssl3, busybox, busybox-binsh, ssl_client, zlib; parent had openssl 3.5.9-r0 and busybox r31).

## Obligations to carry into the notice record (not satisfied by this note)
- ClamAV (GPL-2.0-only): ship license text, provide corresponding source on request or by pinned Alpine `aports` source reference; patches in Alpine's `clamav` recipe not yet read. Internal use in a private worker triggers fewer duties than redistribution; any image distributed outside the operator needs source-offer handling.
- libmspack (LGPL-2.1-only), libgcc/libstdc++ (GPL with runtime exceptions), libidn2/libunistring (dual GPL/LGPL): keep notices; dynamic linking.
- libcrypto3/libssl3 (Apache-2.0), libxml2/curl/nghttp2/c-ares/json-c/brotli/zlib (permissive): keep notices.
- `clamav-libunrar` (unRAR license) is deliberately NOT in the set: its terms restrict use for building a RAR-compatible compressor and are not an open-source license; RAR archives therefore stay unscanned and must be rejected by the broker, not parsed.
- libclamav bundles Rust crates (and possibly vendored C code). The embedded-component inventory output (`embedded-components.json`, heuristic) feeds a later license review; the GPLv2 compatibility of Apache-only crates was already an open item in the Fedora review and is open here too.

## Definitions design note (no download, no execution)
- Engine needs signature databases (`main.cvd`, `daily.cvd`/`.cld`, `bytecode.cvd`). They are produced by Cisco Talos and verified by libclamav's built-in signing key; distribution is via the official ClamAV database CDN.
- **Open rights question (R041, U39):** the engine is GPL, but the rights to use and mirror the official signature databases commercially are governed by separate Talos/ClamAV terms that I have NOT read or verified. Resolve before any definitions are obtained. Do not assume GPL covers the databases.
- Intended design if rights allow: a separate trusted fetcher outside the worker obtains databases, verifies CVD signatures and a maximum age (for example reject older than a reviewed number of days), promotes them atomically to a read-only volume; the scan worker has no network and never runs `freshclam`. `freshclam` is installed only because `clamav-scanner` depends on it; it must be unreachable (no egress, not invoked).
- A scan verdict must carry the definitions identity (file hashes, version numbers, signature build time) so the broker can reject stale or unknown definitions; this is audit finding 5 in [runtime-bypass-audit-2026-12-05.md](runtime-bypass-audit-2026-12-05.md).
- Missing, corrupt or stale definitions, scanner unavailable, timeout, partial or encrypted/limit-exceeded results must all map to not-clean with zero parser invocations. These cases are NOT RUN here.
