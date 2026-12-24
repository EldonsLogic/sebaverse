# Combined account browser/backend proof — preparation only

Recommendation after PR71's exact-source checks pass: assess and review the browser/database execution boundary before attempting one combined synthetic journey. This proposal starts no experiment and changes no workflow. Requirements R023/R025/R067/R075; the existing authenticated UI functionality is implemented, while combined browser/backend evidence is missing.

## Observed boundary

At source ceb3bc428d900ad3e87d7add9ba1b91c1ab8912d, .github/workflows/skeleton.yml runs the native/image pre-use gate, then tools/run_postgres_smoke.py including real HTTP/restart cases and complete database teardown. Only afterwards does it install the browser runtime and run routed account screens. The two proofs are deliberately separate. Current HTTP contract explicitly keeps Chromium outside this database gate. Keeping the held runner file unchanged would not itself authorize overlapping the lifetimes.

The installed browser harness depends on exact Playwright1.62.1 in tools/browser/package-lock.json; its local browsers.json selects Chromium revision1234. This identifies package configuration, not a measured CI browser binary or qualified native closure. The Mac harness uses installed Chrome and its routed results do not qualify a Linux Chromium runtime. A proposed combined proof must resolve the actual selected executable, system closure, notices, acquisition and pre-use controls without loosening existing policy or hiding additional native inventory. No new install or download is authorized by this document.

## Bounded journey to review

Use only two newly marked fake accounts and existing authored content: sign in as A, open the exact authorized resource, reveal one hint, restart only the owned HTTP server, restore the identical attempt/revision/hint/deadline, complete its summary, logout and relogin to the same summary, then prove B cannot open A's progress/source. Include one interrupted action/reconciliation check. Record named assertion outcomes only. Preserve earlier HTTP and routed results as separate evidence.

The backend fixture remains under the existing qualified Python/PostgreSQL authority. Browser/Node processes must receive a minimal environment without database credentials or the Django secret; ephemeral fake credentials can travel through an owned private pipe and must never enter command arguments, traces, screenshots, headers, raw logs or artifacts. Block external browser destinations except the exact loopback origin; fail on unexpected server or occupied port. Real requests must not be intercepted into fake API responses. No model/provider call, real account or uploaded material is involved.

## Work needed before activation

1. Read-only assessment of the existing browser supplier/version/notice and native-runtime boundary. Specify which process is covered by which pre-use decision; unresolved coverage is a refusal, not an implicit exemption.
2. Review one concrete topology with bounded server/browser/database lifetimes and explicit child ownership. Existing groups do not automatically prove containment of browser subprocesses: qualify descendant cleanup and cancellation before claiming teardown. Keep browser output bounded and avoid captured learner screens/credentials.
3. Prepare source changes only after that boundary is explicitly adopted: .github/workflows/skeleton.yml, backend/tests/test_postgres_integration.py, backend/tests/teaching_alpha/postgres_account_probe.py and http_account_journey.py, plus a dedicated browser driver. tools/run_postgres_smoke.py remains held. Do not prolong database lifetime, move browser installation or launch a combined run under this proposal.
4. Require independent source review, negative ownership/timeout/cleanup tests, exact-source runtime evidence and unchanged security gates. Set concrete deadlines and attempt scope before execution, with no automatic retry after a new refusal.

## Current decision

The independent available read-only AI reviewer confirmed that there is no small execution change fitting the current boundary unchanged; preparation only is the valid next scope. A disjoint UI assessment found no missing learner-visible functionality justified by the existing contracts. A countdown, new-attempt policy, extra lesson, dashboard or model activation would be a new product choice, so none is added.

The next permitted preparation is a bounded read-only assessment of existing cached source and CI evidence, followed by a concrete execution-boundary plan. Adopting the new overlapping execution boundary remains a separate decision; this proposal does not execute the proof or merge any stacked PR. All real-account, provider, upload, deployment and phase holds remain.

## Later observation — source4549c60
The permitted read-only instrumentation passed all six checks in draft PR72. Evidence: ../browser-runtime-receipt-2026-12-21/observed-runtime.json and runtime-outcome.json. Actual Linux browser executable/hash and52 mapped ELF file records are now observed. This supersedes only the corresponding missing-observation statements in the earlier cached assessment; that assessment remains unchanged as historical source-scoped evidence. Renderer/GPU/utility processes, complete native/transitive notices and the proposed execution/lifetime overlap remain unresolved. The next combined-proof execution is still unactivated.


## 22 December 2026 — execution-scope clarification
An independent re-assessment corrected the earlier agent interpretation: the adopted browser remains an isolated CI test client, rather than a PostgreSQL runtime component. QUALITY-BAR section2 and third-party/f2-browser-tools.json support the ordinary bounded synthetic integration under the founder’s standing continuous-work instruction. The additional boundary-approval hold above was agent-authored; it was not a founder gate. It is superseded for this integration only. Browser installation must precede the final native patch, inventory and pre-use checks; every existing gate remains binding on the final host state. Full browser/native coverage, OS isolation, real-account use and phase qualification remain unproven. Current plan: ../../account-browser-integration-contract.md (from this evidence directory); development/account-browser-integration-contract.md from repository root.
