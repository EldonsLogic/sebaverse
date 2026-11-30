# Independent review of trusted Linux sealed source

30 November 2026 · DEV-010 · R039/R040/R041/R046 · `/root/launcher_review`. Reviewed the approved synthetic prerequisite for two independently opened read-only views of one immutable source. [Contract](../../workers/parser/sealed-source-contract.md) · [ADR-014](../../architecture/adr/ADR-014-minimal-digital-pdf-poc.md)

## Source review

- Accepted the contract before implementation, with both reopened views checked against the creator while it is still open, a test that advances one view and verifies the other remains at offset zero, and serialized borrowing and closing by the trusted caller.
- The module validates exact bounded source bytes and their digest before allocating a Linux memory file. It seals that file, verifies each separately opened view's identity, size, seals, access, initial offset and noninheritability, measures sealed content with positional reads, and closes the creator before returning. The cleanup path attempts all acquired descriptors and never retries the numeric ID of an ambiguously closed descriptor. The owner invalidates its properties before closing. [Source](../../workers/parser/sealed_source.py)
- Linux tests exercise the actual kernel's independent offsets, readonly views and denial of write, resize, seal changes and shared writable mappings through a controlled read/write alias. Injected failures cover partial and zero writes, sealing, reopen, changed identity or offset, measured hash mismatch and ambiguous closes. The Linux marker skips only on other platforms, so missing expected features on the intended host would fail its positive tests. [Tests](../../backend/tests/ingestion/test_sealed_source.py)

## Reviewed snapshot and local checks

The local working tree was based on `f94b7f03fc49f37ec9e4fa18d8ef3b0676151edc`. Both authors released their files before the local independent suite. Darwin, Python 3.12.13.

| File | SHA-256 |
| --- | --- |
| `workers/parser/sealed-source-contract.md` | `e41d3b104dada3e3278141a8b02918da46b064510656f651e6990d4a286f50f4` |
| `workers/parser/sealed_source.py` | `b2dd3cbe52433a203d5a1c1836f7555063ede25c5541a5ffb190049c52dcf3b8` |
| `backend/tests/ingestion/test_sealed_source.py` | `2d98623f776d6c78453729bd787224b3d137159833d61e1208ea6d8bfcfcde7f` |

- `SEBAVERSE_ENV=local DJANGO_DEBUG=1 backend/.venv/bin/python -m pytest backend/tests/ingestion/test_sealed_source.py backend/tests/ingestion/test_launcher_preflight.py backend/tests/ingestion/test_keyless_pdf.py backend/tests/ingestion/test_digital_pdf.py backend/tests/ingestion/test_input_transport.py -q` returned exit code 0. The tests reported 231 passed and 14 Linux-only skipped in 1.59 seconds. These skips leave the Linux properties untested by this local suite.
- A separate inline probe using `PYTHONPATH=backend:. backend/.venv/bin/python -` returned exit code 0. It verified the public argument shape and fixed unsupported-platform denial with `fcntl` and held runtime imports blocked. `git diff --check` returned exit code 0 before this receipt was added.

Hosted Linux evidence and final verdict pending. Descriptor delivery, live revocation or expiry at actual release, process isolation and teardown, scanner/native parsing, retention, curriculum fidelity and F3 exit remain separate qualification work.
