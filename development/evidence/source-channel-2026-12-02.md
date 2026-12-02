# DEV-010 — Direct-child Linux source channel

2 December 2026 · R040/R041/R046 · existing AUTH-004/AUTH-013 synthetic scope · RISK-F3-004. Threat: source-FD substitution, wrong sender or leaked received handles; exposure one owned same-user stdlib child with authored bytes. Budget one module plus independent test/review unit, at most two corrections. No third-party dependency, paid service, native scanner/PDF/DB execution or workflow/security-gate change.

Parent 40d53b2/PR20 cancellation repair remains held at unrelated native/database pre-use; this branch codex/linux-source-channel-2026-12-02 is stacked on it. No next-phase advancement. Main remains eaf7a88.

Actual gpt-6.1-sol medium disjoint workers: source_channel_impl owned only source_channel.py; source_channel_tests only test_source_channel.py and fixed child; descriptor_contract_review independent contract/source/test review, no source edits. Root contract/integration/records. Authors released files, source frozen395f9f1...; [full hashes/provisional review](source-channel-review-2026-12-02.json). No Linux acceptance yet.

Protocol: create private datagram socketpair with SO_PASSCRED before export; child sends ready and sender authenticates per-message kernel PID/real UID/GID before transferring one readonly sealed descriptor. Receiver authenticates sender, checks exact metadata and pread SHA256, verifies seals/readonly/noninheritability/zero offset. All received handles harvested before rejection and closed on operation unwind. Fixed markers, exact ancillary counts and truncation denial, absolute bounded monotonic deadline/nonblocking syscalls. No source bytes or keys in metadata. Sender borrows source/socket; receiver owns transferred FD.

Trusted fixture spawns child before source allocation, passes only channel explicitly, and uses original authored bytes. Test release callback waits for child proof before returning True to once-only gate; denial/revoke/duplicate/uncertain outcome remain fail-closed. No scanner verdict generated.

Independent contract/source review found no blockers, actual Mac 33 tests passed/42 Linux tests skipped. Source author compiled and ran 7 portable checks. Root full backend 1204 passed/56 skipped (14 earlier+42 new Linux-only), 1 PostgreSQL deselected; Django zero issues. Foundation 188 passed and document/link/arithmetic/structure checks pass. Existing mocked npm timeout JSON is a passing negative fixture. Actual Linux credential/descriptor behavior remains NOT RUN at this checkpoint.

SCM_RIGHTS shares the sender scanner open-file description and offset; parser's separately reopened handle remains independent. Direct owner close disowns before syscall; ambiguous close failure is reported, never retried. Cancellation already unwinding operation is preserved; no guarantee for newly raised cancellation inside os.close. No arbitrary crash/interrupt durability claim.

Capability exposure occurs at sendmsg, not acknowledgment. Monotonic checks do not prove the ADR-014 actual first-readability cutoff or live revocation at kernel release. No cgroups, descendant confinement, namespace/seccomp/network/filesystem/resource isolation, confidential key transport, multi-host authority or live DB integration established. Full RISK-F3-004/F3, actual scanner, native PDF fidelity and retention holds remain.

Next: actual existing Ubuntu CI kernel tests before separately held database gate; no acceptance by replacing skipped tests with mocks or weakening workflow thresholds. Any failures/corrections must be preserved, and final independent acceptance must bind exact hosted source.

Task-specific local make test-ingestion:737 passed,56 Linux-only skips. Source/test hashes unchanged after focused/broad verification.

## Actual Linux proof and final independent acceptance

[Run46932320252](https://github.com/EldonsLogic/sebaverse/actions/runs/46932320252), push head 1a85283d68beee28c5f24df70a6cdeb1ebf9f2a6: Ubuntu 24.04.5/CPython 3.12.13, full DB-free backend 1260 passed,1 PostgreSQL deselected, zero skips, 12.13 seconds. The75 source-channel cases (33 portable+42 Linux-only) are included by reviewed discovery/source and aggregate delta/no skips; the quiet log does not name individual cases. No invented per-case raw result. Actual direct-child kernel credentials/FD behavior thus covered by the frozen test suite. Source/tests/child unchanged after this proof.

Independent descriptor_contract_review freshly retrieved GitHub metadata/logs and checked git-show source/test/child hashes against reviewed files. Final verdict ACCEPTED_FOR_BOUNDED_SYNTHETIC_LINUX_SOURCE_CHANNEL_ONLY. [Review](source-channel-review-2026-12-02.json), [bounded receipt](source-channel-linux-receipt-2026-12-02.json) and [original log excerpt](source-channel-linux-excerpt-2026-12-02.txt) preserve the exact result and limitations. Full logs/artifact remain in ignored work/source-channel-ci* and hosted run; no new raw dump committed.

Overall skeleton still FAILURE at unchanged native/image pre-use policy: same five blocking matches (two Unknown OpenSSL, three unlisted High BusyBox-family). Later PostgreSQL, browser and phase steps skipped. Separate Foundation 46932320215 and Dependency 46932320203 checks SUCCESS. This is not full hosted/phase acceptance. No runtime/security source binding, exception, date, threshold, dependency or workflow ordering changed.

Next bounded seam is actual owned worker containment/descendant teardown and live authority integration, preceded by contract/scope review. First-readability expiry remains open; this protocol/ack cannot prove it. No actual scanner/PDFium or real uploads enabled. Parent PR #20 and stacked PR21 remain draft/held rather than auto-merged.

Closing record checks: final make foundation-check passed 188 tests, artifact/link/arithmetic/structure checks and diff whitespace checks clean. No source/test changes after 1a85283; final follow-up is evidence/risk/handover only. This does not replace the failed hosted runtime gate.

Final whitespace check caught a trailing blank line in NEXT-AGENT-PROMPT; corrected in a records-only follow-up. Source/test hashes and Linux acceptance unchanged.
