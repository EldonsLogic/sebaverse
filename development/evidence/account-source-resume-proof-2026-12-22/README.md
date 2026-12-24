# Existing authorized source across saved-lesson resume

Source is reviewed and tested locally; final-source live CI remains pending. This verifies the existing source panel in the real authenticated saved-progress journey. It adds no content, UI or business behavior. Scoped DEV-013/DEV-014, R023/R025/R041/R067/R075; contract: ../../account-source-resume-proof-contract.md.

A opens the original authorized source before the first hint and after restart. Payload text must match the original explanation, version1 and original-authored provenance; title/text/localized version must be visible in the panel. The response remains identical after restart. Independent practice exposes no source control and directA source access must return exact403 source_denied with the full state/revision unchanged. B’s existing404 source/state denial remains. A fifth fixed receipt check is mandatory across all validators; prior four-check evidence stays historical. No source payload enters receipts.

Root owns the journey and receipt integration. A disjoint worker authored hermetic test additions. Independent AI review caught and corrected a nonexistent lesson-view version assumption; source response and existing server DB version checks now provide the binding. Final review found no remaining source blocker. Local checks:439 teaching-alpha tests passed;93 browser-protocol tests passed. Exact hashes and unchanged-file checks are in local-result.json.

The existing workflow, held runner, backend source policy, lesson, UI, Node pin, dependencies and deadlines remain unchanged. Actual runtime acceptance requires exact-source ordinary CI. PR76 source31cc8b6 is the accepted six-check baseline; its closing99edd4c records are inherited here. The earlier2bd83d6 intermittent failure remains unexplained and preserved. No provider call, host database/model installation, real account, merge, deployment or phase approval.


## First runtime outcome and bounded second candidate
Sourceb5e9f04 produced a mixed result: push51105155131 failed at browser_journey:node_journey_summary (two PostgreSQL passes, one failure in50.94seconds), while PR51105272189 passed the entire journey and required fifth source check. Overall5/6: not accepted. first-runtime-outcome.json preserves receipt hashes/outcomes. Independent review found no demonstrated source-policy or timing defect; the summary label was insufficiently precise.

Diagnostic-only candidate2 adds nine fixed substeps across first answer, practice opening, source hiding/denial, unchanged state, practice answer, summary rendering, logout and relogin. API/DOM assertions, timeouts, source policy, workflow and gates are unchanged. Offline448 teaching-alpha tests and108 protocol tests passed. Independent review accepted one ordinary candidate2 CI round within the unit budget; if it fails, stop with the exact substep and options rather than make a third speculative correction. Exact hashes: substep-diagnostics.json.


## 23 December — second runtime result held; local summary boundary checkpoint
Source52cfdff again produced5/6green: push51319704185 passed the complete five-check journey (PostgreSQL3tests/67.51seconds), while PR51319715494 failed at node_journey_summary_render (two passes, one failure/43.65seconds). Both results and receipt hashes are preserved in second-runtime-outcome.json. The code position places the failure after the source-denial/full-state checks; it does not establish which summary assertion failed. No source-policy or timing defect is established. Live attempts stop at the unit budget.

A reviewed local-only checkpoint separates summary response, payload, DOM readiness, support and row assertions, including distinct relogin rows. Offline457 alpha and126 protocol tests passed. No assertion/deadline/policy/runner/pin change or live attempt followed. Exact source hashes: summary-boundary-offline.json. The next concrete founder choice is summary-boundary-decision.md; recommend one bounded diagnostic push to the existing PR77 branch, or keep it held.

## 23 December 2026 — PR77 diagnostic outcome

The authorized push of ef81dad152730de15d0ab05c455f9e70d77fc5a5 completed with four of six checks green. Push 51328954789 stopped at `restart:node_journey_hint` before the browser requested restart. PR 51328967924 stopped at `browser_journey:node_journey_summary_practice_open` after restart while opening practice. Neither reached summary or produced a browser success receipt. Both passed the native gate and scoped database teardown. Each reported 2 PostgreSQL passes and 1 failure. Later browser suites were skipped. No manual rerun.

Independent AI outcome review (source_resume_failure_review) confirmed the held verdict. The two paths share response handling but the cause is unresolved. Next recommended step is offline testing of fixed failure categories across interactions, preserving all assertions, privacy controls and deadlines. Keep further live attempts, merges and phase changes held. Evidence in development/evidence/account-source-resume-proof-2026-12-22/summary-boundary-outcome.json.

