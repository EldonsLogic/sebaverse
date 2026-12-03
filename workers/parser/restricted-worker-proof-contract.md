# Restricted worker and sealed-source composition — preparation contract

3 December 2026. DEV-010; R040 and R046, supporting R037/R038/R041. This is a proposed synthetic experiment, not a qualified runtime or permission to execute it. Prior AUTH-024 is consumed. Existing source-channel and cgroup proof results remain scoped to their recorded sources.

Threat and budget: a future hostile parser could read supervisor resources, escape lifecycle cleanup or receive an unauthorized source. This stage uses only original synthetic bytes and exposes no learner. Budget: one combined preparation, independent review and at most two correction cycles; no new dependency, native scanner/parser, paid service or security exception. Stop at unresolved lifecycle assumptions rather than inventing evidence.

## Proposed boundary

Use the existing systemd 255 manager to create two simultaneous independently named DynamicUser services. Require generated usernames absent before launch, distinct nonzero live identities, neither the supervisor identity. No custom privileged Python launcher. Delegate=no; no worker cgroup delegation. Pass the existing AF_UNIX datagram socket endpoint as stdin using systemd-run --pipe, without PTY or a byte relay. Reuse source_channel.py without changing its authenticated SCM_RIGHTS/SCM_CREDENTIALS protocol. The systemd-run launcher PID is not the worker PID; PID 1 owns worker reaping.

Stage only an explicitly enumerated, hashed original worker/import closure as root-owned read-only data. Do not execute checkout Python as root, import research code, install packages or expose broad repository access. Preparation must enumerate that closure before implementation. Candidate controls include NoNewPrivileges, empty capability sets, ProtectControlGroups, ProtectSystem, ProtectHome, private networking, denied new network sockets, namespace restrictions and fixed task/memory/time ceilings. Requested properties are not evidence of enforcement.

Bind expected worker credentials to trusted unit MainPID, live /proc process identity and cgroup, and process start-time or pidfd against reuse. NSS/configured identity is corroboration, not proof of actual running credentials. Authenticate per-message SCM_CREDENTIALS; socketpair SO_PEERCRED describes its creator and is unsuitable for this binding. Validate all real/effective/saved/filesystem IDs, groups, capabilities and NoNewPrivs before releasing bytes. Keep both units alive while proving unequal identities.

## Source handoff acceptance

Only fixed synthetic source metadata may appear in launch arguments. If the source is created before manager launch, require close-on-exec, close_fds, no source FD in launch pass-through, and child inspection proving no matching source device/inode inherited before transfer. This differs from the earlier direct-child after-spawn allocation and needs explicit independent acceptance; it is not an already proven equivalent.

Retain every existing seal, independently reopened O_RDONLY reader, exact identity/hash checks and bounded deadline. Mode 0400 owned by the supervisor is an additional candidate restriction, not a replacement for seals. Test denied write/reopen/permission upgrade by the separate worker identity. Prove the actual FD0 channel survives manager activation and authenticates against trusted peer data before building further composition. No silent transport fallback.

Before source release, require denied access to an original supervisor-private canary, staged code writes and owned cgroup control write opens, manager API/socket access, source access via supervisor /proc paths, namespace/mount escapes, plus denied IPv4/IPv6 socket creation without contacting any address. Unexpected access is failure and triggers exact owned-unit cleanup. Do not attempt hostwide migration or probe unrelated processes. Worker self-reported facts alone cannot authorize release.

## Cleanup design finding and unresolved acceptance

Independent read-only review found that systemd 255 prunes cgroups on SERVICE_EXITED even with RemainAfterExit. Therefore RemainAfterExit does not guarantee a retained empty cgroup.events file. Do not implement or claim a post-kill populated=0 observation based on that assumption.

Manager stop/kill may target only the exact exclusively created units. Proposed cases are normal completion, direct worker exit with a setsid descendant retaining the source, cancellation and timeout, with a simultaneously live unaffected sibling. Distinguish manager-confirmed process termination, cgroup disappearance and launcher reaping from the earlier delegated proof of cgroup.kill plus populated=0. The next implementation review must select a supported observable cleanup invariant and its failure paths; absence of a cgroup alone is not a substitute for that decision. Controller-death recovery remains out of scope and open.

Candidate resolution from the lifecycle review: explicitly start a unique manager-owned parent slice for each worker, containing only that exact service, with the supervisor outside it. Stop the service with KillMode=control-group, SendSIGKILL and bounded TimeoutStopSec; observe recursive populated=0 on the still-active parent slice, then stop that exact slice and verify removal. Missing/unreadable events before observed zero fails. Never manually remove systemd-owned directories. This is a proposal requiring implementation review and actual qualification; adding slices expands the future run scope and grants no current privilege.

Primary evidence: [systemd v255 service.c pruning](https://github.com/systemd/systemd/blob/v255/src/core/service.c#L1147-L1150), [v255 slice lifecycle](https://github.com/systemd/systemd/blob/v255/src/core/slice.c#L208-L234), [v255 unchanged standard descriptors](https://www.freedesktop.org/software/systemd/man/255/systemd-run.html#--pipe), [recursive populated semantics](https://www.kernel.org/doc/html/latest/admin-guide/cgroup-v2.html#un-populated-notification). These are upstream implementation/documentation evidence, not local test results.

## Implemented preparation scope

Original controller and child are in `tools/proofs/restricted_worker.py` and `restricted_worker_child.py`; portable tests are in `tools/tests/test_restricted_worker.py`. The separate workflow is `.github/workflows/restricted-worker-proof.yml`. Preparation uses the proposed active parent slices and explicitly requested systemd controls, keeping Python nonroot and staging only the ten listed original import files plus the child. Parent manager calls are bounded and use exact run-bound names. A failed identity check cannot release a source; both concurrent identities are compared before initial release.

Worker probes require only standard descriptors before transfer, deny own/parent/sibling control write opens without writing anything, and exercise manager/socket/IP/namespace/mount/source upgrade denials. These are checks by an original authored fixture plus trusted manager/process observations; they are not a malicious-parser proof. The cancellation case injects an explicit fixture cancellation while the worker holds its source; arbitrary controller death is not exercised. Interrupted cleanup attempts remaining resources but fails the experiment. Active-slice events, FD0 passage and DynamicUser behavior are still NOT RUN.

## Next bounded action

Resolve manager cleanup observation and trust boundaries, then implement a minimal original fixture plus portable negative tests and a separate exact-trigger workflow. Review concrete source and workflow before seeking one new scoped privileged-run decision. Never edit or push the used AUTH-024 trigger ref. Do not modify skeleton.yml, database security bindings, dependency pins, thresholds, review expiry or phase status. No actual run is authorized by this document.

Acceptance requires observed identity separation, denied controls, authenticated source transfer, bounded failure cleanup and unaffected sibling, all bound to exact source and actual Linux receipts with independent review. Portable mocks and document checks cannot satisfy kernel acceptance. F3, live revocation/first-readability, scanner assets, native PDF fidelity, full filesystem isolation and production suitability remain open.

## Independent design review

Actual agent identity_contract_review (gpt-6.1-sol, medium) accepted this as a design checkpoint only after reading the final contract. Executable preparation must protect every staging ancestor from replacement; enumerate interpreter, standard-library/native runtime and project import paths; disable writable import paths and environment injection. Bound every manager call and process/FD inspection. Define cleanup for partial startup, failed handoff and unreadable event files, accounting for both services/slices and launcher processes. Keep both identities alive during comparison and parent slices active until observed zero. No implementation or run approval is implied. Lifecycle source review was performed independently by identity_cleanup_design on the same model.
