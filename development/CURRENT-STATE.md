# Current checkpoint — 1 December 2026

Active branch: `agent/scanner-controller-2026-12-01` (branched from `agent/dispatch-provisioner-2026-12-01` at `1e7ad0b`, whose 3 GitHub Actions Linux CI workflows all passed). Main contains PR #17 (`bc5ab700`). PR #18 (`codex/scanner-alternative-2026-11-30`, `0bc32ce`, open/draft, untouched) passed 6/6 hosted checks and awaits explicit founder merge approval.

Three stacked DEV-010 / `RISK-F3-004` pure-stdlib seams completed under `AUTH-004`/`AUTH-013`/`ADR-014` synthetic scope with parallel disjoint ownership (`U35`), zero new dependencies/spend (`U39`), and independent `pro` reviews:
1. **Release gate (`bb6afca` on `agent/release-gate-2026-12-01`, Linux CI 3/3 green):** `workers/parser/release_gate.py` + 68 tests; verdict `ACCEPTED_FOR_BOUNDED_RELEASE_GATE_SEAM_ONLY`.
2. **Per-dispatch key provisioner (`1e7ad0b` on `agent/dispatch-provisioner-2026-12-01`, Linux CI 3/3 green):** `workers/parser/dispatch_provisioner.py` + 25 tests; verdict `ACCEPTED_FOR_BOUNDED_PROVISIONER_SEAM_ONLY`.
3. **Trusted scanner controller (`agent/scanner-controller-2026-12-01`):** `workers/parser/scanner_controller.py` (`066c95ca...`) + 48 tests (`test_scanner_controller.py`, including end-to-end pure-stdlib composition across `DispatchProvisioner` -> `ReleaseGate` -> `ScannerController` -> `launcher_preflight.prepare_request` -> SKP1 round-trip -> teardown); verdict `ACCEPTED_FOR_BOUNDED_SCANNER_CONTROLLER_SEAM_ONLY` (`evidence/scanner-controller-review-2026-12-01.md`, 0 blocking findings). Local checks: 48/48 focused, `make test-ingestion` 680 passed (14 Darwin skips), `make backend-check` 1147 passed / 14 skipped / 1 PostgreSQL deselected, Django 0 issues, `make foundation-check` 188 PASS.

U38 scanner candidate (Fedora ClamAV 1.4.7-1.fc45) remains HOLD (`evidence/fedora-source-rights-disposition-2026-12-01.md`): no source transfer retry, per-symbol exploration, or supplier hunt. U39 and U36 remain live.

Open F3 blockers remain: real scanner runtime/rights/definitions/isolation (`R040`), actual OS descriptor transfer/IPC/cgroup teardown/live DB authority (`RISK-F3-004`), Arabic/bilingual PDF fidelity (`R039`), and storage retention/cleanup acceptance (`RISK-F3-005`). Full DEV-010/F3 in progress; alpha unchanged; no learner-visible uploads enabled.
