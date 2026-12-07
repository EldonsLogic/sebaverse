# DEV-010 — Public ungated `process()` removed (6 December 2026)

Software-only unit; no scanner run, no native budget, `infra/scanner/approved-assets.json` unchanged (empty). Addresses the "legacy `process()` skips the release gate" remainder of runtime-bypass audit finding 1.

## Done
- `service.process()` is deleted. Its only callers were tests. `SyntheticAuthorityBridge.process_upload` (gate-checked transitions, claim registration, live-authority recheck) is the only public processing entry point.
- The ungated orchestration (`_process` + `_legacy_process_transition`) stays private for tests of the orchestration itself and is exposed to tests only through `backend/tests/ingestion/legacy_runner.py`; a shared AST guard (imports, names, attributes, string constants; backend, workers, tools, infra) also forbids non-test references to `_process` outside `service.py` and `authority_bridge.py`.
- Guards: `tools/tests/test_ingestion_runtime_assets_static.py` (local AST: no top-level `process`, `legacy_runner` imported only from `backend/tests`, no non-test use of `_legacy_process_transition`) and `test_runtime_assets.py` (no `process` attribute on service or bridge modules; TypeError on a registry argument to the runner). `test_dispatch_fence.py` and the probe use the runner.

## Honest limits
- `_process` itself is unchanged: callers of `process_upload` still pass `scanner`/`parser` objects and the parser still runs in the caller's process. Isolated-worker execution needs a qualified image and the process guard under real isolation (held), and is not wired here.
- Python cannot prevent same-process code from calling `service._process` directly; the removal deletes the public ungated entry point, not a hostile same-process actor.
- Older reviewed contract docs (`workers/parser/synthetic-authority-bridge-contract.md`, `authority-invalidation-map.md`) still describe the legacy `process`; they are historical reviewed records and were not rewritten. This record supersedes them for the current entry-point set.
- `postgres_probe.py` is executed only by the privileged native workflow: compile and review only. The shim now imports the runner from `tests.ingestion` (`backend` is already on the probe's `sys.path`; an existing test imports the probe in isolation).

## Independent review (opus, read-only): ACCEPT WITH CORRECTIONS, applied
- Guard gaps closed: one shared `references`/`violations` helper used by both the production guard and its detection test; string constants (`importlib`, `getattr`) now count; `_process` may be referenced only from `service.py` and `authority_bridge.py`; `tools/` and `infra/` are scanned. Remaining false negatives: truly dynamic access (computed names, `exec`) and code outside the repo.
- Comment/record wording changed from "reachable only through" to "exposed to tests only through".
- Reviewer ran 47 tests locally (static guard, `test_runtime_assets`, `test_dispatch_fence`, `test_manifest_return_fence`, `test_resource_kind_fence`, isolated probe-import test): all passed. Not run: full backend suite, the probe against a real database.

## CI result (commit 6a5e2a6, PR 39)
`Local skeleton phase checks`, `Foundation checks` and `Dependency readiness` succeeded (DB-free backend suite included the updated `test_dispatch_fence.py` and `test_runtime_assets.py`). The `postgres_integration` probe wrapper was deselected and has NOT been executed on this change; the probe's runner import is verified by the isolated import test and review only. An earlier push (cf481c9) went out with one of my own new static tests failing locally because chained commands ignored the failure; it was fixed in e9a1d28 before any review or CI reliance.


## Correction, 6 December 2026: the PostgreSQL probe DID run in CI
The statements above that the `postgres_integration` probe wrapper was "not executed" or only "deselected" are inaccurate for CI as a whole. The DB-free pytest step deselects that one test (`-k 'not postgres_integration'`), but the separate step "Real PostgreSQL migration, readiness and teardown smoke" runs it: `.github/workflows/skeleton.yml` line 93 → `tools/run_postgres_smoke.py` (line 304: `pytest backend/tests/test_postgres_integration.py`) → `backend/tests/test_postgres_integration.py` → subprocess `backend/tests/ingestion/postgres_probe.py`, which asserts 90 ingestion cases and 30 injection fixtures. Verified from the run logs: 47628179761 (pull_request) `1 passed in 36.91s`; 47628175683 (push) `1 passed in 26.21s`; and 47628794254 (push, head 6f60359) `1 passed in 34.69s`; 47628797904 (pull_request) `1 passed in 24.86s`. Exact source binding: tested code source 6a5e2a6; 6f60359 adds records only. cf481c9 and e9a1d28 were cancelled by follow-up pushes. The earlier "1 passed in N s" lines in this record's CI section were that step, which I misread as a separate generic smoke test. The probe edits in this unit therefore were executed by the synthetic CI chain (skeleton workflow, not a privileged native workflow); no further run is needed. Only the unit-level local limits (no local Django or PostgreSQL) stand.
