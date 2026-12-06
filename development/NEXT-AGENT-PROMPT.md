# Continue Sebaverse after scanner A3

Use /Users/eldon/Documents/Sebaverse. Read AGENTS, CURRENT-STATE, QUALITY-BAR, ACTIVE-HANDOFF; verify Git/remote/PRs 32-34 and the A3 branch, then python3 tools/brief.py DEV-010. Read development/evidence/scanner-a3-run-47562863991.md. A3 failed one classification assertion; fail-closed property held. Do nothing native or re-run until the founder decides (AUTH-036). If re-run is authorized: fix tools/proofs/scanner_a3.py mapper precedence so Heuristics.Limits.Exceeded.* is incomplete even with Infected files: 1, add the replay and mixed tests, independent preparation review, new absent reserved ref, one push. Never reuse consumed refs; no official definitions; no held PR merges.


Update (AUTH-036): A3 re-run passed on authored data (run 47572788335); no native budget left. Next software unit: typed scan verdicts + remove caller-supplied assets + bind scan command line. Do not claim scanner qualified.


Update: typed ScanVerdict branch codex/ingestion-typed-scan-verdict-2026-12-05; check its CI first. Open: remove caller-supplied assets (finding 1), bind digests in bridge.

Update: branch codex/ingestion-server-owned-assets-2026-12-06 removes caller-supplied assets; check CI first. Open: in-process parser, inline scan dict in _process, legacy process skips gate.

Update: branch codex/ingestion-verdict-digest-binding-2026-12-06; check CI first. Open: scanner controller producing verdicts via from_run, in-process parser, legacy path skips gate.

Update: branch codex/ingestion-remove-legacy-process-2026-12-06; check CI first. Open: scanner controller via from_run, isolated parser worker wiring (held), probe unexecuted.

Update: glibc PDF base proposal at development/evidence/pdf-worker-glibc-base-proposal-2026-12-06.md; do NOT start P1 until the founder answers (P1 authorization, distro/suite, B1a vs B1b).
