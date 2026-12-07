# S2 bound-launcher diagnostic — preparation (AUTH-051, 7 December 2026)

Status (updated after the run): **executed once under AUTH-052** as run 47855400655; result in `../scanner-s2-run-47855400655/README.md`. The text below describes the prepared state.

Original status: **prepared, not executed.** The reserved trigger ref has never been pushed. No scanner container, image load or
real-mode probe has run. Nothing here qualifies the scanner, admits a registry row or changes `approved-assets.json`.
Activation needs a separate founder decision.

## 1. What the run would prove
One CI job in which:
- the real candidate ClamAV container, started by the bound launcher, scans synthetic fixtures with authored test
  signatures;
- `ScannerController.attest_scan_run` signs a v3 result envelope with a key generated in that process;
- the production bridge (`SyntheticAuthorityBridge.record_clean_scan`) verifies it against an in-process registry row,
  spends the invocation durably on a real PostgreSQL database, and the `ReleaseGate` records the clean scan and releases
  the parser stage.

Seventeen cases, with fixed expected outcomes (`EXPECTED_OUTCOMES` in the probe):

| Group | Cases | Expected |
|---|---|---|
| Clean | accepted; parser-stage release | accepted, 1 spend row, gate records clean; released |
| Replay | same bridge; new bridge and gate (restart); fresh invocation for the same dispatch | refused (`invalid_argument`), still 1 row, new gate records nothing |
| Tampered | payload field changed; signature changed; then the original | refused, 0 rows; original accepted |
| Wrong key | key not in the keyring; key of another key environment | refused, 0 rows |
| Non-clean | authored marker found | controller signs nothing (`verdict_rejected:infected`); an unsigned result is refused; parser stage refused |
| Malformed | empty, no signature, wrong schema, not a dict | refused, 0 rows |

Six real scans (clean, fresh-invocation replay, tamper, wrong key, wrong environment, non-clean). Each scan also scans a
controller-generated canary as a positive control. The parser stage is released by the gate, but **no parser runs**.

## 2. Files
| File | Role |
|---|---|
| `backend/tests/ingestion/scanner_s2_probe.py` | The probe. `--mode simulated` (no container) or `--mode real` (reserved ref, first attempt only). |
| `tools/proofs/scanner_s2.py` | `preflight` and `load-image` (pre-execution checks; start no container); `run-probe` (ephemeral PostgreSQL through the reviewed helpers of `tools/run_postgres_smoke.py`, then migrations and the real-mode probe; teardown always attempted). |
| `tools/run_postgres_smoke.py` | **Unchanged.** Its digest is bound by `infra/security-reviewed-findings.json`. A first draft edited it, and the skeleton pre-use policy refused (`changed since inventory`), so the edit was reverted. `run-probe` imports its helpers instead. That new runner sequence is outside the AUTH-011 scoped review binding and was covered by the S2 review only. |
| `tools/proofs/scanner_a3.py` | `BoundScanLauncher(receipt_authority=)`: receipts may be labelled `AUTH-051`; default `AUTH-042` unchanged. |
| `.github/workflows/scanner-s2-run.yml` | The held workflow. |
| `tools/tests/test_scanner_s2.py`, `backend/tests/ingestion/test_scanner_s2_probe.py` | Simulated-container and guard tests. |
| `backend/tests/test_postgres_integration.py` | Runs the probe's simulated mode on the skeleton's real PostgreSQL (ordinary CI). |

## 3. Image identity
There is no preserved copy of the A2-scanned image. The A2 artifact kept only receipts, and rebuilds are not
byte-reproducible (`scanner-a3-run-47572788335.md`). The run therefore uses:
1. **Recipe:** the reviewed A2 Dockerfile `c91856e1…` and parent digests `0f49f331…` / `3ea06e4c…` / `881fc932…`,
   rebuilt offline from the 24 cryptographically verified Alpine APKs (`--network none`, `--no-scripts`), then statically
   inspected.
2. **Current security evidence:** Syft and Grype on that exact archive, with the KEV-pinned `summarize-scan`. Preflight
   requires `CANDIDATE_ZERO_HIGH_CRITICAL_UNKNOWN_KEV`, a pipeline pass, 0 ignored matches, and a summary less than 2 h old.
   It binds the evidence to the archive: the SBOM's `userInput` must resolve to this archive (Syft image sources carry no
   `path`), its platform must be `linux/amd64`, and its `imageID`/`manifestDigest` and the Grype report's target must
   equal the inspected config and platform-manifest digests (field names checked against real Syft and Grype output in
   committed evidence); the summary must name those two files and match their artifact and
   match counts. It then re-verifies the KEV provenance against the committed pin at that moment.
   **Known limit:** A2 recorded `embedded_inventory_inconclusive: true` (components statically embedded in the binaries
   are not fully inventoried). Preflight copies this flag into `preflight.json`; it does not refuse on it. The zero-severity
   result therefore does not cover embedded components.
