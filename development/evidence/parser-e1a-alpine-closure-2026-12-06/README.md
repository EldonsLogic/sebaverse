# Parser E1a: Data-Only Alpine v3.24 Closure & Musllinux Wheel Inspection (AUTH-041, 6 December 2026)

**Verdict on E1b:** **E1b is NOT justified on `pypdfium2-5.15.2-py3-none-musllinux_1_2_x86_64.whl` as-is.** Hold E1b pending a founder decision. Although E1a confirmed that an owned minimal 4-package Alpine filesystem (`musl`, `python3`, `libffi`, `zlib`) can cleanly omit `libexpat` (and GPL-3 `readline`) with zero unmet `DT_NEEDED` dependencies and zero control scripts, data-only inspection of the musllinux wheel uncovered a decisive wheel-level blocker: `auditwheel 6.8.2` bundled **Alpine GCC `14.2.0-r6` `libstdc++-5d72f927.so.6.0.33`** and **`libgcc_s-0cd532bd.so.1`** inside `pypdfium2.libs/` (explicitly declared in `pypdfium2-5.15.2.dist-info/sboms/auditwheel.cdx.json`) with `DT_RPATH=$ORIGIN/../pypdfium2.libs`. Alpine v3.24 package updates cannot patch this vendored C++ runtime, so GCC 14 `libstdc++` CVEs (`CVE-2026-95619`, `CVE-2026-102010`) remain directly in the wheel's loaded native surface.

**Risk & budget line (QUALITY-BAR §2):** Threat: supply-chain tampering, unpatched vendored C++ runtime CVEs, unreviewed copyleft/commercial-use obligations, or unsafe filesystem pruning; harmed party at current synthetic stage: development/CI integrity and future learner-upload isolation; budget: Alpine E1a data-only inspection within one engineering day (zero installs, imports, executions, image builds, or CI runs).

## 1. Execution & Verification Summary

1. **Pre-download commitment (`7a88b3a`):** Before downloading any `.apk` or `.whl`, `APKINDEX.tar.gz` (`v3.24.4-272-g271f7eddc5f`, 528,786 B, SHA-256 `dc4a930053c4181b5294f0edf94384a759468f0d3afd634adf59f3bfc3b57c61`) was RSA-SHA1 verified (`Verified OK`) against pinned `infra/local/scanner-alpine/alpine-6165ee59.rsa.pub` (SHA-256 `207e4696...f733f`), and PyPI JSON metadata for `pypdfium2 5.15.2` was fetched. [manifest-pre-download.json](manifest-pre-download.json) and [verification-plan.md](verification-plan.md) were committed at `7a88b3a` before any archive download.
2. **Data-only download & cryptographic verification (18/18 passed):** All 17 Alpine `v3.24/main/x86_64` `.apk` packages (13,873,904 B total) passed exact byte size, 3-stream gzip layout, RSA-SHA1 signature on `control.tar.gz`, `APKINDEX` `C:` SHA-1 match, `.PKGINFO` field match, `datahash` SHA-256 match on `data.tar.gz`, and safe-path checks. `pypdfium2-5.15.2-py3-none-musllinux_1_2_x86_64.whl` (5,193,509 B, SHA-256 `ef452a7178744196d4ff97029f46b56a13817346fc7ee0473c75643512276b3a`) passed exact size, SHA-256, safe ZIP path checks, and all 92/92 non-`RECORD` member SHA-256 checks. Recorded in [manifest-verified.json](manifest-verified.json).
3. **Concurrent disjoint inspection:**
   - **Track A (`Alpine Closure & Pruning Analyst`):** [alpine-closure-and-pruning.md](alpine-closure-and-pruning.md) and [proposed-minimal-files.json](proposed-minimal-files.json).
   - **Track B (`Wheel, PDFium & Licensing Analyst`):** [wheel-and-licensing.md](wheel-and-licensing.md).
   - **Independent Review:** [independent-review.md](independent-review.md) — verdict **`ACCEPT WITH CORRECTIONS`** (2 minor corrections: populated `whole_file_sha256` in `proposed-minimal-files.json` and recorded this verdict line; both applied).
4. **Prohibitions respected:** Zero package installs, zero wheel imports, zero binary or maintainer-script executions, zero image builds/loads, zero CI runs, zero changes to `approved-assets.json`, pins, or thresholds, zero paid services, zero real uploads.

## 2. Alpine Closure & `libexpat` / Extension Pruning Assessment

Full details: [alpine-closure-and-pruning.md](alpine-closure-and-pruning.md) and [proposed-minimal-files.json](proposed-minimal-files.json).

