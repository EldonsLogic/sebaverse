# AUTH-041 (Alpine E1a): Musllinux Wheel, PDFium & Licensing Analysis

- **Date:** 2026-12-06
- **Authority / Scope:** AUTH-041, Alpine E1a data-only inspection (`manifest-verified.json` status: `ALL_18_ARTIFACTS_VERIFIED`).
- **Method & Constraints:** Strictly static, read-only inspection via `python3 -I` over verified local artifacts (`work/e1a-extract/{wheel-details,wheel-texts,apk-details}.json`, `development/evidence/parser-e1a-alpine-closure-2026-12-06/manifest-verified.json`, `development/evidence/parser-p2-3-fixed-package-assessment-2026-12-06/blocking-cves.json`, and raw ZIP bytes of `work/e1a-data/wheel/pypdfium2-5.15.2-py3-none-musllinux_1_2_x86_64.whl`). Zero packages installed, zero wheels imported, zero binaries or scripts executed, zero images built, zero network/CI calls.
- **Evidence Discipline:** Every finding below distinguishes **Observed evidence**, **Inference**, and **Open legal/notice obligation** (per root `AGENTS.md` and U39).

---

## Executive Summary

1. **CRITICAL CVE / PATCHABILITY FINDING (Observed evidence + Inference):** Unlike the earlier `manylinux_2_17_x86_64` wheel (1 ELF, statically linked C++ runtime), `pypdfium2-5.15.2-py3-none-musllinux_1_2_x86_64.whl` is a `sourcebuild-native` build repaired by `auditwheel 6.8.2` that **vendors two Alpine GCC `14.2.0-r6` runtime shared libraries** inside `pypdfium2.libs/`: `libstdc++-5d72f927.so.6.0.33` and `libgcc_s-0cd532bd.so.1`. This is confirmed both by `pypdfium2-5.15.2.dist-info/sboms/auditwheel.cdx.json` (`pkg:apk/alpine/libgcc@14.2.0-r6`, `pkg:apk/alpine/libstdc%2B%2B@14.2.0-r6`) and by raw ELF strings (`GCC: (Alpine 14.2.0) 14.2.0`, `/home/buildozer/aports/main/gcc/src/gcc-14.2.0/libstdc++-v3/...`). Because `pypdfium2_raw/libpdfium.so` sets `DT_RPATH=$ORIGIN/../pypdfium2.libs` and mangled `DT_NEEDED` names (`libstdc++-5d72f927.so.6.0.33`, `libgcc_s-0cd532bd.so.1`), **Alpine v3.24 OS updates (`libgcc 15.2.0-r5`, `libstdc++ 15.2.0-r5`) CANNOT patch the wheel's vendored GCC 14.2.0-r6 libraries**. Both `CVE-2026-95619` (High, `libstdc++` aligned `operator new` integer overflow; aligned-new symbols are exported by the vendored `libstdc++`) and `CVE-2026-102010` (High, `libstdc++` `priority_queue` `erase_if` UAF) therefore remain directly relevant to the wheel artifact regardless of Alpine base-image patching.
2. **Statically Linked PDFium Blind Spot (Observed evidence + Inference):** Heuristic static string inspection of `libpdfium.so` (8,340,209 bytes) confirms statically linked Chromium-forked `zlib` (`1.3.2.1-motley`), `ICU 78` (`icudt78l`, `icu_78`), `FreeType`, `OpenJPEG`, `libjpeg-turbo` (Chromium-prefixed), `LittleCMS (lcms2)`, `AGG 2.3`, `fast_float`, and `dragonbox` (with no V8/XFA runtime or Skia detected). Standard OS/Python SBOM scanners (Syft/Grype) cannot reliably enumerate these statically linked libraries; whether they see the vendored `libgcc@14.2.0-r6` and `libstdc++@14.2.0-r6` depends on whether the scanner ingests `dist-info/sboms/auditwheel.cdx.json`.
3. **U39 Open-Source & Notice Status (Observed evidence + Open obligations):** All 17 Alpine packages and the `pypdfium2` wheel are open-source with zero paid licenses or spend (U39 compliant). For **internal-only SaaS execution**, no AGPL components exist and copyleft redistribution clauses are not triggered. However, **16 of 17 Alpine `.apk`s omit license/notice texts** (only `python3` ships `usr/lib/python3.14/LICENSE.txt`, and it omits separate `mimalloc`/`HACL*` attribution texts), and Alpine's `libgcc`/`libstdc++` omit the GCC Runtime Library Exception text. By contrast, the `pypdfium2` musllinux wheel **does** bundle full GPLv3 + GCC Runtime Library Exception 3.1 text in `BUILD_LICENSES/cibw_musl/libgcc_and_libstdc++.txt`. External container redistribution would require assembling notices for all 16 Alpine packages plus corresponding-source compliance for GPL binaries (`readline`, `libgcc`/`libstdc++`, vendored `libgcc`/`libstdc++`, and GPL portions of `xz-libs`).