3. **Exact archive:** `load-image` re-hashes the archive, `docker load`s exactly it, and never parses the load output.
   Like the reviewed F2 import (`run_postgres_smoke.load_derived_image`), it looks up each digest verified from the archive
   (platform manifest, then index, then config) and accepts one only if `docker image inspect` returns that same digest as
   `.Id` with `linux`/`amd64`. Under the containerd store this is the platform-manifest digest, as in every real F2 import
   in committed evidence (`docker-import.json`). It re-hashes the archive afterwards.
4. **Binaries:** the launcher's `prepare` copies the five binaries out of a created (never started) container and
   requires the A2 digests (`EXPECTED_BINARY_SHA256`).
5. **ID used:** every scan uses that `sha256:` ID (never a tag), re-resolved before each scan.

**What "exact immutable image" means here:** the same reviewed recipe, the same 24 verified APKs and the same five A2
binary digests, scanned fresh in the run. It is **not** the byte-identical image A2 scanned, and its image ID is new and is
fixed only inside the run. A founder who needs an image ID fixed **before** the run would need a separate
build-and-preserve authorization.

## 4. Limits
| Limit | Value |
|---|---|
| Trigger | `push` to `codex/scanner-s2-authorized-20261207` only. No PR, dispatch or schedule trigger. |
| Attempts | One. The first step requires `GITHUB_RUN_ATTEMPT == 1` and that this push **created** the ref (`github.event.created == true`, `forced == false`); the probe re-checks ref and attempt. A GitHub "Re-run", or any later push to the existing ref, is refused and not authorized. The ref is consumed by its first push and must never be deleted and recreated. The commit under test (`GITHUB_SHA`) is written to the step summary, `preflight.json` and `s2-summary.json`. |
| Job timeout | 45 min. Step timeouts: 1–15 min; the probe step is 15 min; inside it migrate has a 120 s and the probe a 600 s process timeout, leaving 180 s for the pre-use check, image load, PostgreSQL readiness and teardown. |
| Per scan | 60 s scan timeout; 64 KiB stdout/stderr cap. `--network none`, `--read-only`, `--cap-drop ALL`, `no-new-privileges`, `--pids-limit 64`, `--memory 512m`, `--cpus 1`, uid 65534, 64 MiB noexec tmpfs; two read-only mounts. |
| Per case | 40 s budget, inside a 45 s grant window. |
| ClamAV | `--max-filesize=1M --max-scansize=1M --max-scantime=5000 --alert-exceeds-max=yes`. |
| PostgreSQL | The skeleton's reviewed ephemeral instance (internal network, loopback relay, 512 MiB, read-only, task-owned teardown). |
| Spend | GitHub-hosted runner on a public repository; no paid service, registry, secret or token. Network use: the existing checksum-pinned downloads (Alpine APKs, Syft/Grype binaries, PyPI locked packages) plus two that are latest by design: the Grype vulnerability database (current evidence) and the Ubuntu `apt-get update` indexes for the reviewed native patch. Artifact: about 20 JSON receipts, 14-day retention. |
| Concurrency | One group, `cancel-in-progress: false`. |

## 5. Stop conditions (each fails the job; later work steps are skipped, but the teardown assertion, receipt discard and upload steps still run under `if: always()`)
1. Wrong ref, a re-run attempt, a push that did not create the ref, a forced push, a non-push event, or containers already present.
2. APK verification, offline build or static inspection fails.
3. The scan summary is not cleared, or KEV evidence is not current. **After 2026-12-11T18:49:17.5459Z the KEV-pinned
   scan refuses. There is no override; a new authorized KEV refresh is needed.**
4. Preflight refuses: recipe, archive, inspection, summary, SBOM, Grype-target or KEV mismatch.
5. The PostgreSQL pre-use policy refuses (skeleton/F2 KEV end 2026-12-14T13:56:00Z).
6. `docker load` fails, no digest verified from the preflighted archive resolves to itself as a `linux/amd64` image, the
   archive changes during the load, or the identity file was not written by `load-image`.
7. Binary digests differ from A2, or the image ID changes between scans.
8. Any case outcome, spend-row count or gate state differs from expectation; fewer or more than 6 launch receipts, or a
   receipt with launcher errors; or any exception in the probe (recorded as `exception:<class>`). In every case, including
   an exception, the probe leak-checks every receipt it wrote and the summary before writing `s2-summary.json`; a file
   with any key encoding is deleted and the summary records only `secret_leak`. If the probe is killed before writing the
   summary, a later `if: always()` step deletes the unchecked receipts before upload.
