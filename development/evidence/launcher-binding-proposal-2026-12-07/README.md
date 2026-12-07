# Scanner launcher binding proposal, attestation-path inventory and KEV trust model (7 December 2026)

Status: **proposal only.** Nothing here authorizes or performs a launcher edit, scanner run, image build/load, download, CI run or pin. `tools/proofs/scanner_a3.py`, scanner execution, E1b and every qualification remain held. Thresholds (`critical=0, high=0, unknown=0, kev=0, ignored=0`), consumed refs, pins and `infra/scanner/approved-assets.json` (empty) are unchanged.

Classification used below: **enforced** (code refuses otherwise, synthetic test exists), **asserted** (a caller/runner supplies it and nothing checks it), **proposed** (not built).

## 1. Production-reachable attestation paths (inspected at `c06d2691`)

| # | Path | What it accepts | Reachable today? | Disposition |
|---|------|-----------------|------------------|-------------|
| A1 | `ScannerController.attest_scan` (`workers/parser/scanner_controller.py`) | a `ScanVerdict` returned by the runner callback, then signs it | No production caller; 30 test call sites | **Removed in this checkpoint** (in DEV-010 file scope; tests migrated to A2, see section 5) |
| A2 | `ScannerController.attest_scan_run` | raw `ScanRunRecord`; controller derives the verdict with `map_scan_run` and signs only a clean, registry/source/rules-bound result | No production caller (controller not wired to broker) | Kept; sole controller signing path |
| A3 | `service._process` → `scanner.scan(data)` → `RuntimeAssets.accepts_verdict` (`backend/modules/ingestion/service.py:274-275`) | any `ScanVerdict` the injected `scanner` object returns | Only if `RUNTIME_ASSETS` has a reviewed scanner row; it is empty, so every upload stays `scanner_unavailable` | **Gap, proposed change P3** |
| A4 | `SyntheticAuthorityBridge.record_clean_scan(verdict)` (`backend/modules/ingestion/authority_bridge.py:376`) | any clean `ScanVerdict` matching the registration and a `RUNTIME_ASSETS` row; builds the `ScanAttestation` itself | Same registry precondition; empty | **Gap, proposed change P3** |
| A5 | `ReleaseGate.record_clean_scan(attestation)` (`workers/parser/release_gate.py:368`) | a `ScanAttestation` (public frozen dataclass) | Called only by A4 and A2 consumers | Relies on its callers |

Finding: `ScanVerdict.from_run` is public and takes a caller-chosen `status`. A3 and A4 therefore accept a runner-asserted clean verdict, exactly the property A1 had; they are closed today only by the empty registry, not by verdict provenance. Removing A1 does not by itself make a controller-derived verdict the only route to `record_clean_scan`.

## 2. KEV trust model

**What the current control proves** (`tools/proofs/kev_provenance.py`, enforced): the saved `kev.json` bytes are the exact bytes the summary was computed from (sha256); the recorded `source_url` is one of two allowlisted strings; `count` equals the entry count; no duplicate CVE ids; `dateReleased` is within the age limit; entry count is at least `min_count` (default 500); the gate recomputes `kev_matches` from the hash-bound Grype report.

**What it does not prove:** origin (the record is unsigned and `source_url` is asserted by whoever wrote it), completeness (a real catalog with entries deleted passes if above the floor), or that the fetcher did not substitute content. `min_count` is a sanity check, not provenance. A fabricated 600-entry catalog with a current date passes.

**Second consumer not covered:** the F2 CI gate (`tools/security/check_reports.py:457-463`, fed by `.github/workflows/skeleton.yml:86`) reads `kev.json` with a 30-day freshness check, count equality and duplicate check, but no sha256 record, no floor and no pin.

**Proposed authorized catalog digest (P2; requires authorization for the fetch; no pin is invented here):**

1. *Acquire.* A separately authorized step (not a scan job, runs no candidate code) fetches both allowlisted URLs over verified TLS, refusing redirects off the allowlist, and records per URL: final URL, HTTP status, `ETag`/`Last-Modified`, fetch time, byte length, sha256, `catalogVersion`, `dateReleased`, `count`. Accept only if both sources yield the same `catalogVersion` and identical `cveID` sets (byte equality preferred); disagreement means no pin.
2. *Review.* A named reviewer compares with the previous pin: `catalogVersion`/`dateReleased` must not go backwards; every removed CVE id is listed and must be explained by a CISA change note or the pin is refused; additions are listed. The review record is committed beside the pin.
3. *Pin.* A reviewed file (proposed path `infra/security/kev-pin.json`) holds `catalogVersion`, `dateReleased`, `count`, `sha256`, both source records, reviewer, review time and `pin_expires_at`. Changes only via reviewed PR.
4. *Enforce.* `require_kev_for_gate` and `verify_kev_provenance` gain a required `pin` argument; the saved bytes must hash to `pin.sha256` and match `catalogVersion`/`count`. Distinct fail-closed reasons: `kev_pin_missing`, `kev_pin_expired`, `kev_bytes_missing`, `kev_digest_mismatch`, `kev_version_mismatch`. `min_count` stays as a secondary sanity check. The F2 `check_reports.py` path uses the same pin.
5. *Refresh.* KEV changes several times a week. The pin expires after a fixed window (proposed equal to the existing `KEV_MAX_AGE_DAYS` = 7 in `postgres_option_c.py`); an expired pin blocks scan gates until a new acquire/review/pin cycle lands. This trades availability for integrity and is the founder's call; the window value is not chosen here.

