# S2 bound-launcher diagnostic — preparation (AUTH-051, 7 December 2026)

Status: **prepared, not executed.** The reserved trigger ref has never been pushed. No scanner container, image load or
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
   It then re-verifies the KEV provenance against the committed pin at that moment.
3. **Exact archive:** `load-image` re-hashes the archive, `docker load`s exactly it, and accepts the image ID only if it
   equals that archive's index, platform-manifest or config digest.
4. **Binaries:** the launcher's `prepare` copies the five binaries out of a created (never started) container and
   requires the A2 digests (`EXPECTED_BINARY_SHA256`).
5. **ID used:** every scan uses that `sha256:` ID (never a tag), re-resolved before each scan.

A founder who needs an image ID fixed **before** the run would need a separate build-and-preserve authorization.

## 4. Limits
| Limit | Value |
|---|---|
| Trigger | `push` to `codex/scanner-s2-authorized-20261207` only. No PR, dispatch or schedule trigger. |
| Attempts | One. The first step requires `GITHUB_RUN_ATTEMPT == 1`, and the probe re-checks ref and attempt. A GitHub "Re-run" is a second attempt, is refused, and is not authorized. |
| Job timeout | 45 min. Step timeouts: 2–15 min; the probe step is 15 min, with a 900 s process timeout. |
| Per scan | 60 s scan timeout; 64 KiB stdout/stderr cap. `--network none`, `--read-only`, `--cap-drop ALL`, `no-new-privileges`, `--pids-limit 64`, `--memory 512m`, `--cpus 1`, uid 65534, 64 MiB noexec tmpfs; two read-only mounts. |
| Per case | 40 s budget, inside a 45 s grant window. |
| ClamAV | `--max-filesize=1M --max-scansize=1M --max-scantime=5000 --alert-exceeds-max=yes`. |
| PostgreSQL | The skeleton's reviewed ephemeral instance (internal network, loopback relay, 512 MiB, read-only, task-owned teardown). |
| Spend | GitHub-hosted runner on a public repository; no paid service, registry, secret or token. The only network use is the existing pinned downloads (Alpine APKs, Syft/Grype, Grype DB, Ubuntu packages, PyPI locked packages). Artifact: about 20 JSON receipts, 14-day retention. |
| Concurrency | One group, `cancel-in-progress: false`. |

## 5. Stop conditions (each fails the job; nothing after it runs)
1. Wrong ref, a re-run attempt, a non-push event, or containers already present.
2. APK verification, offline build or static inspection fails.
3. The scan summary is not cleared, or KEV evidence is not current. **After 2026-12-11T18:49:17.5459Z the KEV-pinned
   scan refuses. There is no override; a new authorized KEV refresh is needed.**
4. Preflight refuses: recipe, archive, inspection, summary, SBOM or KEV mismatch.
5. The PostgreSQL pre-use policy refuses (skeleton/F2 KEV end 2026-12-14T13:56:00Z).
6. `docker load` output, or an image ID, that does not belong to the preflighted archive.
7. Binary digests differ from A2, or the image ID changes between scans.
8. Any case outcome, spend-row count or gate state differs from expectation, or any key encoding is found in a receipt
   or the summary. Such a file is deleted and the summary records only `secret_leak`.
9. A container remains after teardown (final `docker ps -aq` must be empty).

## 6. Keys and registry
- Result keys and scan keys come from `secrets.token_bytes(32)` in the probe process and live only in memory. They are
  granted by setting `service.SCAN_RESULT_KEYS` / `SCAN_RESULT_KEY_ENVIRONMENT` (`s2-diagnostic`) for that process. They
  are never printed, logged, written or uploaded, and are checked absent from every receipt (hex, base64 and url-safe
  forms).
- The registry is an in-process `RuntimeAssets` row (`s2-bound-clamav-diagnostic.v1`, scope `authored_fixture_only`) for
  the two fixture hashes. It holds the measured definitions digest, the bound command digest, the image ID and the
  binaries digest, with `positive_control: True`.
- The module defaults are restored afterwards. `approved-assets.json`, the keyring file loader and service defaults are
  untouched.

## 7. Evidence kept
`preflight.json`, `image-identity.json`, `final-teardown.json`, `probe/s2-summary.json`, `probe/receipts/*.json` (binary
verification and one receipt per launch), the A2 build/inspection/scan receipts with CVE report and KEV provenance, and
the PostgreSQL teardown report. The SBOM is not uploaded.

## 8. Ordinary preparation CI and review
See the WORK-LOG and handover entries for this preparation (CI run IDs and the reviewed SHA).