---

## 1. Musllinux Wheel Static Inspection

### 1.1 Verified Artifact Identity (Observed evidence)

Source: [manifest-verified.json](manifest-verified.json) and `work/e1a-extract/wheel-details.json`.

| Field | Verified Value |
| --- | --- |
| Filename | `pypdfium2-5.15.2-py3-none-musllinux_1_2_x86_64.whl` |
| Size | `5,193,509` bytes |
| SHA-256 | `ef452a7178744196d4ff97029f46b56a13817346fc7ee0473c75643512276b3a` |
| Upload time (PyPI) | `2026-11-09T15:33:19.228021Z` (`yanked: false`) |
| Archive members | `93` total (`92` RECORD-verified + `pypdfium2-5.15.2.dist-info/RECORD`) |
| ELF binaries | `3` (`pypdfium2_raw/libpdfium.so`, `pypdfium2.libs/libgcc_s-0cd532bd.so.1`, `pypdfium2.libs/libstdc++-5d72f927.so.6.0.33`) |
| License files | `37` (`3` in `LICENSES/`, `34` in `BUILD_LICENSES/`) |
| Bundled SBOM | `pypdfium2-5.15.2.dist-info/sboms/auditwheel.cdx.json` (CycloneDX 1.4, `auditwheel 6.8.2`) |

### 1.2 Metadata, Version Manifests & Python Native-Loading Code (Observed evidence)

- **`WHEEL`:** `Wheel-Version: 1.0`, `Generator: setuptools (84.2.1)`, `Root-Is-Purelib: false`, `Tag: py3-none-musllinux_1_2_x86_64`.
- **`METADATA`:** `Metadata-Version: 2.4`, `Name: pypdfium2`, `Version: 5.15.2`, `Requires-Python: >= 3.6`, `Requires-Dist`: **none** (zero Python package dependencies), `License: BSD-3-Clause, Apache-2.0, dependency licenses`, 37 `License-File` headers.
- **`pypdfium2/version.json`:** `5.15.2` (`data_source: "git"`, `dirty: false`, `is_editable: false`).
- **`pypdfium2_raw/version.json`:** PDFium `159.0.8149.0`, `origin: "sourcebuild-native"`, `flags: []` (no V8/XFA build flags).
- **`pypdfium2-5.15.2.dist-info/sboms/auditwheel.cdx.json`:** Produced by `auditwheel 6.8.2`; declares two vendored Alpine dependencies:
  - `pkg:apk/alpine/libgcc@14.2.0-r6` (bom-ref hash `#933a623c9e323e83b1734e630a342f206999adc096732a3fea9896fa0181ea29`)
  - `pkg:apk/alpine/libstdc%2B%2B@14.2.0-r6` (bom-ref hash `#76f023cbc3d7b369d6008f354e88aa983d13e4bd8f06e4e49a01686039fe1509`)
