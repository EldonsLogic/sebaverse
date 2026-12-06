# Alpine E1a Closure & Pruning Analysis (AUTH-041)

- **Authority:** `AUTH-041` (Alpine E1a, data-only static inspection)
- **Date:** `2026-12-06`
- **Status:** `DATA_ONLY_ANALYSIS_NOT_BUILT_NOT_RUNTIME_TESTED`
- **Execution boundary:** Zero packages installed, zero candidate binaries or maintainer scripts executed, zero wheel imports, zero container images built, zero network/CI actions. All mechanical checks ran via `python3 -I` over verified local extracts only.
- **Inputs verified:**
  - [manifest-verified.json](manifest-verified.json) (`ALL_18_ARTIFACTS_VERIFIED`, Alpine `v3.24/main/x86_64`, index `v3.24.4-272-g271f7eddc5f`)
  - `work/e1a-extract/apk-details.json`
  - `work/e1a-extract/wheel-details.json`
  - `work/e1a-extract/wheel-texts.json`
  - Parser worker source files under `workers/parser/` and `backend/modules/ingestion/contracts.py`
- **Machine-readable proposal:** [proposed-minimal-files.json](proposed-minimal-files.json)

---

## 1. 17-Package Closure Static Audit

### 1.1 Full Alpine `v3.24/main/x86_64` `python3` Closure Inventory

All 17 `.apk` packages in the exact transitive closure of `python3 3.14.10-r2` were audited from `manifest-verified.json` and `apk-details.json`.

| Package | Version | `.apk` Bytes | Installed Bytes | Files | Symlinks | ELFs | Scripts / Triggers | Special Bits | License (APKINDEX) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| `libbz2` | `1.0.8-r6` | 35,467 | 78,480 | 1 | 1 | 1 | 0 / 0 | 0 | `bzip2-1.0.6` |
| `libcrypto3` | `3.5.10-r0` | 1,981,271 | 5,226,070 | 10 | 0 | 6 | 0 / 0 | 0 | `Apache-2.0` |
| `libexpat` | `2.11.0-r0` | 65,235 | 149,184 | 1 | 1 | 1 | 0 / 0 | 0 | `MIT` |
| `libffi` | `3.8.2-r0` | 21,171 | 43,056 | 1 | 1 | 1 | 0 / 0 | 0 | `MIT` |
| `libgcc` | `15.2.0-r5` | 80,348 | 173,920 | 1 | 0 | 1 | 0 / 0 | 0 | `GPL-2.0-or-later AND LGPL-2.1-or-later` |
| `libncursesw` | `6.6_p20260516-r0` | 159,438 | 342,888 | 1 | 1 | 1 | 0 / 0 | 0 | `X11` |
| `libpanelw` | `6.6_p20260516-r0` | 5,563 | 17,960 | 1 | 1 | 1 | 0 / 0 | 0 | `X11` |
| `libssl3` | `3.5.10-r0` | 383,411 | 851,832 | 1 | 0 | 1 | 0 / 0 | 0 | `Apache-2.0` |
| `libstdc++` | `15.2.0-r5` | 961,295 | 2,804,104 | 1 | 1 | 1 | 0 / 0 | 0 | `GPL-2.0-or-later AND LGPL-2.1-or-later` |
| `mpdecimal` | `4.0.1-r0` | 78,803 | 196,552 | 2 | 2 | 2 | 0 / 0 | 0 | `BSD-2-Clause` |
| `musl` | `1.2.6-r3` | 415,466 | 670,312 | 1 | 1 | 1 | 0 / 0 | 0 | `MIT` |
| `ncurses-terminfo-base` | `6.6_p20260516-r0` | 22,172 | 103,017 | 40 | 1 | 0 | 0 / 0 | 0 | `X11` |
| `python3` | `3.14.10-r2` | 8,482,165 | 23,909,184 | 698 | 3 | 75 | 0 / 0 | 0 | `PSF-2.0` |
| `readline` | `8.3.3-r1` | 127,194 | 299,476 | 2 | 1 | 1 | 0 / 0 | 0 | `GPL-3.0-or-later` |
| `sqlite-libs` | `3.53.4-r0` | 877,769 | 1,640,464 | 1 | 1 | 1 | 0 / 0 | 0 | `blessing` |
| `xz-libs` | `5.8.5-r0` | 120,375 | 235,384 | 1 | 1 | 1 | 0 / 0 | 0 | `GPL-2.0-or-later AND 0BSD AND Public-Domain AND LGPL-2.1-or-later` |
| `zlib` | `1.4-r0` | 56,761 | 108,376 | 1 | 1 | 1 | 0 / 0 | 0 | `Zlib` |
| **Total (17 packages)** | — | **13,873,904** | **36,850,259** | **764** | **17** | **96** | **0 / 0** | **0** | — |

