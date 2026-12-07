# DEV-010 — Parser P1 (a): Debian 13 "trixie" `main` amd64 Python/glibc/libgcc closure, 6 December 2026

Authorized by the founder for one question in [pdf-worker-glibc-base-proposal-2026-12-06.md](pdf-worker-glibc-base-proposal-2026-12-06.md): read verified Debian archive metadata and compute the proposed closure. Scope kept: only `Release`/`InRelease`/`Release.gpg`/`Packages.xz` files and archive public-key files were fetched (generic client name, no project details). No `.deb`, image, or script was downloaded or run; no CI, no pins, thresholds or approved assets changed. Downloaded bytes were treated as data (isolated `GNUPGHOME`, `python3 -I`, scripts in `work/p1-debian-scripts/`). Raw receipts with sha256 are in `work/p1-debian/` (gitignored) and listed in [the JSON](parser-p1-debian-closure-2026-12-06.json). Single pass, no retries. **Scope disclosure added after independent review:** the receipts also include Debian HTML pages (`keys.html`, `secureapt.html`, a keyring page), `sources.debian.org` API files used to read keyring sources, the `trixie-security` and `trixie-updates` suites' InRelease and Packages indexes (beyond the one suite named in the authorization, used only for the security question it also asked), and a HEAD request to the security tracker. All of it is data; no `.deb`, image or keyring package was downloaded and nothing was executed.

## Suite resolved
`https://deb.debian.org/debian/dists/stable/Release` (sha256 of the pinned-path file below): Suite `stable`, **Codename `trixie`**, **Version 13.8**, Date Sat, 21 Nov 2026 09:15:44 UTC, no `Valid-Until` field, components `main contrib non-free-firmware non-free`, `No-Support-for-Architecture-all: Packages` (so `Architecture: all` packages are in `binary-all`; that index was also read, as the closure needs it). Everything after this used the pinned path `dists/trixie/`. "stable" moves; the codename does not.

## Signature and key provenance
- `dists/trixie/Release` sha256 `4a04448a…1e8d`, `InRelease` `bfacad4c…e870`, `Release.gpg` `7ec70d2e…5883`. Release is signed by three keys: Debian 12 archive key (`4CB50190…E131`), Debian 13 archive key (`B8E5F131…2265`), Debian 13 Stable Release Key (`41587F7D…9DE4`, Ed25519). `gpgv` against an isolated keyring: **GOODSIG and VALIDSIG for all three, on both `Release.gpg`+`Release` and `InRelease`.**
- Primary key fingerprints: Debian 12 archive `B8B80B5B 623EAB6A D8775C45 B7C5D7D6 350947F8`; Debian 13 archive `04B54C3C DCA79751 B16BC6B5 225629DF 75B188BD`; Debian 13 release `41587F7D B8C774BC CF131416 762F67A0 B2C39DE4`; security keys 12 `05AB9034…A0F0`, 13 `5E04A1E3…68C6`.
- Keys were fetched from `ftp-master.debian.org/keys/` (`archive-key-12/13`, `-security`, `release-13`; sha256s in the JSON).
- **Cross-checked:** (1) fingerprint text on `ftp-master.debian.org/keys.html` matches the primary fingerprints above; (2) key blocks extracted from the `debian-archive-keyring 2025.1` source files (`active-keys/add-trixie-*`, `add-bookworm-*`, host `sources.debian.org`) produce the same fingerprints. **Not cross-checked:** any out-of-band root (installed keyring package, signed mail, other trust path). All sources are Debian hosts over TLS, so trust rests on Debian's site and TLS, not on an independent anchor. Honest level: "consistent across two Debian-controlled hosts", not "independently attested".
- Security suite `trixie-security` InRelease (Valid-Until 13 Dec 2026) and `trixie-updates` InRelease (Valid-Until 13 Dec 2026): GOODSIG/VALIDSIG with the same two archive-key families (security keys 12 and 13; updates keys 12 and 13).
- Packages index chain: `main/binary-amd64/Packages.xz` sha256 `be3d7d96…7412` (9,679,304 bytes) and `binary-all` `bb4c324e…0526` match the signed Release; the security and updates indexes also match their Release hashes. This authenticates the index, not any `.deb` payload (those carry `SHA256` and `Size` in the index and must be re-verified at P2).

