# Independent Review — AUTH-041 (Alpine E1a Data-Only Closure & Wheel Inspection)

- **Reviewer Role:** Independent Reviewer (read-only audit; disjoint ownership of `independent-review.md` only)
- **Date:** `2026-12-06`
- **Authority / Scope:** `AUTH-041` (Alpine E1a, data-only static inspection; zero installs, imports, binary/script executions, image builds, network, or CI runs)
- **Verdict:** **`ACCEPT WITH CORRECTIONS`** *(2 minor, non-blocking documentation/JSON corrections listed in §6; core technical, cryptographic, pruning, CVE, and licensing conclusions are verified and sound)*

---

## 1. Scope & Compliance Audit (AUTH-041)

- **Pre-download commitment verified (`git log -n 5 --stat`):** Commit `7a88b3a4023ed71d35c64f1b2e43fefa9545807d` (`2026-12-06 16:14:50 +0200`) committed `development/APPROVALS.md`, `manifest-pre-download.json`, and `verification-plan.md` prior to downloading any `.apk` or `.whl` artifacts. All post-download deliverables (`manifest-verified.json`, `alpine-closure-and-pruning.md`, `proposed-minimal-files.json`, `wheel-and-licensing.md`, `README.md`) remain untracked in `git status`.
- **Prohibitions respected:** Zero edits to `infra/scanner/approved-assets.json`, pins, security thresholds, or product source files; zero package installations, wheel imports, candidate binary/script executions, container builds/loads, CI runs, or qualification claims.
- **Independent verification method:** All checks below were executed via `python3 -I` strictly as read-only inspection over local files under `development/evidence/parser-e1a-alpine-closure-2026-12-06/`, `work/e1a-extract/`, and `work/e1a-data/`.

---

## 2. Cryptographic & Numerical Verification

| Check | Claimed Value | Independently Observed Value | Result |
|---|---|---|---|
| Alpine signing key SHA-256 (`infra/local/scanner-alpine/alpine-6165ee59.rsa.pub`) | `207e4696...8df733f` | Exact match | **PASS** |
| All 17 `.apk` files on disk (`work/e1a-data/apks/`) | 17 files, `13,873,904` B, all `whole_file_sha256` match | 17/17 exact size & SHA-256 match (`13,873,904` B) | **PASS** |
| APK 3-stream spot-check (`python3`, `libexpat`, `musl`) | 3 gzip streams, `APKINDEX` `C:` SHA-1 on `control.tar.gz`, `.PKGINFO` `datahash` SHA-256 on `data.tar.gz` | 3/3 exact match on stream count, byte length, `C:` digest, `control_stream_sha1`, and `datahash` | **PASS** |
| Wheel on disk (`pypdfium2-5.15.2-py3-none-musllinux_1_2_x86_64.whl`) | `5,193,509` B, SHA-256 `ef452a71...2276b3a` | Exact match (`5,193,509` B, exact SHA-256) | **PASS** |
| Wheel ZIP & `RECORD` integrity | 93 file members, 92 `RECORD`-verified, 3 ELFs | 93 file members (+20 dir entries = 113 ZIP entries), 92/92 `RECORD` SHA-256 & sizes verified (0 failures), 3 ELFs exact size & SHA-256 match | **PASS** |
| Raw `apk-details.json` totals | 17 pkgs, 764 files, 17 symlinks, 96 ELFs, 0 scripts, 0 triggers, 0 special bits, `36,850,259` installed B | Exact match (`764` files, all mode `0o644` or `0o755`; `17` symlinks; `96` ELFs; `0`/`0`/`0`; `36,850,259` B) | **PASS** |
| `proposed-minimal-files.json` input SHA-256s | 4 input file SHA-256s pinned | 4/4 exact match against local files | **PASS** |

---

## 3. Pruning Analysis Audit (`minimal-4pkg`)

Independently cross-checked `proposed-minimal-files.json` against `work/e1a-extract/apk-details.json` and `work/e1a-extract/wheel-details.json`:

- **Retained Alpine packages (4):** `musl 1.2.6-r3`, `python3 3.14.10-r2` (minus 11 `lib-dynload/*.so` files), `libffi 3.8.2-r0`, `zlib 1.4-r0` (`8,975,563` `.apk` B).
- **Omitted Alpine packages (13):** `4,898,341` `.apk` B, `12,119,331` installed B, `18` ELFs from omitted packages (exact match).
- **Optional secondary pruning candidates:** 14 CPython internal test/fuzz extensions totaling `962,504` B (exact match).
- **Independent `DT_NEEDED` & `PT_INTERP` verification:** Across all **70 retained ELFs** (67 Alpine + 3 wheel) against the 8 provided SONAMEs (`libc.musl-x86_64.so.1`, `libffi.so.8`, `libpython3.14.so.1.0`, `libpython3.so`, `libz.so.1`, `libpdfium.so`, `libstdc++-5d72f927.so.6.0.33`, `libgcc_s-0cd532bd.so.1`):
  - **Unmet `DT_NEEDED`: `0`**
  - **Unmet `PT_INTERP`: `0`**
  - Confirmed `sqlite-libs` (`usr/lib/libsqlite3.so.3.53.4`) is the sole Alpine ELF with a non-empty `RUNPATH` (`['/usr/lib']`).