**Static hygiene confirmations across all 17 packages:**
- **Control scripts & triggers:** Confirmed **0** install/upgrade/deinstall scripts and **0** APK triggers across all 17 packages. Pure data extraction (route B1b / `FROM scratch`) requires no maintainer script execution.
- **File modes & special bits:** Confirmed **0** setuid, setgid, sticky, or world-writable files. Every single one of the 764 regular files has mode strictly `0o644` or `0o755`.
- **Architecture:** All 96 Alpine ELFs are `x86_64` (`ET_DYN` PIE/shared objects).

### 1.2 Complete ELF Dependency Map (`DT_NEEDED`, `DT_SONAME`, `PT_INTERP`, `RPATH`/`RUNPATH`)

#### Core Python & Musl ELFs (Zero Optional Library Links)
| Package | ELF Path | `PT_INTERP` | `DT_SONAME` | `RPATH`/`RUNPATH` | `DT_NEEDED` |
|---|---|---|---|---|---|
| `musl` | `lib/ld-musl-x86_64.so.1` | `None` | `libc.musl-x86_64.so.1` | `[]` / `[]` | `[]` |
| `python3` | `usr/bin/python3.14` | `/lib/ld-musl-x86_64.so.1` | `None` | `[]` / `[]` | `libpython3.14.so.1.0`, `libc.musl-x86_64.so.1` |
| `python3` | `usr/lib/libpython3.14.so.1.0` | `None` | `libpython3.14.so.1.0` | `[]` / `[]` | `libc.musl-x86_64.so.1` |
| `python3` | `usr/lib/libpython3.so` | `None` | `libpython3.so` | `[]` / `[]` | `libpython3.14.so.1.0`, `libc.musl-x86_64.so.1` |

**Key finding:** Neither `usr/bin/python3.14` nor `usr/lib/libpython3.14.so.1.0` nor `usr/lib/libpython3.so` directly links **any** optional external library (`libexpat`, `libssl`, `libcrypto`, `libsqlite3`, `libreadline`, `libbz2`, `liblzma`, `libmpdec`, `libncursesw`, `libpanelw`, `libffi`, or `libz`). Every optional library is linked **exclusively** by individual `usr/lib/python3.14/lib-dynload/*.so` C extensions.

#### `python3` `lib-dynload/*.so` Extensions (72 ELFs Total)
- **59 `lib-dynload/*.so` ELFs** link ONLY `libc.musl-x86_64.so.1` (or `[]` for `_heapq`), including `_json`, `_struct`, `_socket`, `fcntl`, `select`, `array`, `math`, `mmap`, `unicodedata`, `_posixsubprocess`, `_sha1`, `_sha2`, `_sha3`, `_md5`, `_blake2`, `_hmac`, `_elementtree` (runtime capsule dependency on `pyexpat`, see §3.1), and 14 internal CPython test modules (`_ctypes_test`, `_test*`, `_xxtestfuzz`, `xxlimited*`, `xxsubtype`).
- **13 `lib-dynload/*.so` ELFs** link external Alpine shared libraries:

