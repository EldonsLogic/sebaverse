# DEV-010 trusted scanner controller attestation seam

1 December 2026 · R039/R040/R041/R046 · RISK-F3-004 · AUTH-004/AUTH-013/ADR-014 · U35/U36/U39. Threat: forged, partial, timed-out, skipped, unsupported, dirty, indeterminate, or rule-drifted scan verdicts producing a clean attestation, or unmeasured/mutated source bytes bypassing scan verification; current exposure authored synthetic bytes and fake supervised invocation callbacks only. Budget: one bounded pure-stdlib controller module, independent tests (including end-to-end pure-stdlib composition with `DispatchProvisioner`, `ReleaseGate`, and `launcher_preflight`), and independent `pro` review; one test-wiring correction cycle used (zero module edits).

## Parallel ownership and frozen source hashes

- Contract & integration (root): `workers/parser/scanner-controller-contract.md` (`sha256: 82d43fde7059dee8f18078776d4367342823b17b8eee8f4539d3fad147410413`)
- Module implementer (`Scanner Controller Implementer`, disjoint): `workers/parser/scanner_controller.py` (`sha256: 066c95cab53990abc4d9ca0b740a96ea0b6dcbdc471d8d1483b14ae5dda407b9`)
- Test author (`Scanner Controller Test Author`, disjoint): `backend/tests/ingestion/test_scanner_controller.py` (`sha256: c369b5a43fa141720ae810f4764a4deb315c383d8686c81e093d7ca8588cf121`)
- Independent reviewer (`Independent Scanner Controller Reviewer`, `pro`, disjoint): `development/evidence/scanner-controller-review-2026-12-01.md` (`sha256: ac51dc40022b4257c35c40ae51327f4b5544a512a6fea94126ea43cbb3113619`)

All existing frozen parser modules (`dispatch_deadline.py`, `digital_pdf.py`, `keyless_pdf.py`, `keyless_transport.py`, `launcher_preflight.py`, `sealed_source.py`, `process_guard.py`, `result_transport.py`, `release_gate.py`, `dispatch_provisioner.py`) remain unmodified.

## Actual checks and review outcome

- `PYTHONPATH=.:backend backend/.venv/bin/pytest -v backend/tests/ingestion/test_scanner_controller.py`: 48 passed in 0.10s (reviewer independently ran: 48 passed in 0.06s plus standalone compatibility/boundary probes against `verify_manifest`, `digital_pdf._verify`, and `digital_pdf.run_job`).
- `make test-ingestion`: 680 passed, 14 skipped (existing Darwin Linux-only `sealed_source` skips) in 4.59s.
- `make backend-check`: 1147 passed, 14 skipped, 1 deselected (`postgres_integration`) in 7.82s; `manage.py check`: 0 issues.
- `make foundation-check`: 188 tests OK; `validate_project.py`, `model_economics.py`, and `check_foundation.py` PASS.
- `git diff --check`: clean.
- Independent review verdict: `ACCEPTED_FOR_BOUNDED_SCANNER_CONTROLLER_SEAM_ONLY` (zero blocking findings).
- Not run locally: `postgres_integration` (requires Linux/PostgreSQL CI), 14 Linux-only `sealed_source` tests on macOS, `check_dependencies.py` (local macOS lacks exact `npm 10.8.2`; verified via GitHub Actions `Dependency readiness`).

## Explicit non-claims

This unit verifies only the bounded pure-stdlib attestation boundary outside any native scanner process. It executes no real scanner binary, installs no definitions, performs no OS isolation/IPC or broker/HTTP wiring, depends on a future qualified scanner for actual malware detection, and does not advance F3 or close `R040`, `R039`, `RISK-F3-004`, or `RISK-F3-005`.
