# Active handoff — scanner A3 failed assertion, 5 December 2026

Branch codex/scanner-a3-test-signatures-prep-2026-12-05 (stacked on PR 34/33/32 branches). A3 run 47562863991 failed (consumed ref codex/scanner-a3-authorized-20261205 @ 1aa7682). No source ownership held, no agents running. Evidence preserved in development/evidence/scanner-a3-run-47562863991/. Not run: any re-run; sibling 'Local skeleton phase checks' on the A3 SHA had not concluded when last checked. Do not rerun, push to any consumed ref, fetch definitions, or change the mapper without AUTH-036. Next action: founder decision among re-run (mapper fix: limit alert => incomplete even when summary counts infected), accept as partial, or defer.

## AUTH-036 checkpoint — 5 December 2026 (A3 re-run activated)
Founder authorized AUTH-036. Mapper fix (limit alert counted as infected -> incomplete) + 5 tests; independent preparation review ACCEPT WITH CORRECTIONS, correction applied ([review](evidence/scanner-a3-rerun-preparation-review-2026-12-05.md)). Exactly one push of the activation commit to `codex/scanner-a3-authorized-20261205-r2`; one CI attempt, NO retry. Next: record outcome in `development/evidence/scanner-a3-run-<id>.md`, APPROVALS, CURRENT-STATE, WORK-LOG; independent post-run review. Scanner remains NOT qualified; approved-assets.json empty; F3 held.

## AUTH-036 outcome — 5 December 2026
Run 47572788335 (commit 543c253) success, 10/10, independent verdict ACCEPT WITH CORRECTIONS ([record](evidence/scanner-a3-run-47572788335.md)). Scanner still NOT qualified; approved-assets.json empty; F3 held. No native budget remains. Next unit (software only, needs no new authorization): typed scan verdicts replacing the dict in `record_clean_scan` and removal of caller-supplied `assets` (see runtime-bypass-audit), binding the scan command line. Founder decisions still open: official definitions rights, glibc PDF worker base, Rust crate inventory, isolation qualification, R039 fidelity.

## Typed scan verdict checkpoint — 5 December 2026
Branch `codex/ingestion-typed-scan-verdict-2026-12-05` (stacked on the A3 branch): typed `ScanVerdict`, bridge refuses dict verdicts ([record](evidence/ingestion-typed-scan-verdict-2026-12-05.md)). Local: 10 pure tests pass; backend pytest/PostgreSQL probe NOT run locally (CI first). Next: read CI on this branch, fix from actual logs; then finding 1 (remove caller-supplied assets) as its own CI cycle.

CI for typed verdict (PR 36): green; probe wrapper not executed, edits to postgres_probe.py unverified by execution.

## Server-owned assets checkpoint — 6 December 2026
Branch `codex/ingestion-server-owned-assets-2026-12-06` (stacked on typed-verdict branch): `assets` parameter removed from process/process_upload; registry is `service.RUNTIME_ASSETS` ([record](evidence/ingestion-server-owned-assets-2026-12-06.md)). Local: AST test passes; backend pytest and probe NOT run locally. Next: read CI from logs.

CI for server-owned assets (PR 37, df3f59e): green; probe wrapper not executed.

## Verdict digest binding checkpoint — 6 December 2026
Branch `codex/ingestion-verdict-digest-binding-2026-12-06` (stacked on PR 37): `_process` and the bridge require a typed verdict pinned by registry digests ([record](evidence/ingestion-verdict-digest-binding-2026-12-06.md)). Local: AST guard passes; backend pytest/probe NOT run locally. Next: CI logs, review.

CI for verdict digest binding (PR 38, ec730d8): green; probe wrapper not executed.

## Legacy process removal checkpoint — 6 December 2026
Branch `codex/ingestion-remove-legacy-process-2026-12-06` (stacked on PR 38): public `service.process` removed; test-only `legacy_runner` ([record](evidence/ingestion-remove-legacy-process-2026-12-06.md)). Local: AST guard passes; backend pytest/probe NOT run locally. Next: CI logs, review.

CI for legacy process removal (PR 39, 6a5e2a6): green; probe wrapper not executed.

## PDF worker glibc base proposal — 6 December 2026
Branch `codex/pdf-worker-glibc-base-proposal-2026-12-06` (stacked on PR 39): proposal only, independently reviewed ACCEPT WITH CORRECTIONS ([record](evidence/pdf-worker-glibc-base-proposal-2026-12-06.md)). Awaiting three founder answers (authorize P1 read-only, distro/suite, scripts B1a vs B1b). Nothing downloaded, installed or executed.
