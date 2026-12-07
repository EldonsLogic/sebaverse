# Parser P2-2: retained licence, notice and source obligations (candidate image V3)

Date 2026-12-06 · Authority AUTH-038 · Task DEV-010 · Data-only preparation. **This is an engineering inventory, not legal advice, and not legal clearance.** Machine data: [parser-p2-2-obligations-2026-12-06.json](parser-p2-2-obligations-2026-12-06.json).

**Method.** Read the 15 `.deb` files listed in `workers/parser/image/manifest.json` (all 15 sha256 re-verified) and the pypdfium2 5.15.2 wheel (sha256 `dc31aea5...1e37` re-verified) in memory only. Used local copies of the P2-1 bounded reader and ELF parser in `work/p2-2-obl/` (`analyze.py`, `emit.py`, `sources.py`, raw output `raw.json`). Ran Python with `-I`. Nothing was extracted, executed, installed or fetched. No dpkg and no network. The final set is the union of the 15 data tars minus the 5 `pruned_files`: 1,183 paths (1,041 files, 119 dirs, 23 symlinks), with 0 path conflicts. base-files supplies the merged-usr links (`/bin`, `/lib`, `/lib64`, `/sbin`).

Founder instruction: "Removing the three named dependencies ... does not close the remaining inventory." The full remaining inventory follows.

## 1. Retained packages (from the .deb data)

All 15 control files carry `Source:` except base-files, which uses its own name. Source version equals binary version, including the zlib epoch. Source availability is **UNVERIFIED** because nothing was fetched. URL pattern (UNVERIFIED): `<archive>/pool/{main|updates/main}/<prefix>/<src>/<src>_<ver-no-epoch>.dsc`. Exact lines are in `SOURCES.txt`.

