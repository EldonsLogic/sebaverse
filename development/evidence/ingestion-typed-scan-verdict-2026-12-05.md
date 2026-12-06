# DEV-010 — Typed scan verdict at the authority bridge (5 December 2026)

Software-only unit; no scanner run, no native budget, no approved-assets change. Independent review (opus, read-only): **ACCEPT WITH CORRECTIONS**, all corrections applied.

## Done (audit finding 2, partly finding 5)
- New pure module `workers/parser/scan_verdict.py`: frozen `ScanVerdict` (scanner_id, source_sha256, status, definitions_sha256, scan_args_sha256) and `clamscan_args_digest(argv)`, which accepts only the exact A3 flag shape (`--alert-exceeds-max=yes`, `--stdout`, `--database`, `--max-filesize`, `--max-scansize`, `--max-scantime`, one absolute target) and rejects extras, repeats, short options, malformed values.
- `SyntheticAuthorityBridge.record_clean_scan` now refuses plain dicts and any non-clean verdict (`invalid_argument`, before any database read) and still checks scanner id and source hash against the registration.
- Tests: `backend/tests/ingestion/test_scan_verdict.py` (10 pass locally, pure unittest); new DB-free cases in `test_authority_bridge.py` and updated call sites in `postgres_probe.py` (pytest/Django/PostgreSQL are NOT available locally: these ran only through `py_compile`; CI is the first execution).

## Not done, still open
- Finding 1: caller-supplied `assets`, scanner and parser objects on `process()`/`process_upload()`, and the dict `service._process` still validates inline. Removing them rewrites many CI-only tests (`test_dispatch_fence.py`, probe cases) that cannot be verified locally; needs its own CI cycle.
- The digests are format-checked only; the bridge does not yet bind or cross-check them, and nothing in production yet produces a `ScanVerdict` (no qualified scanner).
- Findings 3-4 (process isolation, gate invalidation on legacy withdraw/cleanup) and the low items.
- The type is an in-process object, not a security boundary and not a malware clearance. The digest identifies the command shape, not the binary, version or unset defaults.

## CI result (commit c774ff4, PR 36)
`Local skeleton phase checks`, `Foundation checks` and `Dependency readiness` all succeeded; the DB-free backend suite reported `1460 passed, 1 deselected` (includes the new scan-verdict and bridge tests). The `postgres_integration` probe wrapper (which contains the updated `postgres_probe.py` call sites) is deselected there and has NOT been executed on this change; it runs only under the privileged native workflow, so the probe edits remain unverified by execution.


## Correction, 6 December 2026: the PostgreSQL probe DID run in CI
The statements above that the `postgres_integration` probe wrapper was "not executed" or only "deselected" are inaccurate for CI as a whole. The DB-free pytest step deselects that one test (`-k 'not postgres_integration'`), but the separate step "Real PostgreSQL migration, readiness and teardown smoke" runs it: `.github/workflows/skeleton.yml` line 93 → `tools/run_postgres_smoke.py` (line 304: `pytest backend/tests/test_postgres_integration.py`) → `backend/tests/test_postgres_integration.py` → subprocess `backend/tests/ingestion/postgres_probe.py`, which asserts 90 ingestion cases and 30 injection fixtures. Verified from the run logs: 47573438061 (pull_request) `1 passed in 33.50s`. Exact source binding: tested source c774ff4; later commits e7b67ce are records only (runs 47573870189 push, 47573873564 pull_request, success). The earlier "1 passed in N s" lines in this record's CI section were that step, which I misread as a separate generic smoke test. The probe edits in this unit therefore were executed by the synthetic CI chain (skeleton workflow, not a privileged native workflow); no further run is needed. Only the unit-level local limits (no local Django or PostgreSQL) stand.