9. A container or task network remains after teardown (final `docker ps -aq` and labelled `docker network ls` must be
   empty; recorded as JSON in `final-teardown.json`).

## 6. Keys and registry
- Result keys and scan keys come from `secrets.token_bytes(32)` in the probe process and live only in memory. They are
  granted by setting `service.SCAN_RESULT_KEYS` / `SCAN_RESULT_KEY_ENVIRONMENT` (`s2-diagnostic`) for that process. They
  are never printed, logged, written or uploaded, and are checked absent from every receipt (hex, base64 and url-safe
  forms).
- The registry is an in-process `RuntimeAssets` row (`s2-bound-clamav-diagnostic.v1`, scope `authored_fixture_only`) for
  the two fixture hashes. It holds the measured definitions digest, the bound command digest, the image ID and the
  binaries digest, with `positive_control: True`.
- Afterwards the probe resets these to empty values (`RuntimeAssets()`, no keys, no environment), which equal the
  defaults when `SEBAVERSE_SCAN_RESULT_KEYRING` is unset, as in CI. `approved-assets.json`, the keyring file loader and service defaults are
  untouched.

## 7. Evidence kept
`preflight.json`, `image-identity.json`, `final-teardown.json`, `probe/s2-summary.json`, `probe/receipts/*.json` (binary
verification and one receipt per launch), the A2 build/inspection/scan receipts with CVE report and KEV provenance, and
the PostgreSQL teardown report. The SBOM is not uploaded.

## 8. Ordinary preparation CI and review
- **Reviewed commit:** `394e5e6a0af3c11af9546da395c6a92438d1c791` (code; `823d0dba` was reviewed before the round-4 load-image change) on `codex/s2-bound-launcher-prep-2026-12-07`.
- **CI:** first push `2d69a7d5` failed skeleton because it edited the review-bound `tools/run_postgres_smoke.py`
  (`changed since inventory`); reverted in `5e6ed589` (CI 3/3: 47845586762, 47845586696, 47845586664). `1f1f7a83`: foundation
  and dependency success, skeleton cancelled by the next push. CI on `823d0dba`: Foundation 47848349987 success, Dependency readiness 47848349976 success, Local skeleton 47848350066 success (its real-PostgreSQL smoke runs the simulated S2 probe).
- **CI on `394e5e6a`: Foundation 47849857770, Dependency readiness 47849857774, Local skeleton 47849857773, all success (the skeleton's real-PostgreSQL smoke runs the simulated S2 probe).**
- **Local at `394e5e6a`:** tools 713 OK; backend 2027 passed / 57 skipped; `test_scanner_s2.py` 36 OK; S2 probe and launcher-binding pytest 58 passed; doc checks pass.
- **Earlier, local at `823d0dba`:** tools 711 OK; backend 2027 passed / 57 skipped (before the last fix; the last fix touched only
  `scanner_s2.py`, its tests and this README); `test_scanner_s2.py` 34 OK; S2 probe and launcher-binding pytest 58 passed;
  `validate_project`, `check_foundation` and `model_economics` pass. The old `path` check was mutation-tested: it fails 16 tests.
- **Review:** Independent AI review (Claude, fresh read-only agent; AI, not human), three rounds: `5e6ed589` CHANGES REQUIRED (1 blocking: one attempt was per run, not per ref; 6 should-fix; 4 nits); `1f1f7a83` CHANGES REQUIRED (new blocking N1: preflight read an SBOM `path` that real Syft image SBOMs lack, so every real run would have been refused); `823d0dba` **APPROVE WITH NITS**, 0 blocking. Round 4 (`394e5e6a`, after the advisor check found `load-image` relied on unobserved `docker load` output for this archive; it now resolves the archive's digests like the reviewed F2 import, and `GITHUB_SHA` reaches the probe): **APPROVE WITH NITS**, 0 blocking.
- Open nits: `--pull=never` is absent from the reviewed launcher's `docker create`/`run` (a bare `sha256:` ID cannot be pulled, and the ID is re-resolved before every scan); the 180 s step headroom is not a hard bound (PostgreSQL readiness worst case); preflight depends on the live Grype database, so a newly published High/Unknown would spend the single attempt on a correct refusal; `run-probe` does not compare the identity's `archive_sha256` with `preflight.json`; ref deletion-and-recreation is prevented by procedure only.
- **Not proven before activation:** real load and inspect of this archive under containerd (inferred from F2's identical build shape and its `docker-import.json` evidence), the docker CLI under the probe's replaced `PATH`/`HOME`, real clamscan output parsing,
  GitHub's `created`/`forced` push fields, whether today's Grype database still clears the rebuilt image, and real timings.