| `lib-dynload/*.so` Extension | External `DT_NEEDED` | Provider Package | Required by Parser / `pypdfium2`? |
|---|---|---|---|
| `_ctypes.cpython-314-x86_64-linux-musl.so` | `libffi.so.8` | `libffi` | **YES** (`pypdfium2` uses `ctypes.CDLL`) |
| `zlib.cpython-314-x86_64-linux-musl.so` | `libz.so.1` | `zlib` | **RETAIN** (small, stdlib compression/zip) |
| `binascii.cpython-314-x86_64-linux-musl.so` | `libz.so.1` | `zlib` | **RETAIN** (used by stdlib `base64`/`email`/etc.) |
| `pyexpat.cpython-314-x86_64-linux-musl.so` | `libexpat.so.1` | `libexpat` | **NO** (prunable) |
| `_hashlib.cpython-314-x86_64-linux-musl.so` | `libcrypto.so.3` | `libcrypto3` | **NO** (CPython 3.14 HACL* `_sha2`/`_hmac` retained; see §2.3) |
| `_ssl.cpython-314-x86_64-linux-musl.so` | `libssl.so.3`, `libcrypto.so.3` | `libssl3`, `libcrypto3` | **NO** (offline worker; prunable) |
| `_sqlite3.cpython-314-x86_64-linux-musl.so` | `libsqlite3.so.0` | `sqlite-libs` | **NO** (prunable) |
| `readline.cpython-314-x86_64-linux-musl.so` | `libreadline.so.8` | `readline` | **NO** (prunable) |
| `_curses.cpython-314-x86_64-linux-musl.so` | `libncursesw.so.6` | `libncursesw` | **NO** (prunable) |
| `_curses_panel.cpython-314-x86_64-linux-musl.so` | `libpanelw.so.6` | `libpanelw` | **NO** (prunable) |
| `_bz2.cpython-314-x86_64-linux-musl.so` | `libbz2.so.1` | `libbz2` | **NO** (prunable) |
| `_lzma.cpython-314-x86_64-linux-musl.so` | `liblzma.so.5` | `xz-libs` | **NO** (prunable) |
| `_decimal.cpython-314-x86_64-linux-musl.so` | `libmpdec.so.4` | `mpdecimal` | **NO** (prunable; pure-Python `_pydecimal.py` remains) |

#### Remaining 15 Non-`python3`, Non-`musl` Alpine Package ELFs (20 ELFs)
- `libffi`: `usr/lib/libffi.so.8.5.2` (`SONAME: libffi.so.8`, `needed: [libc.musl-x86_64.so.1]`)
- `zlib`: `usr/lib/libz.so.1.4` (`SONAME: libz.so.1`, `needed: [libc.musl-x86_64.so.1]`)
- `libexpat`: `usr/lib/libexpat.so.1.14.0` (`SONAME: libexpat.so.1`, `needed: [libc.musl-x86_64.so.1]`)
- `libbz2`: `usr/lib/libbz2.so.1.0.8` (`SONAME: libbz2.so.1`, `needed: [libc.musl-x86_64.so.1]`)
- `xz-libs`: `usr/lib/liblzma.so.5.8.5` (`SONAME: liblzma.so.5`, `needed: [libc.musl-x86_64.so.1]`)
- `sqlite-libs`: `usr/lib/libsqlite3.so.3.53.4` (`SONAME: libsqlite3.so.0`, `RUNPATH: ['/usr/lib']`, `needed: [libc.musl-x86_64.so.1]`) — **only** Alpine ELF with a non-empty `RUNPATH`.
- `libncursesw`: `usr/lib/libncursesw.so.6.6` (`SONAME: libncursesw.so.6`, `needed: [libc.musl-x86_64.so.1]`)
- `libpanelw`: `usr/lib/libpanelw.so.6.6` (`SONAME: libpanelw.so.6`, `needed: [libncursesw.so.6, libc.musl-x86_64.so.1]`)
- `readline`: `usr/lib/libreadline.so.8.3` (`SONAME: libreadline.so.8`, `needed: [libncursesw.so.6, libc.musl-x86_64.so.1]`)
- `libcrypto3` (6 ELFs): `usr/lib/libcrypto.so.3` (`SONAME: libcrypto.so.3`, `needed: [libc.musl-x86_64.so.1]`), plus `usr/lib/engines-3/{afalg,loader_attic,padlock}.so` and `usr/lib/ossl-modules/legacy.so` (`needed: [libcrypto.so.3, libc.musl-x86_64.so.1]`), and `usr/lib/engines-3/capi.so` (`needed: []`).
- `libssl3`: `usr/lib/libssl.so.3` (`SONAME: libssl.so.3`, `needed: [libcrypto.so.3, libc.musl-x86_64.so.1]`)
- `libgcc`: `usr/lib/libgcc_s.so.1` (`SONAME: libgcc_s.so.1`, `needed: [libc.musl-x86_64.so.1]`)
- `libstdc++`: `usr/lib/libstdc++.so.6.0.34` (`SONAME: libstdc++.so.6`, `needed: [libc.musl-x86_64.so.1, libgcc_s.so.1]`)
- `mpdecimal` (2 ELFs): `usr/lib/libmpdec.so.4.0.1` (`SONAME: libmpdec.so.4`, `needed: [libc.musl-x86_64.so.1]`) and `usr/lib/libmpdec++.so.4.0.1` (`SONAME: libmpdec++.so.4`, `needed: [libmpdec.so.4, libstdc++.so.6, libgcc_s.so.1, libc.musl-x86_64.so.1]`). **Note:** `libmpdec++.so.4` is the *sole* reason `libstdc++` and `libgcc` appear in the 17-package Alpine closure.