- **Python native-loading code (`wheel-texts.json`):**
  - `pypdfium2_raw/bindings.py` (lines 1–73): Generated by `ctypesgen` with `--rt-libpaths './{prefix}{name}.{suffix}' --no-system-libsearch`. Calls `_get_library(name='pdfium', dllclass=ctypes.CDLL, libpaths=('./{prefix}{name}.{suffix}',), search_sys=False)`. Resolves `./libpdfium.so` relative to `pypdfium2_raw/bindings.py` and loads it via `ctypes.CDLL` (requires CPython `_ctypes` → `libffi`). Does not search system paths, spawn subprocesses, or download binaries at runtime.
  - `pypdfium2_raw/__init__.py`: Contains a FreeBSD-only `system-libreoffice` branch (`ctypes.CDLL` of `/usr/local/lib/libabsl_strings.so` and `libopenjp2.so`), inert on Linux; otherwise re-exports `pypdfium2_raw.bindings.*`.
  - `pypdfium2/_library_scope.py`: On import, calls `FPDF_InitLibraryWithConfig(FPDF_LIBRARY_CONFIG(version=2, m_pUserFontPaths=None, m_pIsolate=None, m_v8EmbedderSlot=0))` and registers `atexit.register(destroy_lib)` to close weakref-tracked objects and call `FPDF_DestroyLibrary()`.

### 1.3 ELF Binary Inspection & Comparison to `manylinux_2_17_x86_64` (Observed evidence)

All three wheel ELFs are ELF64 little-endian `ET_DYN` `EM_X86_64` shared objects with `PT_INTERP=None` and `DT_RUNPATH=[]`:

| Member | Size (B) | SHA-256 (prefix) | `DT_SONAME` | `DT_NEEDED` | `DT_RPATH` | `VERNEED` | Undefined `.dynsym` (flagged) |
| --- | ---: | --- | --- | --- | --- | --- | --- |
| `pypdfium2_raw/libpdfium.so` | 8,340,209 | `aa224cee...2db47b9` | `libpdfium.so` | `libstdc++-5d72f927.so.6.0.33`, `libgcc_s-0cd532bd.so.1`, `libc.musl-x86_64.so.1` | `$ORIGIN/../pypdfium2.libs` | `libgcc_s-0cd532bd.so.1`: `GCC_3.0`, `GCC_3.4` | 153 (`syscall`; no `dlopen`/`exec*`/`fork`/`socket`) |
| `pypdfium2.libs/libstdc++-5d72f927.so.6.0.33` | 3,940,969 | `28c43a1f...337c930f` | `libstdc++-5d72f927.so.6.0.33` | `libc.musl-x86_64.so.1`, `libgcc_s-0cd532bd.so.1` | `$ORIGIN` | `libgcc_s-0cd532bd.so.1`: `GCC_3.0`, `GCC_3.3`, `GCC_3.4`, `GCC_4.2.0` | 182 (`syscall`) |
| `pypdfium2.libs/libgcc_s-0cd532bd.so.1` | 183,337 | `42b5f2c8...e8dcff8f` | `libgcc_s-0cd532bd.so.1` | `libc.musl-x86_64.so.1` | *(none)* | *(none)* | 24 *(none flagged)* |

**Comparison to earlier `manylinux_2_17_x86_64` wheel** ([parser-p1-wheel-glibc-2026-12-06.md](../../../development/evidence/parser-p1-wheel-glibc-2026-12-06.md)):

| Attribute | `manylinux_2_17_x86_64` (P1b) | `musllinux_1_2_x86_64` (E1a) |
| --- | --- | --- |
| Archive members | 90 | 93 (+2 vendored `.so`s, +`auditwheel.cdx.json`) |
| Build origin | `sourcebuild-toolchained` (statically linked C++ runtime) | `sourcebuild-native` (dynamically linked to GCC `libstdc++`/`libgcc_s`, repaired by `auditwheel 6.8.2`) |
| ELF count | 1 (`libpdfium.so`, 8,271,176 B) | 3 (`libpdfium.so` 8,340,209 B + vendored `libstdc++` 3,940,969 B + vendored `libgcc_s` 183,337 B) |
| `DT_RPATH` / `DT_RUNPATH` | None | `DT_RPATH=$ORIGIN/../pypdfium2.libs` (`libpdfium.so`); `DT_RPATH=$ORIGIN` (`libstdc++`) |
| External OS `DT_NEEDED` | `libpthread.so.0`, `libm.so.6`, `libgcc_s.so.1`, `libc.so.6`, `ld-linux-x86-64.so.2` | `libc.musl-x86_64.so.1` only (C++ and GCC runtime vendored inside wheel) |
| Raw `syscall` import | Yes (`syscall@GLIBC_2.2.5`) | Yes (`syscall` in both `libpdfium.so` and vendored `libstdc++`) — seccomp/namespaces still required for isolation |

