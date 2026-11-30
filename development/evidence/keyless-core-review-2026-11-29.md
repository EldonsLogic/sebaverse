# Independent review of the keyless PDF extraction core

29 November 2026. `/root/keyless_review` accepted the disabled DEV-010 extraction seam for authored fake-engine checks under AUTH-013 and ADR-014. This review covers R039, R040, R041 and R046 only where the seam preserves text and provenance, enforces local bounds and returns review-only output. No blocking findings remain for this scope. [Contract](../../workers/parser/keyless-core-contract.md) · [ADR-014](../../architecture/adr/ADR-014-minimal-digital-pdf-poc.md) · [AUTH-013](../APPROVALS.md#auth-013--founder-direct-pypdfium2-text-only-poc-direction-19-november-2026)

## Reviewed boundary

- The contract now requires provenance capture before any injected callback, including the first clock read. It bounds numeric clock samples, rejects rollback, uses fixed elapsed expiry and requires teardown even when the clock fails. The dated clarification in the original signed contract preserves the fixture interface and resolves its earlier direction for future factory composition. [Keyless contract](../../workers/parser/keyless-core-contract.md) · [Signed fixture clarification](../../workers/parser/digital-pdf-contract.md)
- The implementation accepts immutable bytes and exact, snapshotted provenance. Size, PDF signature and source digest checks precede the factory. Its API takes no signing credentials or envelopes, invokes no signed verifier and fails closed with the factory unset. It uses the existing extraction and cleanup functions, checks output size and schema and emits `needs_review`. Once a soft deadline check fails, no result returns and acquired owners still attempt reverse-order cleanup. [Implementation](../../workers/parser/keyless_pdf.py)
- The tests assert default denial without native or Django imports, signed-path independence, provenance mutation resistance, negative input checks, bounded text and output, exact elapsed expiry, rollback, private failure codes and cleanup order. Fake Arabic and German strings exercise preservation through the glue code. [Tests](../../backend/tests/ingestion/test_keyless_pdf.py)

## Verification

Working tree based on `c99294b7ddf35b258489979c50c2a286451364e3`, using local Python 3.12.13. The module and test files were released by their authors before the independent run. The reviewed SHA-256 digests were as follows.

| File | SHA-256 |
| --- | --- |
| `workers/parser/keyless_pdf.py` | `4387eb9b80309ee44ff678cca2010c5e0b30728cb2aa13b6899c38a8918ad202` |
| `backend/tests/ingestion/test_keyless_pdf.py` | `83b992b03fc254c6e3db2e9f640216ee572f8fbc49fccdfa452910bdab8209cf` |
| `workers/parser/keyless-core-contract.md` | `9593647d2fa58df3457803b5be0dedba4d39c687ba1f352894695dff2e9a22a3` |
| `workers/parser/digital-pdf-contract.md` | `0e8e66fef221a2227d99fb9936ac79270745e7f205d1e65deefea587d73a3161` |

- `SEBAVERSE_ENV=local DJANGO_DEBUG=1 backend/.venv/bin/python -m pytest backend/tests/ingestion/test_keyless_pdf.py backend/tests/ingestion/test_digital_pdf.py backend/tests/ingestion/test_input_transport.py -q` returned exit code 0. All 149 keyless, signed-core and authored transport tests passed in 1.64 s.
- A separate local inline Python probe against the same module hash returned exit code 0. Eight checks covered the API shape, default denial with runtime imports blocked, foreign metadata-key rejection, preservation against first-clock mutation with signed verification disabled, and reverse cleanup when clock range, rollback, expiry or a private callback exception denied success.
- `git diff --check` returned exit code 0 before this receipt was added.

Native PDFium, malware scanning, real PDF fidelity, signed authority at the capability release edge, production transport, process isolation and retention were untested in this review. The trusted supervisor owns the dispatch cutoff and termination of stalled calls. The wider ingestion regression and foundation checks belong to integration. DEV-010 and F3 remain open. [Runtime acceptance plan](worker-authority-acceptance-plan.md) · [Current checkpoint](../CURRENT-STATE.md)