---

## 2. Exact Stdlib Import & C-Extension Dependency Graph

### 2.1 Parser Worker Runtime AST Imports

AST parsing of `workers/parser/{digital_pdf,keyless_pdf,input_transport,result_transport,process_guard,keyless_transport,sealed_source,source_channel}.py`, `workers/parser/image/probe.py`, and their imported contract module `backend/modules/ingestion/contracts.py` yields the following exact top-level stdlib union:

`__future__`, `array`, `contextlib`, `dataclasses`, `fcntl`, `hashlib`, `hmac`, `itertools`, `json`, `os`, `pathlib`, `re`, `select`, `selectors`, `signal`, `socket`, `stat`, `struct`, `subprocess`, `sys`, `tempfile`, `time`, `uuid` (plus third-party `pypdfium2`).

Specific cryptographic calls observed across all `workers/parser/*.py` files:
- `hashlib.sha256`
- `hmac.compare_digest`, `hmac.digest`, `hmac.new`
- **Zero** references anywhere in `workers/parser/` to `xml`, `pyexpat`, `expat`, `elementtree`, `ssl`, `sqlite3`, `bz2`, `lzma`, `decimal`, `curses`, `readline`, `plistlib`, or `pydoc`.

### 2.2 `pypdfium2 5.15.2` Wheel AST Imports

AST parsing of all 42 `.py` files in `work/e1a-extract/wheel-texts.json` yields:
- **Core library (`pypdfium2/`, `pypdfium2_raw/`, `pypdfium2_cfg/`):** `atexit`, `codecs`, `collections`, `ctypes` (including `ctypes.util`), `enum`, `json`, `logging`, `math`, `os`, `pathlib`, `platform`, `sys`, `typing`, `uuid`, `warnings`, `weakref` (plus optional lazy imports `PIL`, `numpy`, `tabulate` in `_lazy.py` which are never needed for digital PDF text extraction).
- **CLI subpackage (`pypdfium2_cli/`, unused by parser worker):** additionally imports `argparse`, `colorsys`, `concurrent`, `functools`, `importlib`, `multiprocessing`, `traceback`, `types` (and optional `PIL`, `cv2`, `numpy`).
- **Library loading (`pypdfium2_raw/bindings.py`):** Generated with `ctypesgen --rt-libpaths './{prefix}{name}.{suffix}' --no-system-libsearch`. Loads `./libpdfium.so` directly via `ctypes.CDLL` without system library search (`search_sys=False`), though `ctypes.util` is imported at module top level (which imports only `os`, `shutil`, `subprocess`, `sys`, `re`, `struct`).
- **Zero** references anywhere in `pypdfium2` to `xml`, `expat`, `ssl`, `sqlite3`, `bz2`, `lzma`, `decimal`, `curses`, `readline`, or `hashlib`.