Residual: a pin attests "this is what two public mirrors served at time T and a reviewer accepted it"; it is still not a CISA signature (CISA publishes none we have verified).

## 3. What the runner still controls, and what the launcher would bind

Current A2 path, per fact:

| Fact | Today | Why before/after hashes are not enough | Proposed launcher binding (P1) |
|------|-------|------------------------------------------|-------------------------------|
| Executable (image, entrypoint, clamscan binary) | **Asserted.** `scanner_a3.py` runs by tag `sebaverse-scanner-a3:candidate`; `verify_binaries` checks file hashes in a separate step, not bound to the run | A tag can be re-pointed between verification and run | Controller resolves the image to an immutable image ID once, runs `verify_binaries` against that ID, builds `docker run` with the ID (tag refs refused), fixed `--entrypoint /usr/bin/clamscan`; image ID and binary digests go into the run record and the verdict's `scan_args_sha256` input |
| Definitions content | **Partly enforced.** Sealed `DefinitionsSnapshot` before/after of a launcher-chosen host directory; exactly one `--database` equal to `scan_path`; files equal to pinned set | Proves the host directory had the pinned bytes before and after, not that clamscan loaded them (wrong mount, swap-and-restore, a second database path) | Controller copies pinned definitions into a fresh controller-owned 0500 directory, measures it, mounts it `:ro` at the fixed `/sigs` with no other writable or definitions-like mount; **plus per-invocation positive control**: the same container run also scans a controller-generated canary matching a signature present only in the pinned set, and must report exactly that signature name, and the `Known viruses` summary must equal the count derived from the pinned set. Missing/mismatched → `definitions_identity_unknown` |
| Definitions `created_at` | **Asserted** by launcher | Age check is only as good as this value | Derived from the pinned definitions record (reviewed), not from the run |
| Input bytes | **Enforced** at controller (source reader hash/size) but the scanned file's hashes are **asserted** by the runner | Runner reports hashes of a file it chose | Controller copies the measured bytes into a fresh private directory, single file with a controller-chosen name, re-hashes, mounts `:ro` at `/in`; `expected_path` is fixed by the controller; the scanned-file line must name exactly that path |
| Invocation | **Enforced:** `invocation_id` echoed, `compare_digest` | — | Container `--name` carries the invocation id; controller removes it and asserts `docker ps -aq` filter is empty after |
| argv | **Asserted** as reported; mapper checks shape and digest | Runner could report argv it did not execute | Controller builds argv itself and passes the same list object it executed to the mapper; runner cannot supply argv |
| stdout/stderr | **Asserted** | — | Captured by the controller from the `docker run` pipes (never a container-written file), bounded; truncation → non-clean |
| Exit status / timeout | **Asserted** | — | From the `subprocess` return code of `docker run`; 125/126/127 (docker/exec failures) → `error`; timeout → `error` plus forced removal |

Assumptions that remain even after P1: the Docker daemon, host kernel and controller process are trusted (the seal secret is in-process); clamscan reports honestly (scanner qualification, R040, is still required); the canary proves the loaded database contained that signature and the count matched, not that every pinned signature loaded correctly; definitions rights are unresolved; no OS-level isolation is qualified (RISK-F3-004).

## 4. Consolidated proposal

| ID | Change | Files | Authority needed |
|----|--------|-------|------------------|
| P1 | Launcher binding (section 3) | `tools/proofs/scanner_a3.py` (held), `workers/parser/scan_result_mapper.py` (canary + known-count inputs), tests `tools/tests/test_scanner_a3.py`, `backend/tests/ingestion/test_scan_result_mapper.py`, `backend/tests/ingestion/test_scanner_controller_mapper.py` | **Founder go-ahead to edit held launcher code.** No execution implied; a run needs a separate activation authorization |
| P2 | KEV catalog pin (section 2) | `tools/proofs/kev_provenance.py`, `tools/proofs/scanner_alpine.py`, `tools/proofs/postgres_option_c.py`, `tools/proofs/parser_debian.py`, `tools/security/check_reports.py`, new `infra/security/kev-pin.json`, tests | Code + synthetic tests: within existing KEV work, but changes the F2 security gate, so **confirm**. The real fetch and first pin: **separate authorization** (network fetch of public data, named reviewer, expiry window) |
| P3 | Close A3/A4: `record_clean_scan` and `service._process` accept only a controller-signed result (verified HMAC envelope / attestation minted by A2), not a raw `ScanVerdict`; restrict `ScanVerdict.from_run` to the mapper | `backend/modules/ingestion/authority_bridge.py`, `service.py`, `workers/parser/scan_verdict.py`, `backend/tests/ingestion/*` | DEV-010 file scope, synthetic only; changes the broker contract, so **confirm** before starting |

