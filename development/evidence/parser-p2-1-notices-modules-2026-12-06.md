# Parser P2-1 analyst C: notices, source obligations and Python module providers

Date 2026-12-06. Authority AUTH-037. Data-only: 25 .deb files read through `work/p2-1-scripts/debread.py` (in-memory, nothing extracted, nothing executed, no network, no dpkg, no git). Scripts: `work/p2-1-scripts/c/`. Receipts: `work/p2-1/c/` (copyright texts, raw JSON). Full machine data: `parser-p2-1-notices-modules-2026-12-06.json`. This is an engineering inventory, not legal advice.

## 1. Notices and distribution obligations

Source package version equals the binary version for all 25 (no `Source: name (ver)` override in any control file; inference, not checked against the archive). Debian source is assumed available from the same archive; availability is unverified.

| Package (version) | Source pkg | Copyright file | Licenses named | Obligation / note |
|---|---|---|---|---|
| libc6 2.41-12+deb13u5 | glibc | present, DEP5 | LGPL-2.1+ main; BSD/ISC/MIT-like/Inner-Net/CORE-MATH; some GPL-2/GPL-3+/LGPL-3+ source files | ship copyright; LGPL source offer (glibc same version); dynamic linking satisfies relink |
| libgcc-s1 14.2.0-19 | gcc-14 | **symlink dir -> gcc-14-base** | GPL-3+ with GCC Runtime Library Exception 3.1 | notice exists only in gcc-14-base; keep or copy it; source offer gcc-14 |
| gcc-14-base | gcc-14 | present (non-DEP5 prose) | GPL-3+/RLE, GFDL-1.2, LGPL mixes | carries libgcc notice |
| libssl3t64 / openssl-provider-legacy 3.5.10-1~deb13u1 | openssl | present, DEP5, Upstream-Name OpenSSL | Apache-2.0 (text inlined); Artistic/GPL-1+ only for helper files | Apache-2.0: ship license + notices, no source offer |
| libdb5.3t64 5.3.28+dfsg2-9 | db5.3 | present, DEP5 | **Sleepycat**, BSD-3-clause; Ms-PL/GPL-3 only for non-shipped docs/odbc | see flags |
| libreadline8t64, readline-common 8.2-6 | readline | present, DEP5 | **GPL-3+**; GFDL-NIV-1.3+, ISC examples | see flags |
| python3.13-minimal, libpython3.13-minimal 3.13.5-2+deb13u5 | python3.13 | present, identical files | PSF license + bundled component licenses (Expat, zlib, libffi, etc.) | ship copyright |
| libpython3.13-stdlib | python3.13 | **symlink dir -> libpython3.13-minimal** | same | notice only in libpython3.13-minimal |
| libexpat1 2.9.0-1~deb13u1 | expat | present | MIT | ship notice |
| zlib1g 1:1.3.dfsg+really1.3.1-1+deb13u1 | zlib | present | Zlib | ship notice |
| libzstd1 1.5.7+dfsg-1+deb13u1 | libzstd | present | BSD-3-clause or GPL-2 (elect BSD), Expat, zlib | elect BSD; only libcrypto pulls it |
| libsqlite3-0 3.46.1-7+deb13u2 | sqlite3 | present | public-domain; GPL-2+ debian files | none for core |
| libffi8 3.4.8-2 | libffi | present | MIT/Expat; GPL only testsuite/build scripts | ship MIT notice |
| libtinfo6 / libncursesw6 6.5+20250216-2 | ncurses | present / **symlink -> libtinfo6** | MIT/X11-style, BSD-3 | ship notice |
| libuuid1 2.41.5-0+deb13u1 | util-linux | present | BSD-3-clause (libuuid/*); file lists other util-linux licenses | ship notice |
| libbz2-1.0 1.0.8-6 | bzip2 | present | BSD-variant | ship notice |
| liblzma5 5.8.1-1+deb13u2 | xz-utils | present | 0BSD/public domain core; GPL for tools/tests | ship notice |
| debconf 1.5.91 | debconf | present | BSD-2-clause | none |
| tzdata 2026f-0+deb13u1 | tzdata | present | public-domain | none |
| netbase 6.5 | netbase | present | GPL-2 (data files) | GPL-2 text + source if shipped |
| media-types 13.0.0 | media-types | present | ad-hoc public domain | none |

### Flags
1. **libdb5.3t64 (Berkeley DB 5.3, Sleepycat).** Not AGPL (AGPL starts at BDB 6.x; none of the copyright text mentions AGPL). Sleepycat clause 3 requires every redistribution, binary included, to be accompanied by information on obtaining complete source of DB "and any accompanying software that uses the DB software". Only `_dbm.so` links it; no worker or pypdfium2 module imports `dbm`. The license is open source but carries an unusual copyleft-style clause. **Founder decision needed**: drop libdb (candidate) or accept and record the source offer.
2. **readline GPL-3+.** Shipping libreadline8t64 carries GPL-3 text plus a source-offer duty (readline 8.2-6). Only `readline.so` consumes it and nothing in the closure imports `readline`. Unneeded; **founder awareness/decision** (drop or accept).
3. **OpenSSL 3.5.10 is Apache-2.0**, compatible with U39. Python's own copyright file still describes OpenSSL as the old OpenSSL/SSLeay dual license; the libssl copyright is the authoritative one.
4. **/usr/share/common-licenses is not in the closure** (base-files absent). Copyright files reference GPL-1/2/3, LGPL-2/2.1/3, GFDL, Artistic there. An image built from only these 25 packages ships references to missing license texts; add them or inline them.
5. **Notices live in other packages** for libgcc-s1 (gcc-14-base), libncursesw6 (libtinfo6), libpython3.13-stdlib (libpython3.13-minimal). Dropping the target package drops the notice.
6. No non-free license and no AGPL found. (libdb notes a shell script with a non-free license that was excluded from the dfsg tarball.)
7. libc6/libuuid include advertising-acknowledgement BSD-style clauses (BSD-4-clause/BSLA/Inner-Net); these bind advertising materials only.

Unverified inference: per-file license to binary mapping (which GPL/LGPL sources reach which .so), source version equality, archive source availability, legal effect of Sleepycat clause 3 and GPL-3 readline, and that readline/_dbm/_sqlite3/_curses are never imported at runtime (static closure, no execution).

## 2. Python modules and native libraries

### Needed set
- Repo (ast on source): `digital_pdf.py`, `keyless_pdf.py`, `backend/modules/ingestion/contracts.py` import `contextlib, hashlib, hmac, json, re, time, uuid` (+ first-party `modules.ingestion.contracts`). All `workers/parser/*.py` (non-test) add `array, collections, dataclasses, datetime, enum, fcntl, itertools, os, pathlib, secrets, select, selectors, signal, socket, stat, struct, subprocess, sys, tempfile, threading, types, typing, __future__`. No dynamic imports. `digital_pdf.py` never imports pypdfium2 (injected engine; only a PARSER_ID string).
- pypdfium2 5.15.2 Python layer: `work/p1-wheel/extracted/` has **no .py files** (only METADATA, WHEEL, the .so, result.json). The .py layer was parsed in memory from `work/dev-010/pypdfium2-5.15.2-*.whl` (sha256 equals result.json). Unconditional top-level stdlib imports reached by `import pypdfium2`: `argparse`(only `__main__`/cli, not in the import closure), `atexit, codecs, collections, ctypes, enum, json, logging, math, os, pathlib, platform, sys, uuid, warnings, weakref, typing`. Optional/lazy (inside cached_property bodies): `PIL`, `numpy`, `tabulate`. BSD-only branch loads `/usr/local/lib/libabsl_strings.so` (guarded by `platform.system().endswith("bsd")`; not Linux). `bindings.py` loads `libpdfium.so` by path next to the module with `search_sys=False`, so `ctypes.util.find_library` is not called.

### Providers (data-file evidence)
| Module(s) | Provided by | Package |
|---|---|---|
| contextlib hashlib re json dataclasses datetime typing collections threading enum types os pathlib selectors signal stat subprocess tempfile socket struct weakref warnings platform logging argparse codecs `__future__` (pure py) | `usr/lib/python3.13/*.py` or package dirs | libpython3.13-minimal |
| hmac uuid secrets ctypes (pure py) | `usr/lib/python3.13/...` | libpython3.13-stdlib |
| time itertools select fcntl array math zlib pyexpat _json _struct _socket _datetime atexit binascii posix _sha2 _md5 _blake2 etc. | builtin: exported `PyInit_*` in `/usr/bin/python3.13` dynsym | python3.13-minimal |
| sys builtins marshal _warnings | core builtins (no PyInit export; by CPython design, not provable from files) | python3.13-minimal (inference) |
| `_hashlib` | `lib-dynload/_hashlib.cpython-313-x86_64-linux-gnu.so` | libpython3.13-minimal |
| `_ctypes` | `lib-dynload/_ctypes...so` | libpython3.13-stdlib |
| `_uuid` | `lib-dynload/_uuid...so` | libpython3.13-stdlib |
| `_bz2`, `_lzma` (via shutil/tempfile try-imports) | `lib-dynload` | libpython3.13-stdlib |
| `collections.abc`, `os.path` | sys.modules aliases (no file `collections/abc.py`) | libpython3.13-minimal |

DT_NEEDED (parsed from ELF bytes): `python3.13` needs libm, libz.so.1 (zlib1g), libexpat.so.1 (libexpat1), libc. `_hashlib` needs libcrypto.so.3 (libssl3t64); `_ctypes` needs libffi.so.8 (libffi8); `_uuid` needs libuuid.so.1 (libuuid1); `_ssl` libssl/libcrypto; `libcrypto.so.3` needs libz and libzstd.so.1; `libpdfium.so` (from result.json) needs libpthread.so.0, libm, libgcc_s.so.1 (libgcc-s1), libc, ld-linux-x86-64.so.2. **All needed sonames across all 336 ELF files read (interpreter, lib-dynload and shared libs) resolve inside the 25 packages (0 unresolved).** libgcc-s1 is also a hard Depends of libc6.

### Missing set
- Stdlib: none missing in hard, hard+top-level-try, or all-conditional closures (only Windows/Java/macOS-only names such as `nt`, `_winapi`, `msvcrt`, `ctypes.macholib` unresolved; not applicable on Linux).
- Non-stdlib not in the closure: `PIL`, `numpy`, `tabulate` (optional lazy), first-party package `modules` (must come from the repo on PYTHONPATH), and the pypdfium2 wheel itself (separate artifact).

### Sufficiency of V2 (25 packages)
Sufficient on file/ELF evidence for the needed set. Not executed, so loadability and ABI are unproven. Also not provable: runtime builtin/frozen completeness, no `/usr/bin/python3` symlink in the set (only `python3.13`), and no shipped `__pycache__` (use PYTHONDONTWRITEBYTECODE or prebuilt pyc on a read-only filesystem).

### Not needed by any required module (candidates to drop later, NOT dropped now)
debconf, libdb5.3t64, libncursesw6, libreadline8t64 (+readline-common), libtinfo6 (only via readline/curses), libsqlite3-0, media-types, netbase, tzdata, openssl-provider-legacy. gcc-14-base holds libgcc-s1's notice: copy its copyright file before dropping. libuuid1 and libssl3t64 are optional-at-runtime (uuid4 and hashlib.sha256 have fallbacks) but load via try-imports, so they stay in the effective set. Counting every conditional import (function bodies, if-branches), readline/libtinfo also become reachable, only via interactive-only code paths.

## Reviewer corrections (independent offline review, 2026-12-06, applied)
- "336 ELF files" is wrong: there are 346. The `all_elf_needed` map omitted 10 (libgcc_s.so.1, libz.so.1.3.1, liblzma.so.5.8.1, libmvec, librt, libutil and others). The reviewer checked all 346 plus `libpdfium.so`: 0 unmet. The "31 ELFs" string in `work/p2-1-scripts/c/emit.py` is also wrong.
- This analyst wrote the 23 copyright texts as plain 0644 data files to `work/p2-1/c/copyright-*.txt` (`c/notices.py:49`). The reports' "nothing extracted" means no executable, mode or link was ever applied; those text files are the only package bytes written to disk.
- libbz2 also carries a `GPL-2` stanza for Debian packaging files (no binary obligation).
- Whole-stdlib check (reviewer): only `_gdbm`, `_tkinter`/`tkinter`/`turtle`, `idlelib`, `turtledemo` and `ensurepip` have no provider on Linux. None is needed by the worker or pypdfium2.
