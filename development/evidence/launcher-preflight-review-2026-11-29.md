# Independent review of trusted launcher preflight

29 November 2026 · DEV-010 · R039/R040/R041/R046 · `/root/launcher_review`. Accepted the offline preflight and authored fake-child transport under [AUTH-013](../APPROVALS.md#auth-013--founder-direct-pypdfium2-text-only-poc-direction-19-november-2026) and [ADR-014](../../architecture/adr/ADR-014-minimal-digital-pdf-poc.md). No blocking findings remain for this increment.

- Accepted the [contract](../../workers/parser/launcher-preflight-contract.md) before implementation after clarifying bounded snapshots, trusted role ownership, and the limits of sampled timing. The fixture parent models the trusted launcher and broker verification roles together. Production retains separate key allocation.
- The parent rejects malformed or mismatched signed records, HMAC-equivalent role keys, and scan attestations lacking a complete clean verdict for the configured scanner. It uses the supplied time samples and both verified expiries against the original dispatch deadline. The reviewed helper has no live broker or worker invocation. Source release still requires an authority fence and freshness checks at actual readability. [Preflight](../../workers/parser/launcher_preflight.py)
- SKP1 carries exact validated provenance and PDF bytes. The codec checks the source against its supplied binding by exact size, type and hash. It rejects additional fields, alternate frame magic, malformed metadata and trailing bytes with fixed errors. The authored POSIX subprocess uses the fixed local fake document factory and emits `needs_review`. The parent checks returned provenance through the existing result decoder. [Codec](../../workers/parser/keyless_transport.py) · [Authored child](../../backend/tests/ingestion/fixtures/keyless_worker_fixture.py) · [Tests](../../backend/tests/ingestion/test_launcher_preflight.py)

## Verified snapshot

Working tree based on `7b267ff6f1ca17dac3741f59f926ca5966f40ecd` and local Python 3.12.13. Both source and test authors released the exact files before the independent suite ran.

| File | SHA-256 |
| --- | --- |
| `workers/parser/launcher-preflight-contract.md` | `ec1f63d172f94cb9dd4bb63e6c3ec82e414e1cfeb669756f53cef1220b28ecfb` |
| `workers/parser/launcher_preflight.py` | `44f1ba4b2009afbb2fdb462a476ff40845e03bc8ca06ea84b099c06ac001f859` |
| `workers/parser/keyless_transport.py` | `8a958dc63048e5d5384572b2e3699a4e2b23c0e11a78012c2068310fd1696a6b` |
| `backend/tests/ingestion/test_launcher_preflight.py` | `ffbb4274ca4a618dbbe3f5ce7259ed17b41e87622438f6e97c9d8270212b8f74` |
| `backend/tests/ingestion/fixtures/keyless_worker_fixture.py` | `471cffdfb1a6109704c2420d24d27a4048f408d70b0edbb8ecfaf33c3f3621a1` |

- `SEBAVERSE_ENV=local DJANGO_DEBUG=1 backend/.venv/bin/python -m pytest backend/tests/ingestion/test_launcher_preflight.py backend/tests/ingestion/test_keyless_pdf.py backend/tests/ingestion/test_digital_pdf.py backend/tests/ingestion/test_dispatch_deadline.py backend/tests/ingestion/test_input_transport.py backend/tests/ingestion/test_result_transport.py backend/tests/ingestion/test_process_guard.py -q` returned exit code 0. All 322 tests passed in 3.25 seconds.
- An independent inline probe using `PYTHONPATH=backend:. backend/.venv/bin/python -` returned exit code 0 against the same module hashes. Sixteen checks covered the exact frame and source just before microsecond and nanosecond expiry, both equality denials, the original cutoff, effective-key separation, exact clock types, rejection of foreign mapping keys without invoking comparisons, bounded Unicode/depth/EOF/source integrity errors and keyless default denial with imports of held runtime packages blocked.
- `git diff --check` returned exit code 0 before this receipt was added.

Real malware scanning, native PDFium, actual inspection of sealed read-only handles, live revocation and atomic release, production process-tree teardown, publication timing, retention and curriculum extraction fidelity remain untested. The signed fixture and new subprocess tests exercise authored inputs. DEV-010 and F3 remain open. [Runtime acceptance plan](worker-authority-acceptance-plan.md)
