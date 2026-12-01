# Continue Sebaverse from the current checkpoint

Open `/Users/eldon/Documents/Sebaverse`. Work in this existing repository, not a duplicate. Read `AGENTS.md`, `development/CURRENT-STATE.md`, `development/QUALITY-BAR.md`, and `development/ACTIVE-HANDOFF.md` first, then `development/START-HERE.md` and `development/HANDOVER.md` if unsure of any procedure. Reconcile actual Git status, branch, HEAD, remote, and PRs before edits; preserve others' work.

Current handover state:
- `origin/main`: `bc5ab70` (PR #17 manifest settlement fix).
- PR #18 (`https://github.com/EldonsLogic/sebaverse/pull/18`, branch `codex/scanner-alternative-2026-11-30`, HEAD `0bc32ce`): open/draft, untouched, **6/6 hosted GitHub checks passed**, exact fixture hashes verified against `development/evidence/scanner-fixture-review-2026-12-01.json`. Do NOT merge without explicit founder approval.
- Active branch: `agent/release-gate-2026-12-01` (branched from `0bc32ce`, pushed to `origin`). Contains independently reviewed (`pro` verdict `ACCEPTED_FOR_BOUNDED_RELEASE_GATE_SEAM_ONLY`) DEV-010 / `RISK-F3-004` once-only stage claim & release/invalidation gate (`workers/parser/release_gate.py`, `backend/tests/ingestion/test_release_gate.py`, `workers/parser/release-gate-contract.md`, `development/evidence/release-gate-2026-12-01.md`, `development/evidence/release-gate-review-2026-12-01.md`). Local tests: 68 focused, 607 ingestion (14 Darwin Linux-only skips), 1074 backend (14 skipped, 1 PostgreSQL deselected), 188 foundation PASS.

First tasks:
1. Verify actual Git state, remote SHA of `origin/agent/release-gate-2026-12-01`, and PR #18 status.
2. Confirm Linux CI verification for `agent/release-gate-2026-12-01` (all 14 Linux-only `sealed_source` tests + 68 new release-gate tests + `Dependency readiness`), and coordinate founder merge approval for PR #18 and `agent/release-gate-2026-12-01`.
3. Keep Fedora ClamAV candidate on **HOLD** (`development/evidence/fedora-source-rights-disposition-2026-12-01.md`): no source-transfer retries, per-symbol exploration, or supplier hunting. Do not weaken thresholds, dates, or exceptions.
4. Preserve U39 (open-source with reviewed commercial-compatible rights only; no paid licenses/services or spend; exclude restricted UnRAR and paid/proprietary fallbacks) and U36 (no public naming/linking of private external design reference).
5. Query `python3 tools/brief.py DEV-010` and `development/APPROVALS.md` before selecting the next eligible bounded unit (or presenting a concrete reviewed options note for founder decision). Use real concurrent agents with disjoint ownership (`U35`), run actual checks and independent review, and update `CURRENT-STATE.md`, `ACTIVE-HANDOFF.md`, `NEXT-AGENT-PROMPT.md`, and `WORK-LOG.md` before handing back.