## Proposed closure
Roots: `libc6`, `libgcc-s1`, `python3.13-minimal`, `libpython3.13-minimal`. The distro default is **CPython 3.13** (`python3` 3.13.5-1 depends on `python3.13`; interpreter packages are `3.13.5-2+deb13u5`). That differs from the "CPython 3.12" wording in `direct-candidate.json`; wheel is `py3-none` but its `Requires-Python` is still unchecked. Dependencies resolved over `main` amd64 plus arch:all, Pre-Depends and Depends, version constraints honored, first satisfiable alternative (or one already selected). Zero unsatisfied dependencies.

| Variant | Packages | Total .deb size | Unsatisfied |
|---|---|---|---|
| V1 python3.13-minimal + libpython3.13-minimal | **10** | 9,365,508 bytes | 0 |
| V2 V1 + libpython3.13-stdlib | **25** | 14,504,436 bytes | 0 |

All packages are in `main`; none is `Essential`; priorities optional/standard except `debconf` and `tzdata` (required), `netbase`/`readline-common` (important). Alternative choices recorded: `media-types | mime-support` -> `media-types`; `debconf | debconf-2.0` -> `debconf` (both V2 only). No virtual provider was needed.

V1 (10): gcc-14-base 14.2.0-19, libc6 2.41-12+deb13u5, libexpat1 2.9.0-1~deb13u1, libgcc-s1 14.2.0-19, libpython3.13-minimal 3.13.5-2+deb13u5, libssl3t64 3.5.9-1~deb13u1, libzstd1 1.5.7+dfsg-1, openssl-provider-legacy 3.5.9-1~deb13u1, python3.13-minimal 3.13.5-2+deb13u5, zlib1g 1:1.3.dfsg+really1.3.1-1+deb13u1.

V2 adds (15): debconf 1.5.91, libbz2-1.0 1.0.8-6, libdb5.3t64 5.3.28+dfsg2-9, libffi8 3.4.8-2, liblzma5 5.8.1-1+deb13u2, libncursesw6 and libtinfo6 6.5+20250216-2, libpython3.13-stdlib 3.13.5-2+deb13u5, libreadline8t64 8.2-6, libsqlite3-0 3.46.1-7+deb13u2, libuuid1 2.41.5-0+deb13u1, media-types 13.0.0, netbase 6.5, readline-common 8.2-6, tzdata 2026f-0+deb13u1.

Full per-package name, version, architecture, Filename, Size, SHA256, Section, Priority, Essential, Depends: see the JSON (`closures.V1.packages`, `closures.V2.packages`).

Notable libraries and why (from Depends only; file lists were not read, so which module links which library is inference):
- **OpenSSL: `libssl3t64` 3.5.9-1~deb13u1 and `openssl-provider-legacy` 3.5.9-1~deb13u1, present in both variants.** `libpython3.13-minimal` depends on `libssl3t64 (>= 3.4.0)` (inference: `_hashlib`/`hashlib`). `libcrypto` is inside `libssl3t64` in Debian. The legacy provider is a hard Depends of `libssl3t64`.
- expat: `libexpat1` 2.9.0-1~deb13u1 (needed by `python3.13-minimal`, both variants). zlib: `zlib1g` 1.3.1 (both). zstd: `libzstd1` 1.5.7 (via libssl3t64).
- V2 only: `libffi8` 3.4.8-2 (inference: `_ctypes`; **pypdfium2 loads libpdfium through `ctypes`, so V2 is the likelier minimum**, not proven), `libuuid1` (inference: `_uuid`; `uuid` has a pure-Python fallback), sqlite, readline, ncurses, bz2, lzma, db, `tzdata` (needs `debconf`).
- glibc: `libc6` 2.41; libgcc: `libgcc-s1` 14.2.0-19 (needs `gcc-14-base`). Whether V1 can import the repo's own parser dependencies (stdlib split) is **not known**; the minimal split contains only part of the stdlib.

