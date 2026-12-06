# Third-party notices for the Sebaverse parser worker image (candidate V3)

This file is a builder-authored index of the licence and notice files that
ship inside this image. It is an engineering inventory, not legal advice,
and it does not make or replace any source offer (see "Source code" below).

## 1. What the image contains

- 15 unmodified Debian 13 (trixie) amd64 binary packages, unpacked as data
  only (no maintainer scripts run): base-files, gcc-14-base, libbz2-1.0,
  libc6, libexpat1, libffi8, libgcc-s1, liblzma5, libpython3.13-minimal,
  libpython3.13-stdlib, libssl3t64, libuuid1, libzstd1, python3.13-minimal,
  zlib1g. Exact versions and source packages: SOURCES.txt in this directory.
- The pypdfium2 5.15.2 wheel (manylinux_2_17_x86_64), installed unmodified except that the pypdfium2_cli directory is not installed (the CLI entry point pypdfium2/__main__.py therefore does not run)
  under /usr/local/lib/python3.13/dist-packages/. It bundles a prebuilt
  PDFium shared library (pypdfium2_raw/libpdfium.so) with statically
  compiled third-party components.
- Builder-authored files written by Sebaverse (account and group entries,
  dpkg status and file lists, a probe script, a synthetic fixture PDF and
  the two files in this directory). They contain no third-party code.

The Debian packages are unmodified except that these 5 files of
libpython3.13-stdlib 3.13.5-2+deb13u5 are omitted, because the libraries
they link against (ncurses, Berkeley DB, SQLite, GNU Readline) are not in
the image:

    sha256                                                            path
    ac06d55a987d640e88e6eb15b236a2bff0d45b3b3ac9386fd10d1f6bbd483ffe  /usr/lib/python3.13/lib-dynload/_curses.cpython-313-x86_64-linux-gnu.so
    ec0879f168112d05d157ec1c4bd4f44f4c0809813703c5560c6f5e9fc60ea43f  /usr/lib/python3.13/lib-dynload/_curses_panel.cpython-313-x86_64-linux-gnu.so
    c020631b8f2905607a01a9cd2aa602b0b8adce986cd39734e0ea13b9be83ca49  /usr/lib/python3.13/lib-dynload/_dbm.cpython-313-x86_64-linux-gnu.so
    ad902edee2ed8dbbaec17309130436ffef1b69b1547a204e41e01e0d807a0c3d  /usr/lib/python3.13/lib-dynload/_sqlite3.cpython-313-x86_64-linux-gnu.so
    c170101593df83b709ce2a4cd9d8d931abad6ab7dd4dd25084ce4eaa2c7cc4e5  /usr/lib/python3.13/lib-dynload/readline.cpython-313-x86_64-linux-gnu.so

No other file content is added to, removed from or altered in any Debian
package or in the wheel.

## 2. Where each Debian notice lives in this image

Each package's copyright and licence statement is at
/usr/share/doc/<package>/copyright. Two packages use a symlinked doc
directory whose target is also shipped:

- /usr/share/doc/libgcc-s1 -> gcc-14-base
  (GPL-3+ with the GCC Runtime Library Exception 3.1; the exception text is
  included in /usr/share/doc/gcc-14-base/copyright)
- /usr/share/doc/libpython3.13-stdlib -> libpython3.13-minimal

Main licences, by package (see each copyright file for per-file detail):

- libc6 (GNU C Library): LGPL-2.1-or-later, plus BSD, ISC, Inner-Net and
  other permissive notices for parts; some GPL files per the copyright file.
- libgcc-s1, gcc-14-base: GPL-3-or-later WITH GCC Runtime Library Exception.
- libssl3t64 (OpenSSL 3.5): Apache-2.0. The Python copyright file's
  reference to /usr/share/doc/openssl/copyright is satisfied by
  /usr/share/doc/libssl3t64/copyright in this image.
- python3.13-minimal, libpython3.13-minimal, libpython3.13-stdlib:
  Python Software Foundation License Version 2 and the incorporated-software
  notices in /usr/share/doc/python3.13-minimal/copyright. Its "GNU Readline"
  section concerns the readline module, which is not shipped (see section 1).
- libexpat1: MIT. zlib1g: Zlib. libffi8: Expat (MIT).
- libzstd1: BSD-3-Clause or GPL-2.0 (distributed here under BSD-3-Clause).
- libbz2-1.0: bzip2 BSD-style licence. liblzma5: 0BSD / public domain.
- libuuid1: BSD-3-Clause for libuuid (util-linux copyright file).
- base-files: GPL-2-or-later; licence texts copied verbatim.

## 3. Licence texts

Full texts referenced by the copyright files are shipped by base-files in
/usr/share/common-licenses/, including GPL-1, GPL-2, GPL-3 (GPL -> GPL-3),
LGPL-2, LGPL-2.1, LGPL-3 (LGPL -> LGPL-3), Apache-2.0, Artistic, GFDL-1.2,
MPL-1.1, BSD and CC0-1.0.

## 4. pypdfium2 wheel and bundled PDFium components

pypdfium2 itself: BSD-3-Clause and Apache-2.0 (wheel metadata); the wheel
also ships a CC-BY-4.0 licence file.
All wheel licence files are installed, unchanged, under:

    /usr/local/lib/python3.13/dist-packages/pypdfium2-5.15.2.dist-info/licenses/

- LICENSES/ : Apache-2.0.txt, BSD-3-Clause.txt, CC-BY-4.0.txt
- BUILD_LICENSES/ : notices for PDFium, FreeType, HarfBuzz, ICU,
  libjpeg-turbo (IJG and BSD), OpenJPEG, Little CMS, libpng, libtiff,
  zlib, Brotli, libyuv, Highway, Abseil, Anti-Grain Geometry, fast_float,
  dragonbox, simdutf, the LLVM project (Apache-2.0 WITH LLVM-exception),
  pdfium-binaries and others. Files containing "#include" lines refer to
  BUILD_LICENSES/SHARED/Apache-2.0.txt.

LLVM libc++ and libc++abi are compiled into libpdfium.so. Their complete
upstream licence files, including the legacy University of Illinois/NCSA
and MIT attributions not present in the wheel, are expected at:

    /usr/share/doc/sebaverse-notices/llvm/libcxx-LICENSE.TXT
      sha256 539dd7aed86e8a4f12cbdd0e6c50c189c7d74847e4fecc64ce2c6ee3a01da38b
    /usr/share/doc/sebaverse-notices/llvm/libcxxabi-LICENSE.TXT
      sha256 e2b35be49f7284a45b7baca8fc7b3ab7440e7902392b2528a457816b5bb2a15c

## 5. Source code

SOURCES.txt lists the Debian source package and version for every binary
package and the upstream source references recorded for the wheel. The
listed source locations have not been verified. This image is not
distributed. This file is not a written offer for source code. A source
offer, or shipping the corresponding source, must be decided before any
distribution of this image (it applies at least to the GPL and LGPL
components: glibc, libgcc-s1/gcc-14 and base-files).

## 6. No warranty

The third-party software in this image is provided by its authors under
the licences above, WITHOUT ANY WARRANTY, to the extent permitted by
applicable law. See each licence for its full disclaimer.

The authored dpkg status copies each package's Depends lines verbatim; they still name the 11 dropped packages and base-files' Pre-Depends: awk. No package manager exists in the image to act on them.
