# DEV-010 once-only release gate and invalidation fence

1 December 2026 · R039/R040/R041/R046 · RISK-F3-004 · AUTH-004/AUTH-013/ADR-014 · U35/U36/U39. Threat: duplicate or retried stage capability release, stale dispatch release after revocation or expiry, or concurrent invalidation racing a descriptor handoff; current exposure authored synthetic state and in-process fake callbacks only. Budget: one bounded pure-stdlib coordinator module, independent tests, and independent `pro` review; zero correction cycles needed.

## Parallel ownership and frozen source hashes

- Contract & integration (root): `workers/parser/release-gate-contract.md` (`sha256: ab7e371ed4197a38da58d95201526533cef90064c320e894c557e4147f32307d`)
- Module implementer (`Release Gate Implementer`, disjoint): `workers/parser/release_gate.py` (`sha256: 2680a98e9f31687b27d1c5174eebe036b74c2a32ca0257b5e9b011aee2343bf9`)
- Test author (`Release Gate Test Author`, disjoint): `backend/tests/ingestion/test_release_gate.py` (`sha256: 31c319b0bd24765cdce6e68d0dfa199ab91a6d26253ccf38dd7c4747ba90c44c`)
- Independent reviewer (`Independent Release Gate Reviewer`, `pro`, disjoint): `development/evidence/release-gate-review-2026-12-01.md` (`sha256: e4952576d1494b6613825689449c2359119fd51909e5afd0684d1650202e8edb`)

All existing frozen parser modules (`dispatch_deadline.py`, `digital_pdf.py`, `keyless_pdf.py`, `keyless_transport.py`, `launcher_preflight.py`, `sealed_source.py`, `process_guard.py`, `result_transport.py`) remain unmodified.

## Actual checks and review outcome

- `PYTHONPATH=.:backend backend/.venv/bin/pytest -v backend/tests/ingestion/test_release_gate.py`: 68 passed in 0.17s (reviewer independently ran: 68 passed in 0.14s plus standalone adversarial probes `ALL_PROBES_OK`).
- `make test-ingestion`: 607 passed, 14 skipped (existing Linux-only `sealed_source` skips on Darwin) in 4.10s.
- `make backend-check`: 1074 passed, 14 skipped, 1 deselected (`postgres_integration`) in 5.97s; `manage.py check`: 0 issues.
- `make foundation-check`: 188 tests OK; `validate_project.py`, `model_economics.py`, and `check_foundation.py` PASS.
- `git diff --check`: clean.
- Independent review verdict: `ACCEPTED_FOR_BOUNDED_RELEASE_GATE_SEAM_ONLY` (zero blocking findings).
- Not run locally: `postgres_integration` (requires Linux/PostgreSQL CI), 14 Linux-only `sealed_source` tests on macOS, `check_dependencies.py` (local macOS lacks exact `npm 10.8.2`; verified via GitHub Actions `Dependency readiness`).

## Explicit non-claims

This unit verifies only the bounded pure-stdlib single-host coordinator seam. It does not perform OS `SCM_RIGHTS` descriptor transfer, cgroup v2 process-tree teardown, live PostgreSQL row-lock coordination, real scanner/PDFium execution, broker/HTTP wiring, or close `R039`, `R040`, `RISK-F3-004`, `RISK-F3-005`, or F3.
