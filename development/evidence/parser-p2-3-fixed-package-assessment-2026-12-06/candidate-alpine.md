# Candidate A: Alpine v3.24 + python3 + pypdfium2 musllinux wheel

Read-only public-metadata research, access date 2026-12-06. Nothing downloaded or run.
Evidence class: registry/tracker metadata (vendor documentation); inferences are labelled.

## 1. Proposed versions (Alpine v3.24, main, x86_64)

| Package | Version | Licence (index) | URL |
|---|---|---|---|
| python3 (Python 3.14 minor) | 3.14.10-r2 | PSF-2.0 | https://pkgs.alpinelinux.org/package/v3.24/main/x86_64/python3 |
| musl | 1.2.6-r3 | MIT | https://pkgs.alpinelinux.org/packages?name=musl&branch=v3.24&arch=x86_64 |
| expat (libexpat) | 2.11.0-r0 | MIT | https://pkgs.alpinelinux.org/packages?name=expat&branch=v3.24&arch=x86_64 |
| zlib | 1.4-r0 | Zlib | https://pkgs.alpinelinux.org/packages?name=zlib&branch=v3.24&arch=x86_64 |
| libgcc | 15.2.0-r5 | GPL-2.0-or-later AND LGPL-2.1-or-later | https://pkgs.alpinelinux.org/packages?name=libgcc&branch=v3.24&arch=x86_64 |
| libstdc++ | 15.2.0-r5 | GPL-2.0-or-later AND LGPL-2.1-or-later | https://pkgs.alpinelinux.org/packages?name=libstdc%2B%2B&branch=v3.24&arch=x86_64 |
| libuuid (util-linux) | 2.42.3-r1 | BSD-3-Clause | https://pkgs.alpinelinux.org/packages?name=libuuid&branch=v3.24&arch=x86_64 |

v3.24 exists with these packages (index shows branch v3.24). Python install size 22.8 MiB, download 8.1 MiB.