| Package | Version | Source pkg | Copyright in image | Main licence(s) | Binary obligation |
|---|---|---|---|---|---|
| base-files | 13.8+deb13u8 | base-files | own, DEP-5 | GPL-2+; verbatim licence texts | data/scripts only |
| gcc-14-base | 14.2.0-19 | gcc-14 | own, prose | GPL-3+ with GCC RLE 3.1 (inline), GFDL-1.2, LGPL, Artistic | notice carrier |
| libgcc-s1 | 14.2.0-19 | gcc-14 | **doc dir symlink -> gcc-14-base (target retained)** | GPL-3+ WITH GCC RLE 3.1 | yes, libgcc_s.so.1 |
| libc6 | 2.41-12+deb13u5 | glibc | own, DEP-5 | LGPL-2.1+ main; BSD/ISC/Inner-Net/SunPro/etc.; some GPL-2+/GPL-3+/LGPL-3+ stanzas | yes; per-file to object mapping not verified |
| libssl3t64 | 3.5.10-1~deb13u1 | openssl | own, DEP-5 | Apache-2.0; Artistic/GPL-1+ only for `external/perl/Text-Template` (build tool) | yes, libssl/libcrypto/engines-3; no NOTICE file in the .deb |
| python3.13-minimal, libpython3.13-minimal | 3.13.5-2+deb13u5 | python3.13 | own, identical prose | PSF-2.0 + incorporated-software notices | yes |
| libpython3.13-stdlib | 3.13.5-2+deb13u5 | python3.13 | **doc dir symlink -> libpython3.13-minimal (target retained)** | same | yes (minus 5 pruned) |
| libexpat1 | 2.9.0-1~deb13u1 | expat | own, DEP-5 | MIT | yes |
| libffi8 | 3.4.8-2 | libffi | own, DEP-5 | Expat; GPL only build scripts/testsuite/debian | yes |
| liblzma5 | 5.8.1-1+deb13u2 | xz-utils | own, DEP-5 | 0BSD (`Files: *`); GPL/LGPL for scripts, getopt, m4 | yes |
| libuuid1 | 2.41.5-0+deb13u1 | util-linux | own, DEP-5 | `Files: *` GPL-2+, but `libuuid/*` BSD-3-clause | yes; whether util-linux `lib/` helpers are linked into libuuid.so.1 is **not verified** |
| libzstd1 | 1.5.7+dfsg-1+deb13u1 | libzstd | own, DEP-5 | BSD-3-clause or GPL-2 (elect BSD); Expat | yes |
| libbz2-1.0 | 1.0.8-6 | bzip2 | own, DEP-5 | BSD-variant; GPL-2 for debian/* only | yes |
| zlib1g | 1:1.3.dfsg+really1.3.1-1+deb13u1 | zlib | own, DEP-5 | Zlib | yes |

## 2. Referenced licence texts vs base-files

The retained copyright files reference 12 texts under `/usr/share/common-licenses/`: Apache-2.0, Artistic, GFDL-1.2, GPL (link to GPL-3), GPL-1, GPL-2, GPL-3, LGPL (link to LGPL-3), LGPL-2, LGPL-2.1, LGPL-3 and MPL-1.1. libffi uses the brace form `{MPL-1.1,GPL-2,LGPL-2.1}`, expanded here by hand. **base-files ships all 12, so none is missing.** It also ships AGPL-3.0, Artistic-2.0, BSD, BSL-1.0, CC-BY*, CC0-1.0, GFDL-1.1/1.3, MPL-2.0 and OFL-1.1.

Two other cross-package references point at files that are not in the image:
- Python copyright line 553 points at `/usr/share/doc/readline-common/copyright`. It concerns the pruned readline module, so no obligation remains. The reference is stale.
- Python copyright line 569 points at `/usr/share/doc/openssl/copyright`, which is dangling. The equivalent Apache-2.0 notice is `/usr/share/doc/libssl3t64/copyright` (present), and `NOTICES.md` points to it. The Python text also describes OpenSSL with its obsolete dual licence. The libssl3t64 file is authoritative for 3.5.10.

## 3. Dropped dependencies: re-verified from retained files

- **Paths.** A name-pattern sweep (libdb, readline, netbase, ncurses, tinfo, panel, sqlite, tzdata, zoneinfo, debconf, media-types, services/protocols, ossl-modules, gdbm) matches only 13 libpython3.13-stdlib items: `_pyrepl/readline.py`, `dbm/sqlite3.py`, `sqlite3/*.py`, `zoneinfo/*.py` and `_zoneinfo.so`. All are PSF-licensed pure Python or Python's own extension. There is no file from any of the 11 dropped packages, no `/usr/share/zoneinfo`, no `/etc/services` and no `ossl-modules/legacy.so`.
- **ELF.** The 14 packages contain 330 ELF files, and the wheel adds libpdfium.so. DT_NEEDED was resolved against the in-memory final rootfs through RUNPATH and the multiarch/merged-usr dirs: **0 unmet**. Each of the 5 pruned files matched the manifest's size and sha256, and each needs a dropped soname (libncursesw/libtinfo, libpanelw, libdb-5.3, libsqlite3, libreadline). So these 5 are exactly the ELFs that needed dropped libraries. libpdfium.so needs only libpthread, libm, libgcc_s, libc and ld-linux, all provided. The count cross-checks with P2-1: 346 ELFs across 25 packages, minus the 11 dropped packages and the 5 pruned files.
- **Copyright text.** In Python's copyright, the GNU Readline (GPL-2+) section covers the pruned module. The `Lib/sqlite3/*` (zlib-style) notice covers retained pure-Python files and is satisfied by the shipped file. The "Berkeley" hits in libc6, gcc, libuuid and libffi are UC Berkeley BSD attributions or an email address, not Berkeley DB. libc6's "tzdata" comment concerns glibc's public-domain tzcode. **No retained text applies a Sleepycat, readline GPL or netbase GPL-2 licence to a retained file.**

## 4. Wheel notices

The wheel has 90 entries and no unsafe names, symlinks or `.data/` entries. Its only ELF is `pypdfium2_raw/libpdfium.so` (sha256 `c76dc0f7...27f9`, matching the manifest). Metadata licence: "BSD-3-Clause, Apache-2.0, dependency licenses". The wheel ships 37 licence files under `pypdfium2-5.15.2.dist-info/licenses/` (`LICENSES/*` and `BUILD_LICENSES/**`), and all **37/37 match `component-review.json`**, with 0 extras. Installed path: `/usr/local/lib/python3.13/dist-packages/pypdfium2-5.15.2.dist-info/licenses/...`. Relative `#include ./SHARED/Apache-2.0.txt` lines resolve if the builder writes every zip entry unchanged. The builder does not exist yet, so this is UNVERIFIED.

Bundled component obligations, as recorded in the repo (notice hashes re-verified now; licence terms **recorded, not independently re-reviewed**):
- PDFium: BSD-3 plus Apache-2.0.
- FreeType 2.14.3: FTL, with a documentation credit clause.
- HarfBuzz: Old MIT.
- libjpeg-turbo: IJG plus BSD-3; IJG requires a documentation acknowledgement.
- OpenJPEG 2.5.4: BSD-2.
- Little CMS 2.19: MIT.
- ICU: Unicode V3.
- zlib, Brotli, libyuv, Highway, Abseil, AGG 2.3, libpng, libtiff, fast_float, dragonbox and simdutf: permissive.
- **LLVM libc++/libc++abi:** Apache-2.0 WITH LLVM-exception plus legacy NCSA/MIT attributions. The wheel's `llvm-libc.txt` lacks the legacy attributions. The complete texts exist only in the repo at `workers/parser/notices/libcxx-LICENSE.TXT` (539dd7ae...) and `libcxxabi-LICENSE.TXT` (e2b35be4...), and **they are not yet in the image's authored set.**
- **AOM patent terms do not apply to this image.** They are recorded for the ClamAV scanner path, and no wheel notice mentions AOM.

## 5. Source and distribution obligations (inventory only)

| Component | What applies on distribution | Status |
|---|---|---|
| glibc (LGPL-2.1+) | Licence text (present); notice that the image contains glibc (`NOTICES.md`); corresponding source for glibc 2.41-12+deb13u5 or a written offer; dynamically linked, so the library stays replaceable | **founder/counsel decision** |
| libgcc-s1 (GPL-3+ with RLE) | Notice incl. exception (present via gcc-14-base); conservatively, source or offer for gcc-14 14.2.0-19 when conveying libgcc_s.so.1 | **founder/counsel decision** |
| base-files (GPL-2+; verbatim texts) | Copyright plus GPL-2 (present); conservatively, source or offer for base-files 13.8+deb13u8 | **founder/counsel decision** |
| OpenSSL 3.5.10 (Apache-2.0) | Licence plus copyright (present); no NOTICE file in the .deb (upstream tarball not inspected); no source duty | inventory complete |
| Python 3.13.5 (PSF-2.0 + bundled list) | Copyright file (present). **Gap:** Debian's file omits the mimalloc and HACL* attributions that upstream CPython 3.13 lists, and strings suggest both are compiled into `/usr/bin/python3.13` (not verified at symbol level) | minor gap, decision |
| expat, zlib, libffi, bzip2, xz/liblzma (0BSD), libuuid (BSD-3), zstd (elect BSD-3) | Ship the copyright files (present); no source duty | inventory complete (libuuid object mapping unverified) |
| pypdfium2 plus bundled | 37 wheel notices plus the 2 LLVM legacy texts | gap until LLVM texts added |
| Builder-authored files | Sebaverse's own; no third-party licence | n/a |

The image is not distributed today. That a CI-only build and run triggers no distribution duty is an inference, not legal advice. Any distribution outside the CI run needs the founder/counsel decisions above first.

## 6. Authored notice files written

- `workers/parser/image/authored/usr/share/doc/sebaverse-notices/NOTICES.md` covers: contents, the 5 pruned files with sha256, the copyright location of every package including the symlinked doc dirs, licence-text pointers, the wheel notice location, the expected LLVM texts, a source statement that is explicitly *not* a written offer, and no warranty.
- `.../SOURCES.txt` has one line per package (binary, version, source, source version, suite, UNVERIFIED .dsc pattern), plus the wheel, supplier job, PDFium snapshot, bundled component commits and the LLVM notice sources already recorded in the repo.

Both files are deterministic ASCII with no dates. Their hashes are in the JSON (`authored_files_sha256`).

## 7. Verdicts

| Item | Verdict |
|---|---|
| Copyright files for 15/15 packages, symlink targets retained | complete |
| Referenced common-licenses texts (12) | complete, 0 missing |
| Dropped-dependency obligations gone (paths, ELF, copyright text) | complete on file/ELF evidence |
| Wheel notices vs component-review | complete, 37/37 |
| LLVM libc++/libc++abi legacy texts in image | **GAP**: add the two repo files to the authored set at `/usr/share/doc/sebaverse-notices/llvm/` (path NOTICES.md expects) |
| Wheel notices preserved in installed layout | **GAP until builder exists**: verify in the built rootfs |
| Python mimalloc/HACL* attributions | minor **GAP**: decide whether to add the upstream CPython LICENSE text |
| Source offers / source availability (glibc, gcc-14, base-files) | **founder/counsel decision** before any distribution; locations UNVERIFIED |
| Per-file licence to binary mapping (libc6 GPL stanzas, libuuid helpers) | not verified |

## Orchestrator follow-up (6 December 2026)
- LLVM gap closed in preparation: `libcxx-LICENSE.TXT` and `libcxxabi-LICENSE.TXT` copied byte-for-byte from `workers/parser/notices/` into `workers/parser/image/authored/usr/share/doc/sebaverse-notices/llvm/` (authored files, hashed into the image plan).
- Still open: wheel layout (every zip entry preserved) is checked only by the builder's `inspect` at activation; Python mimalloc/HACL* attributions absent from Debian's copyright file (founder/counsel call whether to add upstream CPython LICENSE text); source offers for glibc, gcc-14 and base-files needed before any distribution outside CI.
