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

## Independent review (opus, read-only): ACCEPT WITH CORRECTIONS, applied
- HIGH (read by inspection, probe not run): the bridge read `service.RUNTIME_ASSETS` at `record_clean_scan` time while `_process` snapshots it at start. In the probe's duplicate-dispatch case a sibling call's `_granted` exit could reset the registry to empty while the first call was paused, making its `record_clean_scan` fail. `_granted` is now reference-counted under a lock and restores the empty default only when the last holder leaves. Production semantics are unchanged (nothing resets the registry).
- Stale docstring in `scan_verdict.py` corrected; probe loop uses valid non-clean statuses (`error`, `incomplete`) instead of the invalid `unavailable`; the bridge unit test gained a passing control (matching registry reaches the attestation step).
- Not executed by the reviewer or by me: the privileged probe wrapper and Django suites (CI covers the DB-free ones).

## CI result (commit ec730d8, PR 38)
`Local skeleton phase checks`, `Foundation checks` and `Dependency readiness` succeeded; DB-free backend suite `1474 passed, 1 deselected` (new rejection, truth-table and bridge control tests included). The `postgres_integration` probe wrapper was deselected and has NOT been executed on this change; the probe edits (typed scanner, ref-counted grant, digest rows) are verified by compile and review only.
