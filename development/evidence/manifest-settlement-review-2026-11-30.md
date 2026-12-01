# DEV-010 independent manifest settlement review

30 November 2026 · Independent reviewer `/root/manifest_review`. Requirements R040/R041/R046; RISK-F3-006. Scope is authored synthetic fixtures and the existing local storage adapter. No product, scanner, native parser, isolation or F3 acceptance is implied.

## Contract review before source changes

**Accepted for bounded implementation.** Reviewed `development/manifest-settlement-contract.md` before implementation edits against source checkpoint `1ab6c41`, the existing broker/storage/cleanup and `development/evidence/manifest-settlement-plan-2026-11-30.md`. This is protocol acceptance only; source and results review remain pending.

The contract requires a committed exact output reservation and immutable generation/dispatch/storage binding before any output write. The same object-stripe shared guard spans reservation, bounded I/O outside lifecycle DB locks, and final commit. Failed publication leaves conservative committed accounting until exclusive writer closure and durable exact removal. Bound reads never fall back to legacy canonical paths. Cleanup and withdrawal bind settlement to a freshly fenced snapshot, refund exactly once, and hold corrupt source-active/output-binding combinations. Namespace provisioning belongs only to an explicit writer, with missing read/closure namespaces failing closed. The reverse migration refuses outstanding or settled bindings before field removal.

The required rollback regression executes actual `SELECT 1/0` on the final transaction connection after the original target needs_review save and after confirming the output exists. It must verify the refreshed conservative obligation and recovery, not pass by observing an orphan. The same qualified synthetic runtime and unchanged pre-use checks remain mandatory.

## Source and results review

**Accepted for the bounded manifest-settlement change at `555d1a97f1a8115e5db96d975594d54220e69289`.** Independent source inspection found no material protocol defect in the broker, storage, cleanup, model or migration delta. The hosted results and downloaded receipt linkage were independently verified below. The reverse guard is the first reverse operation; I/O uses the exact committed binding; closure/read paths do not provision namespaces; committed reservation and active obligation survive failed output/finalization.

Independent command: `SEBAVERSE_ENV=local DJANGO_DEBUG=1 backend/.venv/bin/python -m pytest backend/tests/ingestion/test_manifest_storage.py backend/tests/ingestion/test_dispatch_fence.py backend/tests/ingestion/test_manifest_return_fence.py backend/tests/ingestion/test_cleanup_consumer.py backend/tests/ingestion/test_writer_recovery.py -q`.

- First working-tree run: exit 1, 12 failed and 80 passed. Existing return-fence fixture still intercepted canonical `read`; the new broker correctly called `read_bound_manifest`, so mutation callbacks never executed. Reported to root as stale fixture wiring, not accepted as a product pass.
- After root changed the fixture to intercept the actual bound read and added in-place storage-binding drift cases: exit 0, 96 passed in 0.75 seconds. All existing authorization/provenance/scope mutation negatives were retained. This was an uncommitted snapshot at execution time; all ten source/test hashes below match the subsequently committed hosted snapshot. This command is DB-free/local adapter verification only.


Independent broader compatibility command: `SEBAVERSE_ENV=local DJANGO_DEBUG=1 backend/.venv/bin/python -m pytest backend/tests -q -k 'not postgres_integration'`. Exit 0: 1006 passed, 14 existing Linux-only skips and 1 PostgreSQL deselected in 6.97 seconds. This local Darwin result is not Linux or PostgreSQL proof.

Snapshot SHA-256 values for independently reviewed source and tests, verified unchanged against hosted commit `555d1a97f1a8115e5db96d975594d54220e69289`:

- `backend/modules/ingestion/service.py`: `0810d1ef13f7d397414707fa0aa730bae8013b8d3588362275810825679e5982`
- `backend/modules/ingestion/storage.py`: `06444abf3f85f1d939d69d63a35265980a78b9858fdbb26899301290ef118191`
- `backend/modules/ingestion/cleanup.py`: `238701025d4cc70547e29e3f492f610b4a12cbc7ee2822c9298e54a56ed9a933`
- `backend/modules/ingestion/models.py`: `5b94c2088454d39fe2eb268e176a0ad2805d8fbb85b7ad4850c343d61bff7d26`
- `backend/modules/ingestion/migrations/0008_manifest_obligation.py`: `a4b95848e7aeba353a1233604943a7c78813b03fa2111892e10e395e36c37207`
- `backend/tests/ingestion/test_manifest_storage.py`: `a1494f26e68f583ef75ac35d75b1854bfb68ec1fed35882408b79f4c12958456`
- `backend/tests/ingestion/test_dispatch_fence.py`: `a5d7cac06830a3309bdd94343cc2ea35558ab69a876011a0afca99161031f381`
- `backend/tests/ingestion/test_manifest_return_fence.py`: `ff2696d37689ece55f2c83f42f7826854bd3d98447a548edab9bcf1e1bc702be`
- `backend/tests/ingestion/postgres_probe.py`: `b5ec4635061431f80691eabad6913c96b870ff7033c76507b221a3d180b12754`
- `backend/tests/test_postgres_integration.py`: `12530b9de52869d20fb54af6d8beb5792c00a6f7539c7e27014a60eaf5bd4a59`

## Actual hosted results independently verified

[Run 46481625055](https://github.com/EldonsLogic/sebaverse/actions/runs/46481625055) completed successfully on exactly `555d1a97f1a8115e5db96d975594d54220e69289`. Reviewer directly queried the run/steps and read completed GitHub logs with `gh run view`, rather than infer success from another agent's report. Linux backend: **1020 passed, 1 PostgreSQL deselected, no skips** in 10.72 seconds. Native/image pre-use policy passed for `synthetic-ci`, then the actual PostgreSQL migration/readiness/teardown step passed its wrapper: **1 passed** in 19.49 seconds.

The exact reviewed wrapper requires 45 named ingestion checks, all added rollback/migration/closure/quota/legacy labels, 30 injection fixtures, and `actual_parser_scanner_or_sandbox=False`. Its subprocess must exit zero before these assertions. Thus the actual PostgreSQL pass covers the real final-save `SELECT 1 / 0` fault, committed reserve/binding surviving rollback, denied review/resolve/retry, failed-purge charge retention, eventual single refund preserving another upload, pre-write reservation rollback with zero output, withdrawal under an open output guard, active/settled reverse refusal, old-schema roundtrip, concurrent quota reservation and legacy canonical lifecycle. Raw ingestion JSON is not separately archived; the exact source assertions plus passing actual wrapper are the evidence chain.

Reviewer independently read the root-downloaded `f2-evidence` receipts under `work/manifest-ci-46481625055/work/f2-security/`, calculated their SHA-256 values and verified integration-to-pre-use linkage:

- `preuse-result.json`: `5ea7779bf61ca12ea3ba85faa90c35e21ba6c268319b6c0d93abb3c1ada91393`; status pass, execution_scope synthetic-ci, errors empty.
- `postgres-integration.json`: `51177e9bb91cd318c5c2b8f3a051841822dd8b30f1624dfbd2bf305fd33637d6`; pass, actual PostgreSQL 17 migrations/readiness, reviewed Python/system-libpq binding, matching pre-use hash and successful owned teardown.
- `postgres-teardown.json`: `88d494dc4a1d435028f0abf2769a486020cf70b9cc75c4f29056705e8a00f296`; pass, errors empty.

The pre-use policy is the existing scoped AUTH-022 policy, with recorded exceptions, not a strict production security pass. Storage closure is for cooperating owned local processes. SQL rollback proves this transaction boundary; it does not prove power-loss durability, arbitrary OS isolation, real scanner/native parser qualification, retention scheduling or complete F3 acceptance. No source/test changed after the hosted snapshot during this review. No worker commit/push was performed by this reviewer. Root owns final integrated documentation validation and continuity records.
