# Alpine E1a Verification Plan (AUTH-041, 6 December 2026)

**Risk & budget line (QUALITY-BAR §2):** Threat: supply-chain tampering, unreviewed copyleft/commercial-use obligations, unfixed CVEs, or unsafe filesystem pruning in a future PDF parser worker; harmed party at current synthetic stage: development/CI integrity and future learner-upload isolation; budget: Alpine E1a data-only inspection capped at one engineering day (no CI, no execution).

## 1. Scope and Prohibitions (AUTH-041)

- **Authorized:** Download the exact 17-package Alpine `v3.24/main/x86_64` `python3` closure and `pypdfium2-5.15.2-py3-none-musllinux_1_2_x86_64.whl` **strictly as data** into new empty scratch directories under `work/e1a-data/` (gitignored), using `python3 -I`; verify signatures and cryptographic hashes; inspect archive contents, maintainer scripts/triggers, ELF `NEEDED`/`SONAME`/symbol metadata, bundled components, licensing/notice/source obligations, and whether a minimal parser filesystem can safely omit `libexpat` and relevant Python stdlib extensions.
- **Prohibited:** Installing packages (`apk`, `pip`), importing the candidate wheel, executing candidate binaries or maintainer scripts, building or loading container images, running CI experiments, modifying `infra/scanner/approved-assets.json`, suppressing findings, changing security thresholds/pins/bindings, making qualification claims, using paid services, or using real uploads.
- **No E1b or native probe activation** under this authorization.

## 2. Cryptographic Verification Chain

Every artifact listed in [manifest-pre-download.json](manifest-pre-download.json) is verified before any inspection:

1. **Signing key pin:** `infra/local/scanner-alpine/alpine-6165ee59.rsa.pub` must match SHA-256 `207e4696d3c05f7cb05966aee557307151f1f00217af4143c1bcaf33b8df733f`.
2. **Signed Alpine index:** `APKINDEX.tar.gz` (`v3.24.4-272-g271f7eddc5f`, 528,786 bytes, SHA-256 `dc4a930053c4181b5294f0edf94384a759468f0d3afd634adf59f3bfc3b57c61`) was verified with `openssl dgst -sha1 -verify` against the pinned signing key (`Verified OK`).
3. **Each of the 17 `.apk` files (13,873,904 bytes total):**
   - Exact byte length equals `S` from `APKINDEX`.
   - Exactly 3 concatenated gzip streams: signature tar.gz, control tar.gz, data tar.gz.
   - Stream 1 contains regular file `.SIGN.RSA.alpine-devel@lists.alpinelinux.org-6165ee59.rsa.pub`.
   - `openssl dgst -sha1 -verify` validates that signature over the raw `control.tar.gz` bytes (stream 2).
   - SHA-1 of raw `control.tar.gz` matches `APKINDEX` `C:` (`Q1` + base64(SHA-1)).
   - `.PKGINFO` inside `control.tar.gz` matches `pkgname`, `pkgver`, `arch`, `license`, and `depend` from `APKINDEX`, and its `datahash` equals the SHA-256 of raw `data.tar.gz` (stream 3).
   - All tar members in control and data streams pass safe-path validation (no leading `/`, no `..` traversal, no extraction with permission bits or symlink following).
   - Record post-download whole-file SHA-256 and `datahash` in the verified manifest.
4. **`pypdfium2-5.15.2-py3-none-musllinux_1_2_x86_64.whl`:**
   - Exact byte length equals `5,193,509` from PyPI JSON metadata.
   - Whole-file SHA-256 equals `ef452a7178744196d4ff97029f46b56a13817346fc7ee0473c75643512276b3a`.
   - Safe ZIP member path validation (no absolute paths or `..`).
   - Verify every non-`RECORD` member's size and SHA-256 against `*.dist-info/RECORD`.

## 3. Inspection Tracks (Concurrent, Disjoint Ownership)

After downloading and verifying all 18 files into `work/e1a-data/` and writing bounded, structured static-inspection JSON extracts into `work/e1a-extract/`, two independent read-only analyst subagents inspect disjoint deliverables:

- **Track A (Alpine closure, ELF dependencies & pruning safety):**
  - Inspect all 17 `.apk` archives: control scripts/triggers (record every script/trigger verbatim; never execute), file lists, symlinks, setuid/setgid/special files, ELF `DT_NEEDED`/`DT_SONAME`/`RUNPATH`/`RPATH` and imported symbols.
  - Cross-check Python stdlib modules imported by `workers/parser/` (specifically the PDF parser worker modules) and by `pypdfium2` Python wrapper code.
  - Assess whether a minimal parser filesystem can safely omit `libexpat` (and `pyexpat`/XML stdlib modules) and other optional Python C extensions (`_ssl`, `_hashlib`, `_sqlite3`, `_bz2`, `_lzma`, `_decimal`, `_curses`, `_curses_panel`, `readline`, etc.), producing an explicit proposed file list, transitive library dependency table, and compatibility/safety limitations. Never assume pruning is safe or that removing a scanner match proves security.
  - Output: `development/evidence/parser-e1a-alpine-closure-2026-12-06/alpine-closure-and-pruning.md`.

- **Track B (Musllinux wheel, bundled PDFium, licensing & commercial-use obligations):**
  - Inspect `pypdfium2-5.15.2-py3-none-musllinux_1_2_x86_64.whl` strictly as ZIP data: all members, `METADATA`, `WHEEL`, `RECORD`, Python source files (imports and native library loading), ELF `DT_NEEDED`/`DT_SONAME`/symbol versions of `libpdfium.so` (and any other `.so`), bundled PDFium / third-party library strings/licenses (`LICENSES/`, `BUILD_LICENSES/`, `version.json`).
  - Enumerate licensing, notice, and source-offer obligations across all 17 Alpine `.apk` packages (checking actual license files / `APKINDEX` `L:` / GCC runtime exception evidence for `libgcc` and `libstdc++`, `readline` `GPL-3.0-or-later`, `xz-libs` mixed license, `openssl` Apache-2.0, `python3` PSF-2.0, `musl`/`libexpat`/`libffi` MIT, `sqlite-libs` blessing, `ncurses` X11, `mpdecimal` BSD-2-Clause, `libbz2`, `zlib`) and all wheel bundled components, under U39 (open-source with reviewed commercial-use rights, zero spend).
  - Output: `development/evidence/parser-e1a-alpine-closure-2026-12-06/wheel-and-licensing.md`.

- **Independent Review:**
  - A separate independent reviewer subagent audits the verified manifest, both track reports, the main E1b recommendation report (`README.md`), unresolved CVEs, bundled PDFium findings, commercial-use obligations, and the required future KEV-provenance control against the raw verified extracts.
  - Output: `development/evidence/parser-e1a-alpine-closure-2026-12-06/independent-review.md`.

## 4. Stop Conditions

Stop immediately and report the specific gap if:
- Any signature, `APKINDEX` `C:` digest, `.PKGINFO` `datahash`, or PyPI SHA-256 fails verification.
- The musllinux wheel requires a native library (`DT_NEEDED`) that Alpine `v3.24/main` cannot supply cleanly.
- Any required package or bundled component has an unreviewable or incompatible commercial-use license (U39).
- Any required package depends on maintainer script execution that cannot be safely omitted or replicated deterministically.
