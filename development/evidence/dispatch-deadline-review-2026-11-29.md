# Independent dispatch deadline review

29 November 2026 · DEV-010 / AUTH-013 · R039/R040/R041/R046. Reviewer: actual agent `/root/authority_disposition`, independent of the module and test authors. Threat: stale dispatch timestamps admitting private-source work after its authority cutoff; this increment uses synthetic clocks only. Budget: one source review and focused test run.

**Verdict: accepted for the isolated offline arithmetic contract.** No blocking finding. This is not runtime qualification, a source-release guarantee, F3 acceptance or closure of RISK-F3-004.

Reviewed working-tree files against base HEAD `5f48128143034e6442763f162d64b054a4f8da91`:

| File | SHA-256 |
| --- | --- |
| `workers/parser/dispatch_deadline.py` | `95cb683d70e36e559c4bd8b9b44fb5eac893bda828bf6c0ae9d647f7a934060d` |
| `backend/tests/ingestion/test_dispatch_deadline.py` | `d18395ca8341c3b94864b8e6bac134415a0891ea14f4cc58a7a2713703acf0f0` |

The constructor validates trusted UTC and bounded integer monotonic samples, including direct construction. Its frozen derived expiry cannot be supplied as an initializer argument. The lifetime is fixed at issuance to the earlier of 120 seconds and the authority cutoff; bounded subtraction also avoids overflow near the datetime maximum. Required envelope expiries cannot exceed that original deadline. Stage-specific checks use the earliest applicable expiry and deny equality on both wall and monotonic budgets. Malformed inputs and samples preceding issuance are denied with bounded reason codes.

This helper is deliberately stateless. It does not detect a rollback relative to a previous sample, latch an earlier expiry denial, authenticate clocks/envelopes, or fence a supervisor epoch. Callers must own those duties. Wall rollback cannot restore elapsed monotonic budget when the supplied monotonic clock remains trustworthy. Neither a successful timestamp check nor a positive returned budget prevents a subsequent delayed descriptor enqueue or visible transaction commit. Those actual boundaries remain unqualified and disabled.

Independent check: `SEBAVERSE_ENV=local DJANGO_DEBUG=1 backend/.venv/bin/python -m pytest backend/tests/ingestion/test_dispatch_deadline.py -q` exited 0: **39 passed in 0.03 seconds**. `git diff --check` exited 0. Source search found no import or use in active backend modules or other parser modules. No native SDK, scanner, database, descriptor handoff, process isolation or actual Arabic extraction was tested by this review. Full integration and document validation remain root-owned.

The ADR-014 corrections were also inspected: role-specific envelope handling and a separate future keyless native-process interface now resolve the signed-fixture/engine boundary contradiction. Architecture-only adoption is accepted within existing scope; historical proposal/review evidence remains unchanged.
