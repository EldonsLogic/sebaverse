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