- **17-package closure properties (observed):** 764 files, 17 symlinks, 96 Alpine ELFs, **0 control scripts, 0 triggers, 0 setuid/setgid/special mode bits**. `mpdecimal 4.0.1-r0` pulled Alpine `libgcc 15.2.0-r5` and `libstdc++ 15.2.0-r5` into the unpruned closure.
- **Core Python isolation (observed):** `usr/bin/python3.14`, `usr/lib/libpython3.14.so.1.0`, and `usr/lib/libpython3.so` link **only** `libc.musl-x86_64.so.1` (and `libpython3.14.so.1.0`). Every optional shared library (`libexpat`, `libssl3`, `libcrypto3`, `sqlite-libs`, `readline`, `libncursesw`, `libpanelw`, `libbz2`, `xz-libs`, `mpdecimal`, `libstdc++`, `libgcc`) is linked solely by individual `lib-dynload/*.so` C extensions.
- **Proposed minimal filesystem (`minimal-4pkg`):**
  - **Retained Alpine packages (4):** `musl 1.2.6-r3`, `python3 3.14.10-r2`, `libffi 3.8.2-r0`, `zlib 1.4-r0`.
  - **Omitted Alpine packages (13):** `libexpat`, `libcrypto3`, `libssl3`, `sqlite-libs`, `readline`, `libncursesw`, `libpanelw`, `ncurses-terminfo-base`, `libbz2`, `xz-libs`, `mpdecimal`, `libstdc++`, `libgcc` (removing 4,898,341 `.apk` B / 12,119,331 installed B / 18 ELFs).
  - **Pruned `python3` extensions (11 `lib-dynload/*.so`):** `pyexpat`, `_elementtree` (runtime `PyCapsule_Import` dependency on `pyexpat`), `_ssl`, `_hashlib` (parser uses `hashlib.sha256` and `hmac`, backed by CPython 3.14 standalone HACL* `_sha2`/`_hmac` linking only `libc.musl-x86_64.so.1`; a 5-package fallback retaining `libcrypto3` + `_hashlib` is also documented), `_sqlite3`, `_bz2`, `_lzma`, `_decimal`, `_curses`, `_curses_panel`, `readline`.
  - **Automated ELF link check:** `PASS_ZERO_UNMET_DEPENDENCIES` across all **70 retained ELFs** (67 Alpine + 3 wheel ELFs), **0 unmet `DT_NEEDED`**, **0 unmet `PT_INTERP`**.
- **Compatibility & security limitations (explicit):**
  - Pruning breaks `xml.*`, `plistlib`, `pydoc` (parts), `ssl`, `sqlite3`, `bz2`, `lzma`, C-accelerated `decimal`, `curses`, and `readline`, plus any future code needing OpenSSL-only digests if `_hashlib` is omitted.
  - **Pruning is NOT assumed safe** until verified by authorized runtime tests on the actual worker code and Python 3.14 startup path.
  - **Removing a scanner match does NOT prove security:** omitting `libexpat` removes only that uncalled XML parser surface; `musl`, `python3`, `libffi`, `zlib`, and the wheel's native PDFium + vendored C++ runtime remain the real attack surface for untrusted PDF bytes.
  - Any owned builder must write a truthful `/lib/apk/db/installed` reflecting only the 4 retained packages and exact disk paths (preserving `P:python3` / `V:3.14.10-r2`) plus `/etc/os-release` and `pypdfium2-5.15.2.dist-info` so SBOM/vulnerability scanners see every shipped component accurately without hiding packages.

## 3. Unresolved CVEs & Bundled PDFium Findings

Full details: [wheel-and-licensing.md](wheel-and-licensing.md).

| Finding / Surface | Status after E1a | Impact on E1b / Security Gate |
|---|---|---|
| `libexpat` `CVE-2026-141595`, `141596`, `137992` (3 High, unfixed upstream) | Avoidable in `minimal-4pkg` by omitting `libexpat` + pruning `pyexpat`/`_elementtree` | Eliminates Alpine `libexpat` package from the owned filesystem (requires owned builder + runtime verification later). |
| **Wheel-vendored `libstdc++-5d72f927.so.6.0.33` & `libgcc_s-0cd532bd.so.1` (`Alpine GCC 14.2.0-r6`)** — `CVE-2026-95619`, `CVE-2026-102010` (2 High) | **UNRESOLVED BLOCKER.** Declared in `dist-info/sboms/auditwheel.cdx.json` (`pkg:apk/alpine/libstdc%2B%2B@14.2.0-r6`, `libgcc@14.2.0-r6`) and confirmed by raw ELF strings (`GCC: (Alpine 14.2.0) 14.2.0`). Exports aligned `operator new` (`_ZnwmSt11align_val_t`, `_ZnamSt11align_val_t`). Loaded directly by `libpdfium.so` via `DT_RPATH=$ORIGIN/../pypdfium2.libs`. | **Alpine v3.24 cannot patch this.** In E1b, Grype will either block on `libstdc++@14.2.0-r6` (if it ingests `auditwheel.cdx.json`) or miss it (giving a false-green scan on a known vulnerable vendored library). |
| Bundled PDFium `159.0.8149.0` (`sourcebuild-native`, `flags: []`) | **Heuristic static inventory only** (not an SBOM): Chromium `zlib 1.3.2.1-motley`, `ICU 78`, `FreeType`, `OpenJPEG`, `libjpeg-turbo`, `LittleCMS (lcms2)`, `AGG 2.3`, `fast_float`, `dragonbox`; no V8/XFA or Skia detected. Imports raw `syscall` (153 undef `.dynsym` in `libpdfium.so`, 182 in vendored `libstdc++`). | Syft/Grype cannot reliably detect CVEs in statically linked PDFium sub-libraries; OS-layer scan clearance never certifies PDFium internals. Strict seccomp/namespace confinement remains mandatory. |
| Remaining 4 Alpine packages (`musl 1.2.6-r3`, `python3 3.14.10-r2`, `libffi 3.8.2-r0`, `zlib 1.4-r0`) | CPython 5 prior CVEs fixed on Alpine v3.24 tracker (`3.14.7-r0`/`3.14.8-r0`); `musl`, `libffi`, `zlib` not scanned by Grype in E1a (prohibited). | Unverified by Grype until an authorized scan run; other CVEs could still appear. |