- **Honesty & security non-claims:** `alpine-closure-and-pruning.md` and `README.md` explicitly document what breaks when each package/extension is omitted (`xml.*`, `plistlib`, `ssl`, `sqlite3`, `bz2`, `lzma`, C-accelerated `_decimal`, `curses`, `readline`, OpenSSL-only `hashlib` APIs), note that `_elementtree` must be pruned alongside `pyexpat` due to `PyCapsule_Import`, explicitly state that pruning is **not** assumed safe until runtime-tested, and explicitly state that removing a scanner match (`libexpat`) does **not** prove security.

---

## 4. Wheel & Vendored GCC `14.2.0-r6` Blocker Audit

Independently verified against `work/e1a-extract/wheel-texts.json`, `work/e1a-extract/wheel-details.json`, and raw ZIP bytes of `work/e1a-data/wheel/pypdfium2-5.15.2-py3-none-musllinux_1_2_x86_64.whl`:

- **`pypdfium2-5.15.2.dist-info/sboms/auditwheel.cdx.json`:** Confirmed CycloneDX 1.4 SBOM generated by `auditwheel 6.8.2` explicitly declaring:
  - `pkg:apk/alpine/libgcc@14.2.0-r6`
  - `pkg:apk/alpine/libstdc%2B%2B@14.2.0-r6`
- **ELF dynamic metadata (`wheel-details.json`):**
  - `pypdfium2_raw/libpdfium.so`: `DT_RPATH=['$ORIGIN/../pypdfium2.libs']`, `DT_NEEDED=['libstdc++-5d72f927.so.6.0.33', 'libgcc_s-0cd532bd.so.1', 'libc.musl-x86_64.so.1']`.
  - `pypdfium2.libs/libstdc++-5d72f927.so.6.0.33`: `DT_RPATH=['$ORIGIN']`, `DT_NEEDED=['libc.musl-x86_64.so.1', 'libgcc_s-0cd532bd.so.1']`.
  - `pypdfium2.libs/libgcc_s-0cd532bd.so.1`: `DT_RPATH=[]`, `DT_NEEDED=['libc.musl-x86_64.so.1']`.
- **Raw ELF byte checks:** Confirmed `GCC: (Alpine 14.2.0) 14.2.0` in both vendored `.so` files, `gcc-14.2.0/libstdc++-v3` build paths in vendored `libstdc++`, and exported aligned `operator new` symbols (`_ZnwmSt11align_val_t`, `_ZnamSt11align_val_t`).
- **Conclusion check:** The conclusion that Alpine v3.24 OS packages (`libgcc 15.2.0-r5`, `libstdc++ 15.2.0-r5`) **cannot** patch the wheel's vendored GCC `14.2.0-r6` libraries — and that `CVE-2026-95619` / `CVE-2026-102010` therefore remain an unresolved wheel-level blocker holding E1b — is **strictly supported** by the evidence.

---

## 5. Licensing (U39) & KEV-Provenance Control Audit

- **Alpine licenses (17 packages):** Independently verified `APKINDEX` `L:` matches `.PKGINFO` `license` for all 17 packages (0 mismatches). Confirmed 16/17 `.apk` packages ship zero license/notice files; only `python3` ships `usr/lib/python3.14/LICENSE.txt` (`13,804` B).
- **Wheel license files:** Independently verified 37 non-directory license files (`3` in `LICENSES/`, `34` in `BUILD_LICENSES/`), including `BUILD_LICENSES/cibw_musl/libgcc_and_libstdc++.txt` (`35,867` B, `696` lines, containing full GCC Runtime Library Exception v3.1 + GPLv3 text).
- **U39 compliance & redistribution honesty:** Accurately distinguishes internal-only SaaS execution (no AGPL, zero spend, no external redistribution triggered) from external image redistribution (which would require assembling notices for 16 Alpine packages + `mimalloc`/`HACL*` attributions and honoring GPLv3 corresponding-source obligations for any redistributed GPL binaries).
- **KEV-provenance control (`README.md` §5):** Accurately carries forward the mandatory pre-scan fail-closed control (save exact CISA KEV JSON artifact, record `source_url`, `catalogVersion`, `dateReleased`, `count > 0`, `sha256`, and refuse gate evaluation if missing/malformed).

---

## 6. Required Corrections (Minor, Non-Blocking)

1. **`proposed-minimal-files.json` — populate `sha256` fields on all 17 Alpine packages:**
   - Currently all 4 entries in `retained_alpine_packages` and all 13 entries in `omitted_alpine_packages` have `"sha256": null`, even though `manifest-verified.json` (pinned in `inputs.manifest_verified`) provides `whole_file_sha256` for every package.
   - **Fix:** Populate `"sha256"` (or rename to `"whole_file_sha256"`) for all 17 packages directly from `manifest-verified.json` so the machine-readable proposal is self-contained.
2. **`README.md` line 14 — fix dangling `(see verdict below)` cross-reference:**
   - Line 14 reads `- **Independent Review:** [independent-review.md](independent-review.md) (see verdict below).`, but `README.md` has no independent-review verdict section below.
   - **Fix:** Either append a concise Independent Review Verdict line to `README.md` (recording `ACCEPT WITH CORRECTIONS` and the resolution of these 2 items) or change `(see verdict below)` to `(see independent-review.md)`.