### 1.4 Critical Check: Vendored `libstdc++` / `libgcc_s` Provenance & GCC 14.x CVE Impact

**Observed evidence (raw ZIP bytes, never executed):**
- `pypdfium2.libs/libgcc_s-0cd532bd.so.1`:
  - Compiler comment string: `GCC: (Alpine 14.2.0) 14.2.0`
  - Symbol version strings: `GCC_3.0`, `GCC_3.3`, `GCC_3.3.1`, `GCC_3.4`, `GCC_3.4.2`, `GCC_3.4.4`, `GCC_4.0.0`, `GCC_4.2.0`, `GCC_4.3.0`, `GCC_4.7.0`, `GCC_7.0.0`, `GCC_12.0.0`, `GCC_13.0.0`, `GCC_14.0.0`.
- `pypdfium2.libs/libstdc++-5d72f927.so.6.0.33`:
  - Compiler comment string: `GCC: (Alpine 14.2.0) 14.2.0`
  - Embedded build paths: `/home/buildozer/aports/main/gcc/src/gcc-14.2.0/libstdc++-v3/...` (e.g., `include/bits/cow_string.h`, `src/c++11/debug.cc`, `src/c++17/memory_resource.cc`).
  - `GLIBCXX_3.*` / `CXXABI_1.*` symbol version tags: **none present** (consistent with Alpine's musl GCC `--disable-symvers` build).
  - Exported aligned `operator new`/`delete` symbols: `_ZnwmSt11align_val_t`, `_ZnwmSt11align_val_tRKSt9nothrow_t`, `_ZnamSt11align_val_t`, `_ZnamSt11align_val_tRKSt9nothrow_t` (plus `_Zdl*`/`_Zda*` counterparts).
- `pypdfium2-5.15.2.dist-info/sboms/auditwheel.cdx.json`:
  - Explicitly identifies the vendored binaries as Alpine **`libgcc@14.2.0-r6`** and **`libstdc++@14.2.0-r6`**.

**Impact on GCC 14.x / `libstdc++` CVEs from [blocking-cves.json](../../../development/evidence/parser-p2-3-fixed-package-assessment-2026-12-06/blocking-cves.json) (Observed evidence + Inference):**
- **`CVE-2026-95619` (High):** Integer overflow in `libstdc++` aligned `operator new` on large inputs, leading to undersized allocation / memory corruption (reported in Debian against GCC `14.2.0-19`). The vendored `libstdc++-5d72f927.so.6.0.33` is built from GCC `14.2.0` (Alpine `14.2.0-r6`) and exports the aligned `operator new` symbols. While `libpdfium.so` does not directly reference `align_val_t` in its `.dynsym` table, transitive/inlined or internal `libstdc++` reachability is not disproven by `.dynsym` alone.
- **`CVE-2026-102010` (High):** Use-after-free in `libstdc++` `erase_if` on binary heap `priority_queue` (reported against GCC `14.2.0-19`). Same GCC `14.2.0` lineage applies to the vendored `libstdc++`.
- **Why Alpine OS updates CANNOT patch these binaries (Observed evidence → Inference):** Alpine v3.24 ships `libgcc 15.2.0-r5` and `libstdc++ 15.2.0-r5` (`so:libstdc++.so.6=6.0.34`). However, `auditwheel` rewrote `libpdfium.so` to require the hash-mangled SONAMEs `libstdc++-5d72f927.so.6.0.33` and `libgcc_s-0cd532bd.so.1` via `DT_RPATH=$ORIGIN/../pypdfium2.libs`. At runtime, the musl dynamic linker will **always** load the wheel's vendored GCC `14.2.0-r6` copies and ignore Alpine's system `15.2.0-r5` libraries. Patching or eliminating these CVEs in the wheel requires either:
  1. an upstream `pypdfium2` musllinux wheel built in a patched/newer musllinux container (GCC 15+ or patched 14.2.0), or
  2. a Sebaverse-controlled `sourcebuild-native` linking against Alpine's system `libstdc++.so.6` / `libgcc_s.so.1` (without auditwheel vendoring).

---

## 2. Bundled PDFium & Third-Party Component Findings

### 2.1 Bundled License Files in the Wheel (Observed evidence)

All 37 license files in `pypdfium2-5.15.2.dist-info/licenses/` (exact sizes and SHA-256s recorded in `work/e1a-extract/wheel-details.json`):

- **`LICENSES/` (3 files — `pypdfium2` itself):**
  - `Apache-2.0.txt` (11,358 B), `BSD-3-Clause.txt` (1,459 B) — dual-licensed `pypdfium2` code.
  - `CC-BY-4.0.txt` (14,527 B) — documentation and examples.
- **`BUILD_LICENSES/` top-level & `SHARED/` (20 files — PDFium and core third-party deps):**
  - `SHARED/Apache-2.0.txt` (11,360 B)
  - `abseil.txt` (`#include ./SHARED/Apache-2.0.txt`), `agg23.txt` (AGG 2.3), `dragonbox-Apache2-LLVM.txt`, `dragonbox-Boost.txt` (BSL-1.0), `fast_float.txt` (MIT), `freetype.txt` (FTL), `harfbuzz.txt` (Old MIT), `highway.txt` (`#include ./SHARED/Apache-2.0.txt`), `icu.txt` (Unicode-3.0), `lcms.txt` (MIT), `libjpeg_turbo.ijg` & `libjpeg_turbo.md` (IJG / BSD-3-Clause / Zlib), `libopenjpeg.txt` (BSD-2-Clause), `libpng.txt` (PNG Reference Library License v2), `libtiff.txt` (libtiff), `pdfium-binaries.txt` (Benoit Blanchon, Apache-2.0/MIT), `pdfium.txt` (BSD-3-Clause), `simdutf.txt` (Apache-2.0/MIT), `zlib.txt` (Zlib).
- **`BUILD_LICENSES/` platform/variant subdirectories (14 files — shipped generically across wheels):**
  - `cibw_musl/libgcc_and_libstdc++.txt` (35,867 B) — **GCC Runtime Library Exception v3.1 + GPLv3** (directly applicable to this `musllinux` wheel).
  - `pbin_musl/musl.txt` (6,196 B, MIT) — musl C library notice.
  - `pbin_and_sbuild/brotli.txt` (MIT), `pbin_and_sbuild/libyuv.txt` (BSD-3-Clause).
  - `all_except_musl/llvm-libc.txt` (Apache-2.0 WITH LLVM-exception; non-musl builds).
  - `android/{catapult,cpu_features,libunwind}.txt` (Android-only).
  - `v8_xfa/{bigint,fdlibm,fp16,inspector_protocol,strongtalk,v8}.txt` (V8/XFA builds only; `flags: []` indicates V8/XFA is disabled in this wheel).

### 2.2 Bounded Heuristic Binary String Inspection of `libpdfium.so`

> **Caveat (Evidence classification):** The findings below are **bounded heuristic evidence** from scanning printable ASCII strings in raw ZIP bytes of `pypdfium2_raw/libpdfium.so` (8,340,209 B). This is **not** a complete SBOM; stripped binaries or header-only libraries may leave no version strings.

| Component | Heuristic String Signal Observed in `libpdfium.so` | Version Recovered? |
| --- | --- | --- |
| Build toolchain / libc | `GCC: (Alpine 14.2.0) 14.2.0`, `/home/buildozer/aports/main/musl/src/musl-1.2.5` | GCC 14.2.0 / musl 1.2.5 (build env) |
| **zlib (Chromium fork)** | `1.3.2.1-motley`, `Cr_z_adler32`, `Cr_z_inflate_fast_chunk_`, `gzlib.c` | Yes (`1.3.2.1-motley`) |
| **ICU** | `icudt78l`, `N6icu_787UMemoryE`, `N6icu_7811Normalizer2E`, `ICU_DATA` | Major version (`ICU 78`) |
| **FreeType** | `FT_Init_FreeType`, `FT_Library_Version`, `FT_Activate_Size`, `fx_freetype.cpp`, `FREETYPE_PROPERTIES` | No exact version string |
| **OpenJPEG** | `openjpeg.c`, `opj_j2k_read_tlm()`, `OPJ_NUM_THREADS`, `OPJ_J2K_MAXBANDS` | No exact version string |
| **libjpeg-turbo** | `chromium_jpeg_CreateDecompress`, `libjpeg_turbo/simd/x86_64/jdcolor-avx2.asm`, `jsimd_ycc_rgb_convert_*` | No exact version string |
| **LittleCMS (lcms2)** | `cmsCreateTransform`, `cmsCreateMultiprofileTransformTHR`, `_cmsLCMScolorSpace` | No exact version string |
| **AGG 2.3** | `cfx_agg_bitmapcomposer.cpp`, `CFX_AggRenderer`, `CFX_AggDeviceDriver` | No exact version string |
| **fast_float** | `_ZN10fast_float22parse_number_slow_path...` | No exact version string |
| **dragonbox** | `_ZN3jkj9dragonbox12cache_holder...` | No exact version string |
| **V8 / XFA** | Only stub/detection symbols (`ReportUnsupportedXFA`, `FPDF_GetXFAPacketCount`); no V8 engine symbols | Absent (consistent with `flags: []`) |
| **Skia, libpng, libtiff, HarfBuzz, Brotli, libyuv, Abseil, Highway, simdutf** | No matching strings observed in bounded scan | Not observed (absence not proven for header-only/stripped code) |

### 2.3 Scanner Visibility: Syft / Grype (Inference)

- **Statically linked PDFium libraries (blind spot):** Because FreeType, OpenJPEG, libjpeg-turbo, Chromium zlib (`1.3.2.1-motley`), lcms2, ICU 78, and AGG are statically linked into `libpdfium.so` with no Alpine APK DB entries, no dynamic SONAMEs, and no entries in `auditwheel.cdx.json`, Syft and Grype **cannot reliably inventory or CVE-match** them from an image filesystem scan. Upstream PDFium build `159.0.8149.0` security tracking must be treated as an explicit manual/release-pin governance responsibility.
- **Vendored `pypdfium2.libs/*.so` (scanner-dependent):** `auditwheel 6.8.2` embedded `pypdfium2-5.15.2.dist-info/sboms/auditwheel.cdx.json` naming `pkg:apk/alpine/libgcc@14.2.0-r6` and `pkg:apk/alpine/libstdc%2B%2B@14.2.0-r6`. If a Syft/Grype version ingests PEP 770 / `dist-info/sboms/*.cdx.json`, it will surface those Alpine `14.2.0-r6` components; if it does not, a filesystem scan will only see `pypdfium2 5.15.2` + Alpine's `/lib/apk/db/installed` (`15.2.0-r5`) and **silently miss** the vendored GCC `14.2.0-r6` binaries. Exact scanner behavior on this wheel is **untested** under E1a data-only scope.

---

## 3. Licensing, Notice & Commercial-Use Obligations (U39)

### 3.1 All 17 Alpine v3.24 Packages (Observed evidence)

Source: `work/e1a-extract/apk-details.json` and [manifest-verified.json](manifest-verified.json). In every package below, `APKINDEX` `L:` and `.PKGINFO` `license` are identical.

**Core vs Prunable classification (Inference from `python3` ELF dependency map):** `python3 3.14.10-r2` declares `so:*` dependencies on all 16 other packages via its `lib-dynload/*.so` C extensions. A standard `apk add python3` installs all 17 packages; "Prunable" below means the library is linked **only** by an optional `lib-dynload/*.so` extension not required for offline `pypdfium2` PDF text extraction (pruning would require either custom post-install removal of the unused `.so` + library or a custom build, and is not supported by unmodified `apk` dependency resolution).

| Package | Version | Origin | Role (Core vs Prunable) | `APKINDEX` `L:` & `.PKGINFO` License | License Files in `.apk` | Key Notice / Copyleft Observations |
| --- | --- | --- | --- | --- | --- | --- |
| `musl` | `1.2.6-r3` | `musl` | **Core** (libc for all ELFs) | `MIT` | **None** | Permissive; notice text absent from `.apk`. |
| `python3` | `3.14.10-r2` | `python3` | **Core** (runtime) | `PSF-2.0` | `usr/lib/python3.14/LICENSE.txt` (13,804 B) | Only `.apk` with a license file. `LICENSE.txt` covers PSF history/license only; carried-over CPython 3.14 bundled `mimalloc` and `HACL*` (`_blake2`/`_hmac`/`_md5`/`_sha1`/`_sha2`/`_sha3` present in `lib-dynload`) attribution texts are **not** included in `LICENSE.txt`. |
| `libffi` | `3.8.2-r0` | `libffi` | **Core** (`_ctypes` for `pypdfium2`) | `MIT` | **None** | Permissive; notice text absent from `.apk`. |
| `zlib` | `1.4-r0` | `zlib` | **Core** (`zlib`, `binascii`) | `Zlib` | **None** | Permissive; notice text absent from `.apk`. |
| `mpdecimal` | `4.0.1-r0` | `mpdecimal` | **Prunable** (`_decimal` only; pulls `libgcc`/`libstdc++`) | `BSD-2-Clause` | **None** | Permissive; notice text absent from `.apk`. |
| `libgcc` | `15.2.0-r5` | `gcc` | **Prunable** (via `mpdecimal`; not used by wheel) | `GPL-2.0-or-later AND LGPL-2.1-or-later` | **None** | **Copyleft.** GCC Runtime Library Exception 3.1 text is **absent** from `.apk`; Alpine metadata also lags upstream GCC 15 (`GPL-3.0-or-later WITH GCC-exception-3.1`). |
| `libstdc++` | `15.2.0-r5` | `gcc` | **Prunable** (via `mpdecimal`; not used by wheel) | `GPL-2.0-or-later AND LGPL-2.1-or-later` | **None** | **Copyleft.** GCC Runtime Library Exception 3.1 text is **absent** from `.apk`; same Alpine metadata lag as `libgcc`. |
| `readline` | `8.3.3-r1` | `readline` | **Prunable** (`readline.cpython-314-*.so` only) | `GPL-3.0-or-later` | **None** | **Strong copyleft (GPLv3+).** No GPLv3 license text inside `.apk`. |
| `xz-libs` | `5.8.5-r0` | `xz` | **Prunable** (`_lzma` only) | `GPL-2.0-or-later AND 0BSD AND Public-Domain AND LGPL-2.1-or-later` | **None** | **Mixed copyleft/permissive** (`liblzma` core is 0BSD/PD, package tag carries GPL/LGPL components). No license text inside `.apk`. |
| `libcrypto3` | `3.5.10-r0` | `openssl` | **Prunable** (`_hashlib`, `_ssl`) | `Apache-2.0` | **None** | Permissive; Apache-2.0 text/NOTICE absent from `.apk`. |
| `libssl3` | `3.5.10-r0` | `openssl` | **Prunable** (`_ssl` only) | `Apache-2.0` | **None** | Permissive; Apache-2.0 text/NOTICE absent from `.apk`. |
| `libexpat` | `2.11.0-r0` | `expat` | **Prunable** (`pyexpat` only) | `MIT` | **None** | Permissive; notice absent from `.apk`. *(Also carries 3 unfixed High CVEs in `2.11.0` per `blocking-cves.json`.)* |
| `sqlite-libs` | `3.53.4-r0` | `sqlite` | **Prunable** (`_sqlite3` only) | `blessing` | **None** | Public-domain dedication / blessing; no text in `.apk`. |
| `libbz2` | `1.0.8-r6` | `bzip2` | **Prunable** (`_bz2` only) | `bzip2-1.0.6` | **None** | Permissive; notice text absent from `.apk`. |
| `libncursesw` | `6.6_p20260516-r0` | `ncurses` | **Prunable** (`_curses`, `readline`) | `X11` | **None** | Permissive; notice text absent from `.apk`. |
| `libpanelw` | `6.6_p20260516-r0` | `ncurses` | **Prunable** (`_curses_panel` only) | `X11` | **None** | Permissive; notice text absent from `.apk`. |
| `ncurses-terminfo-base` | `6.6_p20260516-r0` | `ncurses` | **Prunable** (`libncursesw`/`libpanelw` data) | `X11` | **None** | Permissive; notice text absent from `.apk`. |

### 3.2 `pypdfium2` Musllinux Wheel Licensing & Copyleft Analysis (Observed evidence + Open obligations)

- **Permissive core & PDFium stack (Observed evidence):** `pypdfium2` (`Apache-2.0 OR BSD-3-Clause`), PDFium (`BSD-3-Clause`), and all statically linked PDFium dependencies (`FreeType`, `OpenJPEG`, `libjpeg-turbo`, `zlib`, `lcms2`, `ICU`, `AGG 2.3`, `fast_float`, `dragonbox`) are under permissive / commercial-use-compatible open-source licenses with license texts bundled in `pypdfium2-5.15.2.dist-info/licenses/`.
- **Auditwheel-vendored `libgcc_s-0cd532bd.so.1` & `libstdc++-5d72f927.so.6.0.33` (Observed evidence):**
  - Unlike the Alpine `.apk`s, the wheel **does** include `pypdfium2-5.15.2.dist-info/licenses/BUILD_LICENSES/cibw_musl/libgcc_and_libstdc++.txt` (35,867 B), containing the **full text of GCC Runtime Library Exception Version 3.1 (31 March 2009)** (lines 1–75) and **GNU General Public License Version 3 (29 June 2007)** (lines 76–696).
  - Under GCC Runtime Library Exception 3.1, dynamically linking `libpdfium.so` against `libgcc_s` and `libstdc++` (when built with an Eligible Compilation Process) does **not** force `libpdfium.so` or Sebaverse Python code under GPLv3.
  - However, **redistribution of the `libgcc_s-0cd532bd.so.1` and `libstdc++-5d72f927.so.6.0.33` binaries themselves** (e.g., inside an externally distributed container image) remains subject to GPLv3 §6 corresponding-source / written-offer obligations for Alpine GCC `14.2.0-r6`.

### 3.3 Commercial-Use & U39 Compliance Summary

- **U39 No-Spend / Open-Source Rule (Observed evidence):** **PASS.** Every one of the 17 Alpine packages and the `pypdfium2` musllinux wheel is open-source with reviewed commercial-use-compatible licensing; zero paid licenses, proprietary scanners, or vendor spend are introduced.
- **Internal-only SaaS deployment (Inference / Open legal confirmation):** Running these containers strictly internally as a SaaS backend (never distributing container images or binaries to customers) does **not** trigger GPLv2/GPLv3/LGPLv2.1 corresponding-source distribution obligations, and no AGPL component is present.
- **Open legal/notice obligations (if images/artifacts are ever distributed externally, or for internal compliance hygiene):**
  1. **Alpine notice assembly:** 16 of 17 Alpine `.apk`s contain zero license files; external distribution requires shipping license/notice texts for `Apache-2.0` (`libcrypto3`/`libssl3`), `MIT` (`musl`, `libexpat`, `libffi`), `BSD-2-Clause` (`mpdecimal`), `X11` (`ncurses` family), `bzip2-1.0.6` (`libbz2`), `Zlib` (`zlib`), and CPython's carried-over `mimalloc`/`HACL*` attributions (`python3`).
  2. **Copyleft source/offer obligations on external distribution:** Applies to `readline 8.3.3-r1` (`GPL-3.0-or-later`), Alpine `libgcc`/`libstdc++ 15.2.0-r5`, the wheel's vendored `libgcc_s`/`libstdc++ 14.2.0-r6`, and GPL/LGPL portions of `xz-libs 5.8.5-r0` — unless `readline`/`xz-libs`/etc. are pruned and `libgcc`/`libstdc++` source provenance is archived.
  3. **GCC 14.2.0-r6 wheel remediation:** Independent of licensing, the vendored GCC `14.2.0-r6` runtime libraries inside `pypdfium2-5.15.2-py3-none-musllinux_1_2_x86_64.whl` create an unpatchable OS-bypass path for `CVE-2026-95619` and `CVE-2026-102010` that must be resolved before any G1–G3 promotion or production authorization.