### 2.3 CPython 3.14 Startup & `hashlib`/`hmac` Compatibility Notes

- **Startup & core runtime:** `site.py`, `encodings`, `io`, `os`, `sys`, `stat`, `codecs`, `json` (`_json`), `struct` (`_struct`), `ctypes` (`_ctypes` → `libffi.so.8`), `socket` (`_socket`), `fcntl`, `select`, `array`, `math`, `subprocess` (`_posixsubprocess`), `tempfile`, `uuid` require ONLY `musl`, `libpython3.14.so.1.0`, `libffi`, and musl-only `lib-dynload/*.so` extensions (plus `zlib` for `zlib`/`binascii`).
- **Python 3.14 `hashlib` / `hmac` without `libcrypto3`:** CPython 3.14 ships standalone HACL* C extensions in `usr/lib/python3.14/lib-dynload/`:
  - `_sha2.cpython-314-x86_64-linux-musl.so` (56,704 B, `DT_NEEDED: [libc.musl-x86_64.so.1]`)
  - `_sha1.cpython-314-x86_64-linux-musl.so` (18,944 B, musl-only)
  - `_sha3.cpython-314-x86_64-linux-musl.so` (36,864 B, musl-only)
  - `_md5.cpython-314-x86_64-linux-musl.so` (23,032 B, musl-only)
  - `_blake2.cpython-314-x86_64-linux-musl.so` (80,608 B, musl-only)
  - `_hmac.cpython-314-x86_64-linux-musl.so` (134,272 B, musl-only)
  When `_hashlib` and `libcrypto3` are omitted, `hashlib.sha256` and `hmac.{compare_digest,digest,new}` fall back cleanly to CPython's built-in HACL* `_sha2` and `_hmac` C extensions with **zero** OpenSSL dependency, eliminating 5.23 MB and 6 ELFs (`libcrypto.so.3` + 4 OpenSSL engines + `legacy.so`).
- **Alternative Profile B (`minimal-5pkg-with-libcrypto3`):** If a future runtime test ever requires OpenSSL-backed `hashlib` features (e.g., `hashlib.scrypt` or OpenSSL-accelerated `pbkdf2_hmac`), `libcrypto3 3.5.10-r0` and `_hashlib.cpython-314-x86_64-linux-musl.so` can be retained independently without `libssl3` or `libexpat`.

---

## 3. Explicit Pruning Assessment (`libexpat`, Optional Packages, Wheel ELFs & SBOM)

### 3.1 `pypdfium2` Musllinux Wheel ELF `DT_NEEDED` Verification

From `work/e1a-extract/wheel-details.json` (`pypdfium2-5.15.2-py3-none-musllinux_1_2_x86_64.whl`, 93 members, 92 RECORD members verified):

| Wheel ELF Member | `DT_SONAME` | `RPATH` | `DT_NEEDED` | Provider |
|---|---|---|---|---|
| `pypdfium2_raw/libpdfium.so` | `libpdfium.so` | `$ORIGIN/../pypdfium2.libs` | `libstdc++-5d72f927.so.6.0.33`, `libgcc_s-0cd532bd.so.1`, `libc.musl-x86_64.so.1` | Bundled in wheel (`$ORIGIN/../pypdfium2.libs`) + Alpine `musl` |
| `pypdfium2.libs/libstdc++-5d72f927.so.6.0.33` | `libstdc++-5d72f927.so.6.0.33` | `$ORIGIN` | `libc.musl-x86_64.so.1`, `libgcc_s-0cd532bd.so.1` | Alpine `musl` + Bundled in wheel (`$ORIGIN`) |
| `pypdfium2.libs/libgcc_s-0cd532bd.so.1` | `libgcc_s-0cd532bd.so.1` | `[]` | `libc.musl-x86_64.so.1` | Alpine `musl` |

**100% deterministic conclusion:** The wheel's 3 native ELFs require **ONLY `libc.musl-x86_64.so.1`** from the Alpine base filesystem (musl integrates `libm`, `libpthread`, `librt`, and `libdl` into `libc.musl-x86_64.so.1`). They do **NOT** require Alpine's `libgcc` or `libstdc++`.

