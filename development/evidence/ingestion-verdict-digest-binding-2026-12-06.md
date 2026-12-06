# DEV-010 — Typed verdict consumed by the broker; digests pinned by the server registry (6 December 2026)

Software-only unit; no scanner run, no native budget, `infra/scanner/approved-assets.json` unchanged (empty).

## Done
- `service._process` no longer accepts a scan dict: it requires a `ScanVerdict` accepted by `RuntimeAssets.accepts_verdict` (clean status, source hash equal to the upload's, and a scanner row whose `id`, `reviewed`, scope, `source_hashes`, `definitions_sha256` and `scan_args_sha256` all match the verdict). Rows without both digests never match.
- `SyntheticAuthorityBridge.record_clean_scan` applies the same check against `service.RUNTIME_ASSETS` after the registration check (`invalid_argument` on mismatch or empty registry).
- Tests: DB-free `test_dispatch_fence.py` (six rejection cases: dict, infected, wrong scanner, wrong source, wrong definitions, wrong args; each quarantines with zero parser calls), `test_runtime_assets.py` (truth table), `test_authority_bridge.py` (empty/wrong-digest registry), local AST guard; probe updated (typed `FixtureScanner`, rows with fixture digests, `_record_clean` helper granting the registry for direct `record_clean_scan` calls).

## Honest limits
- The digests are still opaque 64-hex values pinned in a registry that is empty. Nothing in production produces a `ScanVerdict`, so the real binding of the clamscan command (`from_run`/`clamscan_args_digest`) and of live definitions identity has no producer until a scanner controller exists.
- Module state is not a same-process boundary; callers still pass `scanner`/`parser` objects; the legacy path still runs the parser in-process and skips the release gate.
- `postgres_probe.py` runs only in the privileged native workflow: compile and review only.