Acceptance criteria for P1 (all with fake runners; no real `docker run` in tests):
1. Tag-only or unresolved image refs refused; image ID in the argv equals the one `verify_binaries` checked; binary digest mismatch → no scan.
2. Definitions copied to a controller-owned directory; measurement equals pin before and after; exactly one mount at `/sigs`, `:ro`; exactly one `--database=/sigs`; any extra mount or second database flag → non-clean.
3. Canary missing, wrong signature name or `Known viruses` mismatch → `definitions_identity_unknown`.
4. Input copy hash ≠ source hash, file swapped, or scanned path ≠ controller path → non-clean.
5. argv executed is the argv mapped; runner cannot inject argv, exit code or output.
6. Output truncation, docker 125/126/127, timeout → non-clean, container removed, no leftovers.
7. `attest_scan_run` is the only signing path; thresholds, approved assets and pins unchanged; summary says not qualified.
8. Independent read-only review with attack scripts; `make test-ingestion`, `tools/tests`, `validate_project.py`, `check_foundation.py`, `model_economics.py` pass.

Recommended order: P3 (closes the real bypass, no new authority beyond scope confirmation) → P2 code with synthetic pins → P1 edit → separate decisions for the KEV fetch and any scanner activation.

## 5. Software work done in this checkpoint (synthetic only)

- **Legacy path removed (A1).** `attest_scan`, `ScannerVerdict` and helpers only it used were deleted from `workers/parser/scanner_controller.py`; `REASON_CODES` unchanged. All 30 call sites in `backend/tests/ingestion/test_scanner_controller.py` now drive `attest_scan_run` with real `measure_definitions` snapshots over temp dirs; each former runner-asserted non-clean verdict became a run record the mapper rejects with a specific reason. A regression test asserts no `attest_scan`, the public surface is exactly `{attest_scan_run, is_dispatch_consumed}`, and a patched non-clean or crashing `map_scan_run` is never signed. Worker mutation checks: ignoring the mapper's non-clean result fails 36/80 controller tests; skipping the mapper 42; skipping dispatch burn 53; skipping the token check 3; skipping wall-clock rollback 1. `ScanRunRecord.input_size` is now documented as unused (controller-measured size is authoritative).
- **Advisory-id fix reviewed.** Independent read-only review of the gate's non-CVE handling: **ACCEPT WITH CORRECTIONS**, no blocking finding. Proved: a GHSA primary id with its CVE in `relatedVulnerabilities` still counts as a KEV match; case/Unicode/whitespace/prefix variants and non-str values fail closed with typed errors; no ReDoS. Corrections applied: (1) the mangled-CVE tests now assert `malformed` with `kev_matches=0` (before, deleting the branch left all 17 tests passing; now that mutant fails 7 subtests); (2) any id containing `cve` in any case must fully match `CVE_RE` (`.search`, so `DEBIAN-CVE-…`/`NVD-CVE-…` are rejected, not ignored; `.match` mutant fails 4 subtests); (3) `scanner_alpine.match_id_groups` rejects non-list `relatedVulnerabilities` and entries without a non-empty str `id` instead of dropping them (new test). Not applied (info): `CVE_RE` still accepts leading-zero forms such as `CVE-2026-01234`, which are ignored for matching, not normalised.
- **Second independent review** (separate read-only agent, mutation testing on a scratch copy) of the removal and the three KEV corrections: **ACCEPT WITH CORRECTIONS**, no blocking finding. Proved: no lost invariant among epoch, dispatch burn, deadlines, watermark, signed payload, attestation expiry, signing key, token, `is_clean`, source/rules binding, record type and mapper exceptions; stricter `match_id_groups` and `.search` accept all 1076 matches and 1262 advisory ids in the Grype reports under `development/evidence`; `ScanVerdict.from_run(status='clean')` from any caller is accepted by `service._process` and `record_clean_scan` once the registry has a matching row (confirms section 1, A3/A4). Corrections applied: (1) the controller's scanner-id re-check was untested (deleting it passed all tests) — new test with a mapper returning a clean verdict for another scanner, now caught; misnamed `wrong_scanner_id` case renamed `wrong_target_path`; (2) a `str`-subclass invocation token was no longer pinned — new case, `isinstance` mutant now caught; (3) `workers/parser/scanner-controller-contract.md` amended to the `attest_scan_run`/`ScanRunRecord` API; (4) stale "pending removal" lines in `ACTIVE-HANDOFF.md`/`CURRENT-STATE.md` updated and one test renamed. These last corrections were not re-reviewed. Inferred, not verified: whether any Grype version emits `relatedVulnerabilities: null` (now fails the gate closed). Info: the standalone `summarize-scan` CLI still parses related ids leniently; the parser_debian gate recount catches gaps.
