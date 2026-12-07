# DEV-010 — Server-owned runtime asset registry (6 December 2026)

Software-only unit; no scanner run, no native budget, `infra/scanner/approved-assets.json` unchanged (empty). Closes runtime-bypass audit finding 1 for the asset registry (not the inline scan dict or in-process parser; see Open).

## Done
- `service.process()` and `SyntheticAuthorityBridge.process_upload()` no longer accept `assets`; `_process` loses the parameter and reads the module value `service.RUNTIME_ASSETS` (empty `RuntimeAssets()`; `DEFAULT_ASSETS` removed). Empty means `scanner_unavailable` and no scan, as before.
- Fixture grants now happen only by setting that module value in tests (monkeypatch in `test_dispatch_fence.py`; a `_granted` context manager and a thin `process` shim in `postgres_probe.py`, so its ~45 call sites are unchanged; `test_broker_transitions.py` stub updated).
- Tests: `tools/tests/test_ingestion_runtime_assets_static.py` (AST, 3 pass locally, no Django) and `backend/tests/ingestion/test_runtime_assets.py` (signature, TypeError on a registry argument, empty default; CI).

## Honest limits
- Python cannot stop in-process code from assigning `service.RUNTIME_ASSETS`; this removes the caller-facing API surface and the per-call injection, not a hostile same-process actor. The real control remains that nothing is qualified and the file is empty.
- The caller still supplies the `scanner` and `parser` objects and the inline scan dict (`service._process`): typed verdicts are not yet consumed there. The parser still runs in-process in the legacy path.
- `postgres_probe.py` is executed only by the privileged native workflow: the shim edits are verified by `py_compile` only.
- Legacy `process()` still skips the release gate (finding 1 remainder) and findings 3-5 stay open.

## Independent review (opus, read-only): ACCEPT WITH CORRECTIONS, applied
- Probe `_granted` could leave a stale fixture grant after two concurrent calls (restoring a "previous" value); it now always restores the empty server default. No probe assertion was affected.
- Comment now says module state is not a same-process boundary; static test gained a check that no production code assigns `RUNTIME_ASSETS` and lost a duplicate check.
- Reviewer confirmed: no remaining caller injects a registry, behaviour is equivalent (registry read once at `_process` start), shim preserves every call's meaning. Not executed by the reviewer: Django tests and the privileged probe.

## CI result (commit df3f59e, PR 37)
`Local skeleton phase checks`, `Foundation checks` and `Dependency readiness` succeeded (DB-free backend suite included `test_runtime_assets.py`, `test_dispatch_fence.py`, `test_broker_transitions.py`). The `postgres_integration` probe wrapper was deselected and has NOT been executed on this change; the probe shim remains verified by compile and review only.


## Correction, 6 December 2026: the PostgreSQL probe DID run in CI
The statements above that the `postgres_integration` probe wrapper was "not executed" or only "deselected" are inaccurate for CI as a whole. The DB-free pytest step deselects that one test (`-k 'not postgres_integration'`), but the separate step "Real PostgreSQL migration, readiness and teardown smoke" runs it: `.github/workflows/skeleton.yml` line 93 → `tools/run_postgres_smoke.py` (line 304: `pytest backend/tests/test_postgres_integration.py`) → `backend/tests/test_postgres_integration.py` → subprocess `backend/tests/ingestion/postgres_probe.py`, which asserts 90 ingestion cases and 30 injection fixtures. Verified from the run logs: 47624082559 (pull_request) `1 passed in 32.64s`; 47624077567 (push) success. Exact source binding: tested source df3f59e (code); 4a3dd19 is records only (runs 47624484531, 47624485720, success). 7f7778d was cancelled by the follow-up push. The earlier "1 passed in N s" lines in this record's CI section were that step, which I misread as a separate generic smoke test. The probe edits in this unit therefore were executed by the synthetic CI chain (skeleton workflow, not a privileged native workflow); no further run is needed. Only the unit-level local limits (no local Django or PostgreSQL) stand.
