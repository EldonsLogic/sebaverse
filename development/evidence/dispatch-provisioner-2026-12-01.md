# DEV-010 per-dispatch key provisioner and peer/registry binding

1 December 2026 · R039/R040/R041/R046 · RISK-F3-004 · AUTH-004/AUTH-013/ADR-014 · U35/U36/U39. Threat: key reuse across dispatches, role crossover (launcher receiving scan key or scanner controller receiving job key), replaced/unauthenticated peers, revoked runtime registry bindings, stale supervisor epochs, or lingering key copies after teardown; current exposure authored synthetic state in one trusted test process only. Budget: one bounded pure-stdlib provisioner module, independent tests, and independent `pro` review; zero correction cycles needed.

## Parallel ownership and frozen source hashes

- Contract & integration (root): `workers/parser/dispatch-provisioner-contract.md` (`sha256: 447c5f14cd0dccac0682b68da4d4a5967ba5f69584e3086a5f8c4c2524d7e8c7`)
- Module implementer (`Provisioner Implementer`, disjoint): `workers/parser/dispatch_provisioner.py` (`sha256: af6b5e85ed3566f0c2dfd4a80669333dfd5e8f03ce21349cdcabe5dff4b4c552`)
- Test author (`Provisioner Test Author`, disjoint): `backend/tests/ingestion/test_dispatch_provisioner.py` (`sha256: 9f68b12d42d8cdfd0cca5120c8c8f137e501911e653707fed5554ae787867e15`)
- Independent reviewer (`Independent Provisioner Reviewer`, `pro`, disjoint): `development/evidence/dispatch-provisioner-review-2026-12-01.md` (`sha256: ab4c64efebda28e4dda35318b1b8d0ccf37526915c0bd572c6049b466217fbb8`)

All existing frozen parser modules (`dispatch_deadline.py`, `digital_pdf.py`, `keyless_pdf.py`, `keyless_transport.py`, `launcher_preflight.py`, `sealed_source.py`, `process_guard.py`, `result_transport.py`, `release_gate.py`) remain unmodified.

## Actual checks and review outcome

- `PYTHONPATH=.:backend backend/.venv/bin/pytest -v backend/tests/ingestion/test_dispatch_provisioner.py`: 25 passed in 0.08s (reviewer independently ran: 25 passed in 0.04s plus standalone adversarial probes `ALL_PROVISIONER_PROBES_OK`).
- `make test-ingestion`: 632 passed, 14 skipped (existing Linux-only `sealed_source` skips on Darwin) in 4.01s.
- `make backend-check`: 1099 passed, 14 skipped, 1 deselected (`postgres_integration`) in 6.33s; `manage.py check`: 0 issues.
- `make foundation-check`: 188 tests OK; `validate_project.py`, `model_economics.py`, and `check_foundation.py` PASS.
- `git diff --check`: clean.
- Independent review verdict: `ACCEPTED_FOR_BOUNDED_PROVISIONER_SEAM_ONLY` (zero blocking findings).
- Not run locally: `postgres_integration` (requires Linux/PostgreSQL CI), 14 Linux-only `sealed_source` tests on macOS, `check_dependencies.py` (local macOS lacks exact `npm 10.8.2`; verified via GitHub Actions `Dependency readiness`).

## Explicit non-claims

This unit verifies only the bounded pure-stdlib single-host coordination seam. It does not establish OS UDS/peer-credential/mTLS channels, memory-locked C key zeroing, live broker/DB/HTTP wiring, native scanner/PDFium execution, or close `R039`, `R040`, `RISK-F3-004`, `RISK-F3-005`, or F3.