Offline observation on the same library using Node 24.22.3 and a temporary copy of the synthetic harness in work/account-browser-integration/summary-faults.mjs. At actions 2, 4 and 6 inject one click rejection, missing response, HTTP 503, invalid content type, failed body read or malformed JSON per run. Each group of six collapses to one label (hint, summary_practice_open or summary_response respectively). A failed question wait at action 4 also maps to summary_practice_open. A failed summary wait at action 6 maps to summary_dom_wait. All 20 injected failures and three healthy controls matched those expectations. This demonstrates ambiguity in reporting only. No live cause or correction is established. These observations followed the outcome review.

## 23 December — shared operation diagnostics

The founder authorized offline verification and one diagnostic push to PR77. Open, source, hint, practice and summary interactions now distinguish click, missing response, status, content type, body read, byte bound and decoding failures. Hint setup and practice rendering have separate stages. Only exact fixed names reach the parent.

On the candidate over 4916a72, 500 teaching-alpha tests and 196 Node protocol tests passed locally, including 24 injected action failures across hint, practice and summary. A separate AI reviewer accepted the diagnostic changes. The synthetic tests establish error classification. Assertions, deadlines, app behavior and workflows are unchanged. No manual retry.

## 23 December — PR77 operation diagnostics

One approved push of ce878df3758e9657c0f6d35a5d8afae11f63c66f finished with four of six checks green. The [push run](https://github.com/EldonsLogic/sebaverse/actions/runs/51394218276) stopped at `node_journey_hint_body` before restart (two PostgreSQL tests passed, one failed in 46.24s). The [PR run](https://github.com/EldonsLogic/sebaverse/actions/runs/51394229601) stopped at `node_journey_practice_body` after restart (two passed, one failed in 66.53s).

Both matched the action POST, HTTP 200 and JSON content type. The test failed at the Playwright response body read before size, decoding or content assertions. Neither reached summary. The underlying cause and learner-visible effect remain unknown. Both native gates and scoped database teardown passed. Neither produced a browser success receipt. Subsequent browser suites were skipped. Independent AI review confirmed the common failure boundary. PR77 stays draft. No retry.

See operation-outcome.json for receipt hashes and check IDs.

### Recommended next decision

Authorize one test-only repair and one ordinary push after offline tests and independent review. Preserve the original action payload check by capturing a bounded copy of the matching fetch response in the browser before returning the original response to the app. Limit capture to the expected same-origin action POST, reject ambiguous or absent matches, keep the existing byte limit, deadlines, decoding, UI and persistence checks, and discard the copy after use. No duplicate actions or fallback. The risk is that browser instrumentation changes timing. Verify cleanup and failure paths offline first. Stop after that CI result.

A read-only state request instead would cost one additional request per action and prove persisted state, with weaker evidence for the original response. Holding PR77 costs no further CI and leaves the end-to-end proof open.

## 23 December — test-only action capture

The founder authorized one repair candidate and one ordinary push. A failed browser body read obstructs synthetic restart verification. For hint, practice and summary, the browser test observes the exact action POST and reads a bounded clone of the original response. The app receives the original promise. Duplicate or missing matches fail. Existing status, type, 16 KiB, decoding, view, source, restart and owner checks remain. The handle is closed and disposed after each action. No POST replay or substitute state read. Fetch instrumentation may affect timing.

Root owned the library and native stream tests. A separate worker adapted journey mocks. Independent AI review accepted the change. Offline on Node 24.22.3, 203 tests passed across action-capture and both combined-account-journey suites. The 500 teaching-alpha tests passed. Local Chrome with all page traffic intercepted verified identical response bytes, one request per action and fetch restoration three times using synthetic fixtures. The scratch check used the existing tools/browser Playwright installation after a repository-root import found none. Actual PostgreSQL verification depends on CI.

## 23 December — PR77 saved fractions journey verified

Commit `4f9ce499754daf6de75c220a210d4172cd825d48` passed all six checks with one push and no manual retry. The [push](https://github.com/EldonsLogic/sebaverse/actions/runs/51396482126) and [PR](https://github.com/EldonsLogic/sebaverse/actions/runs/51396496092) each passed three PostgreSQL tests (73.50s and 72.45s respectively). Each database-free suite reported 2375 passed, one skipped and three deselected.

The four receipt files match byte for byte between runs. They cover 29 synthetic account cases, including four HTTP checks and five browser checks. The fractions lesson preserved its hint, view and deadline across restart and summary across sign-in. The authorized source matched before and after restart. Independent practice denied access without changing state. The second account was denied access. Scoped teardown passed. No provider calls.

Independent AI outcome review accepted this bounded recovery proof. The underlying cause of prior browser body-read errors remains unknown. The repair changes test observation only. PR77 remains draft with its existing base. All earlier failures and qualification holds remain recorded.

See capture-outcome.json for matching receipt hashes and check IDs.