Native dependency closure of python3 3.14.10-r2 (the package's own Depends list, same python3 URL above):
libssl3, libexpat, libbz2.so.1, libc.musl-x86_64.so.1, libcrypto.so.3, libexpat.so.1, libffi.so.8, liblzma.so.5,
libmpdec.so.4, libncursesw.so.6, libpanelw.so.6, libreadline.so.8, libsqlite3.so.0, libssl.so.3, libz.so.1.
So the closure includes more than the brief's list: openssl (libssl3/libcrypto3), bzip2/libbz2, libffi, xz-libs, mpdecimal, ncurses-libs, readline, sqlite-libs, plus musl and zlib.
Each owning apk, its own transitive deps (e.g. busybox/scanelf are NOT python deps) and exact versions are UNVERIFIED here: resolve with `apk` metadata at build time, not from this page.
libuuid is not in python3's Depends; it is needed only if something else pulls it. Not required for python3 + wheel (inference).
Pruning (dropping sqlite, ncurses, readline, gdbm-free) is not possible by package choice: python3 hard-depends on the sonames above.

pypdfium2 wheel needs (UNVERIFIED, needs wheel inspection, which this brief forbade):
- Wheel declares no Python deps (requires_dist null): https://pypi.org/pypi/pypdfium2/5.15.2/json
- Its metadata license_files bundle texts for libjpeg-turbo, zlib, musl and many PDFium third-party libs, which suggests those are vendored/statically linked in libpdfium (inference from file list).
- pypdfium2 README says "a subset of pypdfium2 builds may link with the libgcc runtime library" and tells users to check the build and review libgcc's licence: https://github.com/pypdfium2-team/pypdfium2/blob/main/README.md
- README does not mention libstdc++. Because cibuildwheel Linux wheels use the native source build with GCC (README), a dynamic libstdc++.so.6 and libgcc_s.so.1 dependency is plausible; confirm with a data-only read of the wheel's .so (readelf NEEDED) before adopting. UNVERIFIED.
- The upstream pdfium-binaries README lists linux-musl x64 as "failing (#191)", so the musllinux wheel does not come from those binaries; it is built by pypdfium2 itself: https://github.com/bblanchon/pdfium-binaries/blob/master/README.md

## 2. Blocking CVEs vs Alpine fixes (19 ids in blocking-cves.json)

Source: Alpine secdb https://secdb.alpinelinux.org/v3.24/main.json and tracker https://security.alpinelinux.org/vuln/<CVE>. Compared to the proposed versions above.

| Group | CVEs | Alpine status |
|---|---|---|
| CPython (5) | CVE-2026-19445, 19553, 82049 (fix 3.14.8-r0); CVE-2026-7210, 15308 (fix 3.14.7-r0) | Fixed in 3.14.10-r2. CVE-2026-7210 also needs libexpat >= 2.8.0 (met by 2.11.0). |
| libexpat (4) | CVE-2026-113351, 115506, 117610, 118370 | Fixed in expat 2.10.0-r0; present proposal 2.11.0-r0 clear. |
| libexpat (3) | CVE-2026-141595, 141596, 137992 | NOT in v3.24 secdb. Descriptions say "through 2.11.0", so 2.11.0 appears affected; no Alpine fix located (tracker 404 for 141595). Treat as unfixed. |
| util-linux (4) | CVE-2026-76642, 78409, 78410 (fix 2.42.3-r0); CVE-2026-78408 (fix 2.42.3-r1) | Fixed in 2.42.3-r1 (libuuid). Only relevant if util-linux libs are installed at all. |
| GCC/libstdc++ (2) | CVE-2026-95619, 102010 | Not in secdb; Alpine tracker page exists but has empty "vulnerable and fixed" table. No fix or status known. |
| glibc (1) | CVE-2026-84243 | glibc-only (gettext); Alpine tracker page empty, not in secdb. Not applicable to a musl image (inference). |

Count: 5 + 7 + 4 + 2 + 1 = 19. Clearly fixed: 13 (5 CPython + 4 expat + 4 util-linux). Unresolved: 3 expat, 2 libstdc++/gcc. N/A: 1 glibc.
Caveat: the 19 ids come from the Debian-based scan; the 4 expat ids fixed by 2.10.0 and the util-linux ones only count if those packages are in the image.

## 3. Licences, notices, source obligations

- python3: PSF-2.0, permissive; ship licence text and copyright notice. Commercial use allowed. https://pkgs.alpinelinux.org/package/v3.24/main/x86_64/python3
- musl, expat: MIT; keep notice. zlib: Zlib licence; attribution not required in binaries but keep notice if source redistributed. libuuid: BSD-3-Clause.
- libgcc/libstdc++ per Alpine index: GPL-2.0-or-later AND LGPL-2.1-or-later. The GCC Runtime Library Exception is not shown on the index page (UNVERIFIED; check the apk's /usr/share/licenses or aports APKBUILD before relying on it). If the exception does not apply, shipping them in an image has GPL/LGPL source-offer and notice duties; the project's U39 rule requires review. Keep the source apk (or aports source reference) alongside the signed .apk files.
- Alpine's index licences for the remaining python deps (openssl, libffi, xz, mpdecimal, ncurses, readline (GPL-3.0-or-later in Alpine, UNVERIFIED), sqlite, bzip2) were NOT fetched; readline and ncurses terms need checking. UNVERIFIED.
- pypdfium2 5.15.2 licence field: "BSD-3-Clause, Apache-2.0, dependency licenses", plus bundled licence files (LICENSES/, BUILD_LICENSES/) for PDFium dependencies; PDFium and dependency licences must ship with binary distributions (README). Source: https://pypi.org/pypi/pypdfium2/5.15.2/json and the README above. Full FreeType, lcms, openjpeg, etc. list not enumerated (only the first 100k characters of a very large JSON page were read). UNVERIFIED completeness.

## 4. Wheel suitability

- pypdfium2 latest on PyPI is 5.15.2 (uploaded 2026-11-09), the same version previously reviewed. https://pypi.org/pypi/pypdfium2/json
- A musllinux wheel exists: `pypdfium2-5.15.2-py3-none-musllinux_1_2_x86_64.whl`, 5,193,509 bytes. Tag musllinux_1_2 means musl >= 1.2 (Alpine 1.2.6 satisfies). Python tag is py3-none (no Python minor ABI binding, works with 3.14). https://pypi.org/pypi/pypdfium2/5.15.2/json
- The previously pinned manylinux wheel is a different file (manylinux_2_17_x86_64, 4,020,833 bytes). Same source version, but the musllinux file is a different binary with different bundled libs and a different build. Its hash, bundled .so, symbols and licence files need fresh review; do not reuse the manylinux review result. Whether the sdist-level source review carries over is a project decision.
- Apk-version freshness caveat: the wheel bundles its own PDFium and dependencies, so CVEs in bundled libs are not fixed by Alpine updates.

## 5. Likely Grype outcomes (inference, not scanned)

- CPython: likely clear (fixed versions present in secdb).
- expat 2.11.0: likely still flags the 3 CVEs "through 2.11.0" if the Grype DB carries them via NVD/CPE matching; Alpine secdb has no fix entry. Secdb-only matching might not flag them. Uncertain.
- libgcc/libstdc++ 15.2.0-r5: may flag CVE-2026-95619/102010 via NVD matching on gcc, with no Alpine fixed version; uncertain.
- util-linux libs: likely clear at 2.42.3-r1 (or absent).
- Wheel: Grype's Python matcher will see pypdfium2 5.15.2 as a package; it will not detect vendored PDFium/FreeType/libjpeg-turbo/zlib versions inside the .so unless the binary cataloguer identifies them. Syft binary detection may or may not. Any PDFium CVE against the bundled libpdfium may appear as "unknown" rather than fixed.
- Other python3 deps (openssl, sqlite, ncurses, xz, etc.) were not checked and may add new findings that the Debian minimal image did not have.
- A newer package does not equal "no findings": scanners compare against feed data that can lag or over-match.

## Existing repo method (context)
Signed .apk files installed offline into a scratch-built image (per development/evidence/scanner-pdf-recovery-decision-2026-12-05.md; not re-read in this task). Fit: Alpine ships apks natively, so the method fits, but python3 pulls ~12 more apks (closure above), each needing signature check, licence review and pinned hashes.

## Unresolved blockers
1. Exact NEEDED libs of the musllinux wheel's libpdfium (libstdc++? libgcc_s?) unknown without a data-only wheel read.
2. Fresh review required for the musllinux wheel (different binary from the reviewed manylinux 5.15.2).
3. No Alpine fix for CVE-2026-141595, 141596, 137992 (expat 2.11.0 is current); GCC/libstdc++ CVE-2026-95619 and 102010 have no Alpine status.
4. Full dependency closure apk list, versions and licences (openssl, ncurses, readline, sqlite, xz, bzip2, libffi, mpdecimal) not fetched; readline/GPL and libgcc/libstdc++ runtime-exception status need confirmation.
5. Full licence list of the wheel's bundled PDFium dependencies not enumerated.