## 4. Commercial-Use & Licensing Obligations (U39)

Full details: [wheel-and-licensing.md](wheel-and-licensing.md).

- **U39 no-spend / open-source compliance:** **PASS** — zero paid licenses, zero vendor spend, no AGPL components; internal-only SaaS execution does not trigger GPL redistribution clauses.
- **Pruning benefit:** `minimal-4pkg` eliminates Alpine `readline` (`GPL-3.0-or-later`), `xz-libs` (mixed GPL/LGPL), and Alpine `libgcc`/`libstdc++`, leaving only permissive Alpine packages (`musl` MIT, `python3` PSF-2.0, `libffi` MIT, `zlib` Zlib).
- **Open notice & redistribution obligations (if images are ever distributed externally):**
  1. 16 of 17 Alpine `.apk`s ship zero license files (only `python3` ships `usr/lib/python3.14/LICENSE.txt`, which omits separate `mimalloc`/`HACL*` attributions). Notices for retained Alpine packages + `mimalloc`/`HACL*` must be assembled from upstream/aports.
  2. The wheel ships 37 license files (`3` in `LICENSES/`, `34` in `BUILD_LICENSES/`), including `BUILD_LICENSES/cibw_musl/libgcc_and_libstdc++.txt` (full GPLv3 + GCC Runtime Library Exception v3.1). External container redistribution would carry GPLv3 corresponding-source obligations for the wheel-vendored `libgcc_s`/`libstdc++` `14.2.0-r6` alongside all 37 wheel notices.

## 5. Required Future KEV-Provenance Control (Mandatory Before Any E1b or CI Scan)

Carried forward from AUTH-039 / P2-3 and required before any future scan gate runs:
1. Fetch and save the exact CISA KEV catalog JSON as a retained CI artifact (never fetch-and-discard in memory).
2. Record `source_url`, `catalogVersion`, `dateReleased`, `count` (integer > 0), and `sha256` of the saved KEV JSON in the scan summary JSON.
3. Enforce fail-closed gate validation: if the KEV JSON artifact is missing, malformed, empty, or fails SHA-256 / metadata verification, the scan gate **must refuse** (`kev_matches: 0` is invalid without verifiable catalog provenance).
4. Implement and unit-test this builder/gate change (software-only, no candidate execution) and obtain independent review before any future CI scan authorization.

## 6. Recommendation & Concrete Next Decision for Founder

**Recommendation:** **Do NOT authorize E1b on `pypdfium2-5.15.2-py3-none-musllinux_1_2_x86_64.whl`.** Choose one of:

1. **Option A (Recommended) — Hold E1b on the musllinux wheel; do software-only work first + evaluate next parser route:**
   - Immediately complete the two zero-authorization software tasks: (i) implement and test the **KEV-provenance capture & fail-closed gate control**, and (ii) implement and test the **production scan-verdict controller** from the A3 mapper and `ScanVerdict.from_run`.
   - For the parser route, decide whether to (a) inspect Candidate B (**Wolfi glibc** + the already-reviewed `manylinux_2_17_x86_64` wheel, which does not auditwheel-bundle `libstdc++.so.6.0.33`, though its statically linked C++ runtime provenance and Wolfi's security feed/expat closure must be verified read-only first), or (b) wait for an upstream `pypdfium2` musllinux wheel rebuilt on a patched GCC toolchain (not GCC 14.2.0-r6).
2. **Option B — Authorize a bounded E1b scan-only experiment anyway (after KEV-provenance control + Alpine 4-package builder prep & review):**
   - Strictly diagnostic (one CI attempt on a new absent ref, build + scan only, no execution) to observe whether Syft/Grype flags `auditwheel.cdx.json` (`libstdc++@14.2.0-r6`) and whether `musl`/`python3`/`libffi`/`zlib` have any other findings — knowing upfront that even a 0-High scan would NOT clear the known vendored GCC `14.2.0-r6` `libstdc++` issue.
3. **Option C — Stop parser image work for now** and keep the parser worker held while proceeding with unaffected F3 software work.
