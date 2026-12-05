# DEV-010 — Callable runtime bypass audit, 5 December 2026

Two independent read-only agents (sonnet, disjoint scopes: scanner/parser path; broker/publication/storage) audited branch `codex/registration-authority-fence-2026-12-05` at 2e1027d. No code was run or changed. Agent reports are evidence for review, not acceptance. Nothing under `backend/modules/ingestion` is reachable over HTTP (no views/urls/admin); no production caller of `process`/`process_upload` exists, only tests.

## Confirmed closed
Default empty `RuntimeAssets` returns `scanner_unavailable` with no scan; scanner exception/timeout/non-clean/wrong asset or hash/extra keys fail to `quarantined`; bridge parser claim requires registration and `clean_scan`; parser package imports no Django/psycopg and spawns with a minimal env and closed fds; `allocate`/`accept_bytes` are scope-bound; `finalize_manifest` is guarded by `_continue_dispatch`; storage reads bounded with `O_NOFOLLOW`.

## Open findings (none implemented in this checkpoint)
1. MEDIUM `service.py:215` `process()` and `authority_bridge.py:185` `process_upload()` accept a caller-supplied `assets` registry and caller-supplied scanner/parser objects; legacy `process` skips the release gate, deadline and claim registration. Parser runs in-process; page/output caps only apply after `parse()` returns. Publication stays fenced. Tests exercise only the permissive positive path. Fix candidate: drop the `assets` parameter in favour of a server-owned singleton and make legacy `process` test-only.
2. MEDIUM `authority_bridge.py:374` `record_clean_scan` takes a plain dict verdict rather than a controller-signed result; not cross-checked with the in-process scan.
3. MEDIUM (isolation, held) `process_guard.py:276` Popen applies no network namespace, seccomp or rlimits; isolation depends on a not-yet-qualified image.
4. MEDIUM legacy `withdraw`, `cleanup.run_batch` default and `run_consent_cleanup` do not invalidate the process-local gate, so an already-released worker is not cancelled (DB fence still blocks publication).
5. LOW: no definitions version/age in scan attestation; no enforced timeout on `scanner.scan`/`parser.parse` in `_process`; `resolve()` ignores approving reviewer's current grant; no DB CheckConstraint tying `private_ready` to evidence; unprotected-store crash can leave bytes undeleted; `run_batch(prepare_target=...)` accepts any callable; point-in-time recheck on `resolve`/`review_manifest`.

## Why no code fix was made here
The legacy path is used by many cases of the CI-only 90-case PostgreSQL wrapper and `test_dispatch_fence.py`; a signature change cannot be verified locally and needs a CI cycle. It does not advance functional ingestion, whose blocker is the absent qualified native scanner/parser. Findings 1 and 2 are the best next software unit once a scanner exists to attest to (they define how a real verdict must enter the gate); do not start them before the scanner decision.
