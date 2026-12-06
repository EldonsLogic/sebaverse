# Current state — 6 December 2026 (DEV-010, F3 held)

Snapshot only. History lives in `development/evidence/`, `WORK-LOG.md`, `APPROVALS.md` and Git. Last refreshed after Parser P2-1.

## Where ingestion stands
- **Built and CI-tested (synthetic):** broker, fences, authority bridge, release gate, typed `ScanVerdict` with registry-pinned digests, server-owned `RUNTIME_ASSETS` (empty), no public ungated `process()`; `process_upload` is the only entry. The PostgreSQL ingestion probe (90 cases) runs in the skeleton workflow (`skeleton.yml` → `tools/run_postgres_smoke.py` → `test_postgres_integration.py` → `ingestion/postgres_probe.py`) and passed on the tested source `6f60359` (run 47628794254, 1 passed in 34.69 s); earlier "not executed" records carry dated corrections.
- **Scanner:** Alpine v3.24 ClamAV 1.4.7 candidate image: zero High/Critical/Unknown/KEV match build (A2, run 47560170696); executed on authored signatures only, fail-closed mapper proved 10/10 (A3 re-run 47572788335; first run 47562863991 failed one classification assertion). **NOT qualified.** Official signature database rights unclear and never downloaded.
- **Parser:** PyPDFium2 5.15.2 wheel needs glibc. Parser P1 done (read-only, independently reviewed ACCEPT WITH CORRECTIONS): Debian 13.8 "trixie" closure 25 packages (V2, all `main`, 14.5 MB) plus security overlay (libssl3t64, openssl-provider-legacy 3.5.10, libzstd1); wheel max `GLIBC_2.16`, `syscall` imported; OpenSSL fixed-status and maintainer scripts OPEN. See `evidence/parser-p1-result-and-p2-proposal-2026-12-06.md`.
- `infra/scanner/approved-assets.json` is empty. Scanner qualification, official definitions, real uploads, isolation qualification, R039 fidelity and F3 remain held.

## Branch stack (all draft PRs, nothing merged; held PRs #20–23 untouched)
PR 32 `codex/registration-authority-fence-2026-12-05` (2e1027d) ← 33 `…scanner-pdf-recovery-decision-2026-12-05` ← 34 `…scanner-a2-alpine-clamav-prep-2026-12-05` ← 35 `…scanner-a3-test-signatures-prep-2026-12-05` (8fb2bef) ← 36 `…ingestion-typed-scan-verdict-2026-12-05` (e7b67ce) ← 37 `…ingestion-server-owned-assets-2026-12-06` (4a3dd19) ← 38 `…ingestion-verdict-digest-binding-2026-12-06` (ec6d1d8) ← 39 `…ingestion-remove-legacy-process-2026-12-06` (6f60359) ← 40 `codex/pdf-worker-glibc-base-proposal-2026-12-06` (current branch; head = latest commit).
Consumed reserved refs (never reuse): all earlier ones plus `codex/scanner-a2-authorized-20261205` @3fa7d5e, `codex/scanner-a3-authorized-20261205` @1aa7682, `codex/scanner-a3-authorized-20261205-r2` @543c253.

## Open
P2-1 done (AUTH-037, data-only, review ACCEPT WITH CORRECTIONS; B1b recommended; see `evidence/parser-p2-1-result-and-p2-2-proposal-2026-12-06.md`). Founder decisions: P2-2 (V3 = 14 of 25 packages + base-files, B1b, one CI attempt), Python 3.13 notice, official definitions rights. Evidence gaps: base-files contents, OpenSSL/glibc/Python CVE status, `trixie-slim` digest, Rust crate inventory in libclamav, Python 3.13 compatibility of worker code. Software (needs no authorization): production scan-verdict controller built from the A3 mapper.
