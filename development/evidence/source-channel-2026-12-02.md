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
