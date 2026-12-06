# Current checkpoint — 5 December 2026 (scanner A3)

Branch `codex/scanner-a3-test-signatures-prep-2026-12-05`, stacked on the A2 branch (PR 34), PR 33 and the PR 32 branch (head 2e1027d, tested source acb14fc). A2: candidate image zero High/Critical/Unknown/KEV match build (run 47560170696 success). Terms: official ClamAV database commercial terms unclear; held. A3 (AUTH-035): one run, 47562863991, **failed** one assertion (over-limit file classified infected not incomplete); fail-closed property held (9 non-clean cases, zero parser releases; clean only for the authored clean PDF). First execution of the candidate scanner under restricted docker flags with authored test signatures only. Independent verdict FAILED_ASSERTION_FAIL_CLOSED_PROPERTY_HELD_NOT_ACCEPTED. Reserved ref consumed; nine consumed refs now listed in APPROVALS/WORK-LOG.

Scanner NOT qualified; approved-assets.json empty; F3 held. No official definitions. Decision needed: AUTH-036 re-run with mapper precedence fix, or accept as partial and wire typed verdicts into ingestion, or defer. Open audit findings (legacy process assets, dict clean-scan verdict) not implemented. No product tests run this session beyond helper suites (a3 60, alpine 54, postgres helper 43, fixtures 4) and document/foundation checks.


**AUTH-036 (5 Dec 2026):** A3 re-run `47572788335` succeeded 10/10 on authored data (commit 543c253); independent verdict ACCEPT WITH CORRECTIONS; scanner NOT qualified, approved-assets.json empty, F3 held. See development/evidence/scanner-a3-run-47572788335.md.


**Typed scan verdict (5 Dec 2026):** bridge refuses dict verdicts; see development/evidence/ingestion-typed-scan-verdict-2026-12-05.md. Backend tests CI-only.


**Server-owned assets (6 Dec 2026):** process/process_upload take no registry; see development/evidence/ingestion-server-owned-assets-2026-12-06.md.


**Verdict digest binding (6 Dec 2026):** see development/evidence/ingestion-verdict-digest-binding-2026-12-06.md.


**Legacy process removed (6 Dec 2026):** see development/evidence/ingestion-remove-legacy-process-2026-12-06.md.


**PDF worker glibc base (6 Dec 2026):** proposal only, awaiting founder answers; see development/evidence/pdf-worker-glibc-base-proposal-2026-12-06.md.
