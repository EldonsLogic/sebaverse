# Independent verification of hosted Linux sealed-source proof

30 November 2026 · DEV-010 · R039/R040/R041/R046 · Reviewer `/root/linux_verification`. Scope: read-only source/test and completed CI evidence inspection; no product execution, source changes, native assets, commit or push. Threat: mutable or drifting source bytes between future engines; current exposure is authored synthetic bytes in one trusted process. Budget: one bounded verification receipt.

**Verdict: accepted only for the contract's trusted-process immutable backing and independent read-only offsets prerequisite at the exact snapshot below.** This does not accept DEV-010 or F3 as complete.

The earlier reviewer `/root/launcher_review` completed the [source review and Darwin checks](sealed-source-review-2026-11-30.md), but did not complete its pending Linux review. This receipt is a separate review of the actual completed hosted result, not a retroactive attribution of that work to the earlier reviewer.

## Exact hosted evidence

- Independently read GitHub metadata using `gh run view 46424436102 --repo EldonsLogic/sebaverse --json headSha,status,conclusion,event,name,url,jobs`, then retrieved its log with `--log`. Both reads succeeded after the initial restricted-network metadata attempt failed. No workflow was dispatched.
- [Run 46424436102](https://github.com/EldonsLogic/sebaverse/actions/runs/46424436102) is the completed successful push run of `Local skeleton phase checks`, with head `7fb15b099ba9e648d9269ef12b139c9951ecf3a6`. [Job 141867652572](https://github.com/EldonsLogic/sebaverse/actions/runs/46424436102/job/141867652572) completed successfully at `2026-11-30T13:06:35Z`.
- Its log records checkout of that exact SHA, Ubuntu **24.04.5 LTS**, runner image `ubuntu-24.04` version `20261122.23.1`, and CPython **3.12.13**. See log lines 11–20, 100–114 and 150–166.
- The existing workflow's `Compile web and test DB-free API/config boundaries` step invokes `SEBAVERSE_ENV=local DJANGO_DEBUG=1 backend/.venv/bin/python -m pytest backend/tests -q -k 'not postgres_integration'`. It reports **993 passed, 1 deselected in 11.01s**, with no skips (log lines 294 and 487–501). The deselected integration test is outside this DB-free run. This summary is observed hosted evidence, not a newly run local suite.
- Retrieved raw log remains ignored scratch at `work/sealed-source-linux-independent-46424436102.log`, SHA-256 `a546261b9be3179adb3946859dcc32b1548d02a8b4b6e3490ed8482224cf5ec1`. The hosted links are the durable primary evidence; this file is not committed.

## Snapshot and assertion review

The checked-out contract/source/tests match the earlier review hashes. `git diff` against the hosted SHA for all three files was empty; source and test hashes were also recomputed directly from the commit objects.

| File | SHA-256 |
| --- | --- |
| `workers/parser/sealed-source-contract.md` | `e41d3b104dada3e3278141a8b02918da46b064510656f651e6990d4a286f50f4` |
| `workers/parser/sealed_source.py` | `b2dd3cbe52433a203d5a1c1836f7555063ede25c5541a5ffb190049c52dcf3b8` |
| `backend/tests/ingestion/test_sealed_source.py` | `2d98623f776d6c78453729bd787224b3d137159833d61e1208ea6d8bfcfcde7f` |

Inspected the actual [test assertions](../../backend/tests/ingestion/test_sealed_source.py), [implementation](../../workers/parser/sealed_source.py), [contract](../../workers/parser/sealed-source-contract.md), workflow selection and shared test fixtures. The file has 25 parametrized cases: 11 platform-independent refusals and 14 Linux-only kernel/fault cases. The Linux-only marker skips exclusively when `sys.platform != "linux"`; missing Linux features are tested as explicit failures/denials, not feature-detection skips. No case name matches the PostgreSQL exclusion, and no collection filter or fixture in the inspected shared setup suppresses these cases. The hosted aggregate log is quiet rather than per-node evidence; inclusion of these 25 cases follows from the exact checked-out test source, ordinary discovery and command, and the all-pass/no-skip result.

The independent-offset test verifies both views against the recorded creator device/inode, checks creator closure, read-only access, noninheritability, all four seals and initial zero offsets. It advances the scanner view, asserts the parser offset remains zero, and reads identical complete bytes from both. A controlled read/write alias verifies real kernel denial of writes, grow, shrink, seal modification and shared writable mapping while preserving bytes. The remaining Linux cases verify exact-cap/short-write completion, unavailable prerequisites, injected write/seal/reopen/identity/offset/hash failures, descriptor closure and ambiguous-close ownership invalidation. These assertions support the bounded verdict; they do not demonstrate adversarial process isolation or live authorization.

## Limits and integration handoff

Descriptor transfer/inheritance, live release/expiry/revocation fencing, one-use claims, key provisioning, actual malware scanner qualification, native parser execution, worker isolation/teardown, retention/cleanup settlement, and Arabic/bilingual/layout/math/table/diagram fidelity remain open. Private uploads are not enabled by this receipt. F3 required exit tests and thresholds remain unchanged and unpassed; no phase transition is authorized.

Only this new receipt is owned by this reviewer. No source or tests changed after the hosted test during this review. The integrating owner must update current-state/handoff records and run the required documentation/foundation checks against its final combined documentation snapshot; those checks were not rerun by this read-only verifier and must not be attributed to it.
