# AUTH-028 Preparation Finding: Existing Pre-Use Policy Prevents the Proposed `RUN apk` Bootstrap

3 December 2026 · Branch: `antigravity/db-hold-remediation-prep-2026-12-03` · Authority: `U44` / `AUTH-028` (preparation only).

**Explicit policy-block determination:** Existing Sebaverse pre-use policy **prevents** executing `RUN apk ...` inside the currently blocked parent image (`postgres:17.12-alpine3.24`). Per `U44` (*"If the existing pre-use policy prevents the proposed bootstrap, state that explicitly and present a bounded alternative; do not weaken the gate"*), no recipe, digest, security script, or review binding was modified on this branch.

---

## 1. Bootstrap Safety — Why Existing Pre-Use Policy Blocks `RUN apk`

Both documented policy and mechanical build/verification checks explicitly prohibit `RUN`, `ONBUILD`, and any base-image execution prior to pre-use clearance:
- `infra/local/postgres/README.md:7`: *"The Dockerfile deliberately has no RUN instruction. A future controlled build may statically unpack/copy image content without executing the base."*
- `infra/local/postgres/Dockerfile:1`: *"Static test-only derivation. No RUN and no base-image execution during build."*
- `tools/security/build_postgres_candidate.py:58-60, 85, 146-147, 168, 184`: enforces exact 3-line `FROM/COPY/USER` (no `RUN`), forbids `ONBUILD`, enforces `--network none`, and enforces `len(manifest["layers"]) == len(parent_layers) + 1`.
- `tools/security/derived_image_contract.py:57, 76-80` + `tools/security/inspect_postgres_files.py:29-39`: rejects any `RUN`-produced filesystem mutation outside `/usr/local/bin/gosu`.

Executing `RUN apk add ...` inside `postgres:17.12-alpine3.24` (`sha256:005c5c37...` or `sha256:e80acae3...`) executes **both currently blocked components**:
1. `/bin/sh` (`busybox 1.37.0-r31`, blocked by `CVE-2026-140044` High), and
2. `/sbin/apk` (dynamically linked to `libcrypto3`/`libssl3 3.5.9-r0`, blocked by `CVE-2026-120666` Unknown + 4 `AUTH-007` OpenSSL High CVEs).

Additionally, live Alpine `v3.24/main` `APKINDEX` confirms `apk-tools-static 3.0.11-r0` was built on `2026-11-30T12:08:48Z` (`t=1796040528`), **before** `openssl-libs-static 3.5.10-r0` (`t=1796138875`, `2026-12-01T15:27:55Z`), so the earlier `AUTH-014` `apk-tools-static` route also remains blocked.

---

## 2. Verified Exact Package Provenance (Live In-Memory Inspection, `2026-12-03`)

All five Alpine `v3.24/main/x86_64` `.apk` packages were fetched in memory only (no files written/installed) and cryptographically verified via `openssl dgst -sha1 -verify` against Alpine's official RSA key `alpine-devel@lists.alpinelinux.org-6165ee59.rsa.pub` (SHA-256 `207e4696d3c05f7cb05966aee557307151f1f00217af4143c1bcaf33b8df733f`): **`Verified OK` for all 5**.

| Package | Version | License | Bytes | Full `.apk` SHA-256 | Dependencies (`.PKGINFO`) | Control Scripts | Data Entries |
|---|---|---|---|---|---|---|---|
| `busybox` | `1.37.0-r32` | `GPL-2.0-only` | `504768` | `5aa726009dd00e4b0f07cc78b8ed7310c02dd628e2cc093cd8d2af577538b88b` | `so:libc.musl-x86_64.so.1` | `.post-install`, `.post-upgrade`, `.trigger` | `24` |
| `busybox-binsh` | `1.37.0-r32` | `GPL-2.0-only` | `1565` | `d07c503fd58968b3246c37a03084f053e58aaa81e7317a89983e603e93c30b8b` | `busybox=1.37.0-r32` | None | `2` |
| `ssl_client` | `1.37.0-r32` | `GPL-2.0-only` | `4683` | `4e3079af6bfb7ff406283fca446100744543defdbae4baa61b1787028e4d7739` | `musl`, `libcrypto.so.3`, `libssl.so.3` | None | `3` |
| `libcrypto3` | `3.5.10-r0` | `Apache-2.0` | `1981271` | `4d83ddbbfb98473a7a203abcef0388a1ded210d9e08d9605cc3efb1f5904c817` | `so:libc.musl-x86_64.so.1` | None | `18` |
| `libssl3` | `3.5.10-r0` | `Apache-2.0` | `383411` | `f854b75592662f5cf4057386deda2af70b88cf24c688ab516c45bb08039534a4` | `libcrypto3=3.5.10-r0`, `musl`, `libcrypto.so.3` | None | `3` |

- **Dependency closure:** Strictly closed on these 5 packages plus already-installed `musl` (zero additional packages pulled in).
- **Scripts/triggers:** Only `busybox-1.37.0-r32.apk` carries control scripts (`.post-install`, `.post-upgrade`, `.trigger`), which run `/bin/busybox --install -s`, symlink pruning via `find`/`awk`/`sed`/`xargs`/`rm`, and `addgroup`/`adduser klogd`. The other 4 packages have zero control scripts or triggers.