### 3.2 Explicit Evaluation of `libexpat` & Optional Packages (`minimal-4pkg` Profile)

- **`libexpat` (`2.11.0-r0`) + `pyexpat` + `_elementtree`:**
  - `libexpat.so.1` is linked **only** by `usr/lib/python3.14/lib-dynload/pyexpat.cpython-314-x86_64-linux-musl.so`.
  - `_elementtree.cpython-314-x86_64-linux-musl.so` has `DT_NEEDED: [libc.musl-x86_64.so.1]`, **not** `libexpat.so.1`, but at runtime it calls `PyCapsule_Import("pyexpat.expat_CAPI")` to obtain Expat bindings. Therefore, omitting `libexpat` must prune **both** `pyexpat` and `_elementtree` together.
  - Neither CPython startup, the parser worker, nor `pypdfium2` imports `pyexpat`, `_elementtree`, or `xml.*`.
- **Proposed `minimal-4pkg` Filesystem (see [proposed-minimal-files.json](proposed-minimal-files.json)):**
  - **Retained Alpine packages (4):** `musl` (`1.2.6-r3`), `python3` (`3.14.10-r2`), `libffi` (`3.8.2-r0`), `zlib` (`1.4-r0`).
  - **Omitted Alpine packages (13):** `libexpat`, `libcrypto3`, `libssl3`, `sqlite-libs`, `readline`, `libncursesw`, `libpanelw`, `ncurses-terminfo-base`, `libbz2`, `xz-libs`, `mpdecimal`, `libstdc++`, `libgcc` (removing **4,898,341** `.apk` bytes, **12,119,331** installed bytes, and **18** Alpine ELFs, plus removing GPL-3.0-or-later `readline`).
  - **Pruned paths inside `python3` (11 `lib-dynload/*.so` files):** `_bz2`, `_curses`, `_curses_panel`, `_decimal`, `_elementtree`, `_hashlib`, `_lzma`, `_sqlite3`, `_ssl`, `pyexpat`, `readline`.
  - **Optional secondary hardening candidates (not pruned in `minimal-4pkg`, documented in JSON):** 14 CPython internal test/fuzz/example extensions (`_ctypes_test`, `_testbuffer`, `_testcapi`, `_testclinic`, `_testclinic_limited`, `_testimportmultiple`, `_testinternalcapi`, `_testlimitedcapi`, `_testmultiphase`, `_testsinglephase`, `_xxtestfuzz`, `xxlimited`, `xxlimited_35`, `xxsubtype` — 962,504 bytes, musl-only).
  - **Automated `DT_NEEDED` & `PT_INTERP` verification:** All **70 retained ELFs** (**67** Alpine + **3** wheel) were verified mechanically against the 5 retained system SONAMEs (`libc.musl-x86_64.so.1`, `libffi.so.8`, `libpython3.14.so.1.0`, `libpython3.so`, `libz.so.1`) and 3 wheel SONAMEs (`libpdfium.so`, `libstdc++-5d72f927.so.6.0.33`, `libgcc_s-0cd532bd.so.1`). Result: **`PASS_ZERO_UNMET_DEPENDENCIES` (0 unmet `DT_NEEDED`, 0 unmet `PT_INTERP`)**.

### 3.3 Package-Ownership & SBOM / `/lib/apk/db/installed` Accounting