## Security and updates suites
Compared the closure against `trixie-security` (2,567 amd64 stanzas, 2,530 unique package names) and `trixie-updates` (3 stanzas), same signed-index method; versions compared with Debian ordering.
- **Newer in security than in the release suite (both variants):** `libssl3t64` 3.5.9-1~deb13u1 -> **3.5.10-1~deb13u1**, `openssl-provider-legacy` 3.5.9 -> **3.5.10-1~deb13u1**, `libzstd1` 1.5.7+dfsg-1 -> **1.5.7+dfsg-1+deb13u1**. Security `Filename`/`SHA256` for these are in the JSON `security_overlay`. 3.5.10 is the OpenSSL version the Alpine A1 record and AUTH-032/033 reviewed as fixed; this suggests a security-overlay candidate is needed, but "fixed" for the specific advisories was not checked.
- Same version in both suites (already rolled into the release): libexpat1, zlib1g (and liblzma5, libuuid1 in V2). No libc6, libgcc-s1 or Python package has a security-suite entry.
- Re-resolving with the security versions overlaid: still 10 and 25 packages, 0 unsatisfied.
- `trixie-updates`: nothing newer for any closure package (`tzdata` 2026f identical).
- Security tracker JSON: `https://security-tracker.debian.org/tracker/data/json` is 97,636,577 bytes (HEAD only), over the 50 MB limit, so **not read**. CVE-level fixed status of OpenSSL, expat, zlib, glibc and Python versions is the next check (advisory dispositions, as in A1 item 3).

## Verdict against the proposal's criteria: COUNT/SIGNATURE GO; OpenSSL-fixed criterion OPEN (not an unqualified go, not a qualification)
| Criterion | Result |
|---|---|
| Signed index, verifiable signature | Yes (gpgv, three keys; trust-root cross-check limited as stated) |
| Closure 40 or fewer, all `main` | **V1 10, V2 25: pass**, all `main`, amd64 plus arch:all |
| Needs network at install | Not determined from the index; P2 installs from host-verified files |
| OpenSSL present, fixed version | **Present in both** (3.5.9 release, 3.5.10 security overlay). Fixed status not verified (tracker not read) |
| Unfixed High/Critical/KEV/unknown | Unknown until P2 scan |
| Maintainer scripts | Unknown (not in the index): a P2 finding |

Recommend (revised after independent review: V2 is the honest minimum because the wheel's Python layer imports ctypes, json, logging, pathlib and other modules by plain-text scan of its `.py` files, not run): carry V2 plus the security overlay (libssl3t64, openssl-provider-legacy, libzstd1) into P2, given the wheel glibc check now done in [parser-p1-wheel-glibc-2026-12-06.md](parser-p1-wheel-glibc-2026-12-06.md) (maximum GLIBC_2.16 ≤ base 2.41; runtime loadability is still untested) and a decision on the Python 3.13 wording.

## Not known, carried forward
1. No `.deb` payload verified; maintainer scripts and file lists unread; V1 vs V2 import sufficiency unproven.
2. OpenSSL/expat/zlib/glibc/Python CVE status (tracker over cap; Syft/Grype at P2).
3. B1a needs a digest-pinned `debian:trixie-slim` parent image. **Its digest is not resolved in P1** (registry metadata not authorized). The parent already carries its own libc6, libgcc-s1, zlib1g, libzstd1 and others, so P2 should install only the closure minus what the parent has, at exact versions.
4. Trust-root cross-check is only across two Debian hosts, not out-of-band.
5. "stable" will change at the next point release; this record is valid for Release dated 21 Nov 2026, security metadata dated 6 Dec 2026.


## Provenance note added after independent review
The second key source (debian-archive-keyring source files on sources.debian.org) was read from the same Debian hosts, and the later `key-add-*.asc` receipts are byte-identical to the first-fetched key files, so this is one provenance family cross-read twice, not an out-of-band check.