---

## 3. Network Restrictions

Docker's default build network does **not** enforce repository-only access. If any local-APK build approach is authorized later (Option A or Option C below), the runner host must download and RSA/SHA-256-verify the 5 exact pinned `.apk` files **before** invoking Docker, and `docker build` must stay strictly **`--network none`** (zero build-time network access).

---

## 4. Policy Preservation & Exact Review Bindings That Break

- **`standard` scope (`tools/security/check_reports.py`):** Remains strictly unchanged.
- **`AUTH-007` (`infra/synthetic-openssl-review.json`, expires `2026-12-18T11:39:06Z`):** Cannot be retired before fresh post-remediation scan evidence proves `3.5.9-r0` advisories are absent, and must not be re-dated or extended.
- **`AUTH-022` (`check_reports.py:581-588`):** `SYNTHETIC_CI_UNREACHED_IMAGE_PACKAGES` (`libcrypto3`, `libssl3`, `libxml2`) currently requires `exception_summary is not None` (`line 587`), which is hard-coupled to `AUTH-007` (`OPENSSL_PARENT = sha256:005c5c37...` at `line 283`).
- **Exact bindings that break on any parent-digest, Dockerfile, or `tools/security/*.py` edit (none modified here):**
  1. `infra/images.lock.json` (`reference`, `index_digest`, `platforms[0].digest`)
  2. `infra/local/postgres/Dockerfile` (`FROM` digest / recipe lines)
  3. `infra/local/postgres/proposal.json` (`parent_platform_manifest`, `recipe_sha256`)
  4. `infra/local/postgres/runtime-source.json` (`parent_platform_manifest`, `recipe_sha256`)
  5. `infra/synthetic-openssl-review.json` (`source_inputs` SHA-256 map across 27 files including `images.lock.json`, `skeleton.yml`, all 5 `infra/local/postgres/*`, and all 14 `tools/security/*.py` files, plus `findings` pinned to `3.5.9-r0`)
  6. `tools/security/check_reports.py` (`OPENSSL_PARENT` at line 283; `exception_summary is not None` coupling at line 587)
  7. `tools/security/build_postgres_candidate.py` (exact 3-line `FROM/COPY/USER` at lines 59–60; `+ 1` / `[:-1]` layer check at lines 146–147)
  8. `tools/security/derived_image_contract.py` & `tools/security/inspect_postgres_files.py` (replays exact `gosu`-only delta)
  9. `infra/security-reviewed-findings.json` (`scope_inputs` binds only the 6 `SCOPED_WORKLOAD_FILES` and is unaffected by `tools/security/*` edits, though per-finding `(report, id, package, version)` entries stop matching upgraded package versions).

---

## 5. Bounded Alternatives (Awaiting Explicit Founder Choice)

1. **Option A — Zero-execution static OCI overlay (owned Python stdlib tool, NO `RUN`, NO `apk-tools-static`, `--network none`):**
   - Host Python 3.12 + patched Ubuntu OpenSSL downloads & RSA/SHA-256-verifies the 5 exact `.apk` files above, verifies exact file lists/dependency closure, and statically assembles a single overlay (updating only the 50 verified tar entries + exact `/lib/apk/db/installed` entries + `/usr/local/bin/gosu` stub) via `docker build --network none` with **zero `RUN` instructions**.
   - **Tradeoff:** Fully preserves the zero-`RUN` pre-use policy and unblocks CI immediately, but requires authoring & independently testing deterministic `/lib/apk/db/installed` overlay logic (previously declined on 20 November under `AUTH-014`).
2. **Option B — Wait for Docker Official Images' next post-`2026-12-01` rebuild of `postgres:17.12-alpine3.24` (recommended conservative default):**
   - Preserves the exact 3-line `--network none` static `Dockerfile` (`FROM`/`COPY gosu-disabled.sh`/`USER postgres`) with zero `RUN`, zero custom overlay logic, and zero pre-use exception.
   - **Tradeoff:** Upstream rebuild ETA is uncontrolled (last build `2026-11-18`); `Local skeleton phase checks`, held PRs #20–23, and `RISK-F3-005` PG acceptance remain blocked in the meantime, and `AUTH-007` expires `2026-12-18`.
3. **Option C — Explicit founder bootstrap waiver for one offline (`--network none`) `RUN /sbin/apk add --no-network --no-scripts` layer in disposable synthetic-CI:**
   - Host downloads & RSA/SHA-256-verifies the 5 `.apk` files first, passes them into `docker build --network none`, runs `/sbin/apk add --no-network --no-scripts` (suppressing `busybox` `.post-upgrade`/`.trigger` scripts), removes the `.apk` files, stubs `gosu`, and scans the resulting OCI archive end-to-end.
   - **Tradeoff:** Uses Alpine's native `apk` DB updater with zero build-time network access, **but explicitly requires a founder waiver of the zero-`RUN` pre-use rule** because blocked `busybox 1.37.0-r31` and `libcrypto3`/`libssl3 3.5.9-r0` execute during build.