Following Sebaverse's P2-2 precedent ([manifest.json](../../../workers/parser/image/manifest.json)), if a future authorized stage builds a `FROM scratch` owned filesystem from these 4 Alpine packages + wheel:
1. **Truthful `/lib/apk/db/installed`:** Emit APK DB stanzas (`P:`, `V:`, `A:`, `L:`, `S:`, `I:`, `o:`, `c:`, `t:`, `F:`, `R:`) **only** for the 4 actually retained packages (`musl`, `python3`, `libffi`, `zlib`) using exact signed upstream metadata. Never list omitted packages (`libexpat`, `libcrypto3`, etc.) in `/lib/apk/db/installed`, and never strip retained packages to hide them from scanners.
2. **Pruned `python3` file list:** Omit the 11 pruned `lib-dynload/*.so` paths from `python3`'s `F:`/`R:` entries in `/lib/apk/db/installed` while preserving `P:python3` / `V:3.14.10-r2` intact, so Syft/Grype accurately catalog CPython `3.14.10-r2` and its file inventory matches disk 1:1.
3. **Distro identification (`/etc/os-release`):** Include a minimal `/etc/os-release` identifying `ID=alpine` and `VERSION_ID=3.24` so Grype matches against the Alpine v3.24 SecDB feed instead of uncontextualized CPE matching.
4. **Python wheel & bundled native libraries:** Retain `pypdfium2-5.15.2.dist-info/METADATA` and `RECORD` in `site-packages` so Syft/Grype catalog `pypdfium2 5.15.2`. Because wheel-bundled native binaries (`libpdfium.so`, `libstdc++-5d72f927.so.6.0.33`, `libgcc_s-0cd532bd.so.1`) are not in `/lib/apk/db/installed`, they must remain explicitly tracked in the owned image manifest and SBOM review.

---

## 4. Honest Compatibility & Security Limitations

### 4.1 What Breaks When Each Package / Extension Is Omitted

| Omitted Package(s) | Pruned `python3` Extension(s) | Exact Functionality That Breaks |
|---|---|---|
| `libexpat` | `pyexpat`, `_elementtree` | `xml.parsers.expat`, `xml.etree.ElementTree`, `xml.dom.*`, `xml.sax.*`, `plistlib` (XML format), `xmlrpc.*`, and `pydoc` XML helpers. |
| `libcrypto3` | `_hashlib` | `_hashlib` and OpenSSL-specific `hashlib` APIs (`scrypt`, OpenSSL-only digest names, OpenSSL-accelerated `pbkdf2_hmac`). Standard `sha256`/`sha1`/`sha3`/`md5`/`blake2`/`hmac` remain via HACL* C modules. |
| `libssl3` | `_ssl` | `ssl`, `http.client.HTTPSConnection`, `urllib.request` HTTPS, and any TLS client/server code. |
| `sqlite-libs` | `_sqlite3` | `sqlite3` and `dbm.sqlite3`. |
| `mpdecimal`, `libstdc++`, `libgcc` | `_decimal` | C-accelerated `decimal` (`_decimal`); stdlib pure-Python `_pydecimal` fallback remains available. System `libstdc++.so.6` / `libgcc_s.so.1` absent (wheel carries its own copies). |
| `readline` | `readline` | Interactive `readline` line editing and history. |
| `libncursesw`, `libpanelw`, `ncurses-terminfo-base` | `_curses`, `_curses_panel` | `curses`, `curses.panel`, and terminfo database lookups. |
| `libbz2` | `_bz2` | `bz2`, `compression.bz2`, and `tarfile`/`shutil` bzip2 modes. |
| `xz-libs` | `_lzma` | `lzma`, `compression.lzma`, and `tarfile`/`shutil` xz/lzma modes. |

### 4.2 Explicit Runtime & Security Non-Guarantees

1. **Not runtime-tested:** Pruning is **NOT** assumed or proven safe until verified in a future authorized runtime stage (isolated container startup, `python3 -I` stdlib & `hashlib.sha256`/`hmac` checks, `pypdfium2` PDF text extraction probe, parser worker smoke tests, and Syft/Grype scan verification).
2. **Removing a scanner match does NOT prove security:** Omitting `libexpat` (or `libcrypto3`/`libssl3`/`sqlite-libs`) removes only that specific uncalled code surface. It does **not** make the parser sandbox "secure" — the retained attack surface still includes `musl 1.2.6-r3`, `python3 3.14.10-r2`, `libffi 3.8.2-r0`, `zlib 1.4-r0`, and the wheel-bundled `libpdfium.so`, `libstdc++-5d72f927.so.6.0.33`, and `libgcc_s-0cd532bd.so.1`, all of which remain governed by parser isolation, process guard, and release-gate controls.
