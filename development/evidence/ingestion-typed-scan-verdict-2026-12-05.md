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
