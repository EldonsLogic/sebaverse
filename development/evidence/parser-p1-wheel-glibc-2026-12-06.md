# Parser P1(b): PyPDFium2 5.15.2 wheel metadata and ELF/GLIBC inspection (2026-12-06)

Status: data-only inspection. Nothing was installed, imported, loaded or executed; no network, git, CI or pin changes. Machine-readable results: `parser-p1-wheel-glibc-2026-12-06.json`. Raw receipts: `work/p1-wheel/` (gitignored). Script: `work/p1-wheel-scripts/inspect.py`.

## Method
Python `-I` with stdlib `zipfile`/`struct` read the wheel; members extracted as plain bytes into `work/p1-wheel/extracted/`. ELF64 parsed via program headers (PT_DYNAMIC, DT_STRTAB, DT_SYMTAB, DT_VERNEED, DT_VERSYM) and the `.dynsym` section size. Cross-checked with `/usr/bin/objdump -p` (LLVM): NEEDED, SONAME and the verneed entries it printed agree with the parser. I did not independently cross-check the full per-symbol list with a second tool.

## 1. Integrity and members
- sha256 `dc31aea5...85161e37`: MATCHES the recorded value (direct-candidate.json / alternate-candidate.json).
- 90 members (matches `archive_members: 90`). One ELF only: `pypdfium2_raw/libpdfium.so` (8,271,176 bytes, sha256 `c76dc0f7...b821d427f9`, equals the native sha256 recorded in alternate-candidate.json).
- No `.pth`, no `.data/` (scripts/headers) directory, no other ELF. 45 `.py` files (pypdfium2, pypdfium2_raw, pypdfium2_cli, pypdfium2_cfg; not read for behaviour here). `entry_points.txt` declares console script `pypdfium2 = pypdfium2_cli.__main__:cli_main` (created only on pip install). Remaining members are license notices.

## 2. Metadata
| Field | Value |
|---|---|
| Name / Version | pypdfium2 / 5.15.2 (Metadata-Version 2.4) |
| Requires-Python | >= 3.6 |
| Requires-Dist | none |
| License | BSD-3-Clause, Apache-2.0, dependency licenses |
| WHEEL | Wheel-Version 1.0, Generator setuptools 84.2.1, Root-Is-Purelib: false |
| Tags | py3-none-manylinux_2_17_x86_64; py3-none-manylinux2014_x86_64 |
| Classifiers | Production/Stable; Python :: 3; Python :: 3 :: Only; Implementation :: CPython; Topic Multimedia::Graphics, Software Development::Libraries |

Python versions: tag `py3-none` is interpreter-minor and ABI independent, and Requires-Python is >= 3.6, so metadata permits CPython 3.11, 3.12 and 3.13 (and others) equally. The 3.12 target is a project choice, not enforced by the wheel. Whether the Python code works on each minor was not tested.

## 3. libpdfium.so
ELF64 little-endian, ET_DYN, EM_X86_64, no PT_INTERP, no RPATH/RUNPATH, SONAME `libpdfium.so`.
DT_NEEDED: libpthread.so.0, libm.so.6, libgcc_s.so.1, libc.so.6, ld-linux-x86-64.so.2. No libstdc++, libdl or others (C++ runtime evidently linked statically; "sourcebuild-toolchained").

Required version nodes:
| Library | Versions |
|---|---|
| libc.so.6 | GLIBC_2.2.5, 2.3, 2.3.4, 2.4, 2.7, 2.11, 2.14, 2.16 |
| libpthread.so.0 | GLIBC_2.2.5, 2.3.2 |
| libm.so.6 | GLIBC_2.2.5 |
| ld-linux-x86-64.so.2 | GLIBC_2.3 |
| libgcc_s.so.1 | GCC_3.0 |

Maxima (numeric compare): GLIBC 2.16 (`aligned_alloc`), GLIBCXX none, CXXABI none, GCC_3.0 (only `_Unwind_*` symbols).
146 undefined dynamic symbols. Unversioned: `__gmon_start__`, `_ITM_deregisterTMCloneTable`, `_ITM_registerTMCloneTable` (all weak; standard toolchain stubs). `__cxa_finalize` is weak but versioned.
Flagged-import match (dlopen, dlsym, dlmopen, execve, execv, fork, vfork, posix_spawn, system, popen, socket, connect, getaddrinfo, plus exec*/clone/dl* patterns): none of those names is imported. **Correction after independent review (6 Dec 2026): `syscall@GLIBC_2.2.5` IS a direct dynamic import** (a generic raw-syscall entry point). Probably the C++ runtime's futex or similar use; that is inference, not shown by the import table. It means the import table does not bound the library's kernel interface, so isolation must rely on seccomp/namespaces, not on the absence of listed imports.

## 4. Comparison with recorded claims
- dynamic_dependencies in alternate-candidate.json (libpthread, libm, libgcc_s, libc, ld-linux-x86-64): exactly equal, same order.
- manylinux_2_17 floor: max GLIBC 2.16 <= 2.17, consistent.
- Max GCC symbol version GCC_3.0 (a very old node, which libgcc_s provides in current versions). Debian libgcc-s1 compatibility is not claimed or tested.
- Absence of the listed network/process-creation imports is a property of the dynamic import table only; `syscall` is imported, so it does not bound behaviour via raw syscalls or indirect calls, and says nothing about the Python layer.

## 5. Inconsistencies
None found against recorded evidence (hash, member count, native hash, deps).

## Not determined
Runtime behaviour/loadability on any target base image; whether libpthread.so.0/ld-linux names resolve on the chosen glibc (stubs exist on glibc >= 2.34 but not checked); Python-layer source review; exported symbol set; embedded-library CVE status.
