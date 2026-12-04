# Continue Sebaverse — timed-expiry witness pinning CI and runtime review

Use `/Users/eldon/Documents/Sebaverse`. Read `AGENTS.md`, `development/CURRENT-STATE.md`, `development/QUALITY-BAR.md`, and `development/ACTIVE-HANDOFF.md`; verify actual Git, remote branches, PRs, and CI state, then run `python3 tools/brief.py DEV-010`.

Branch `antigravity/timed-expiry-witness-pinning-2026-12-04` is stacked on `antigravity/upload-withdrawal-authority-fence-2026-12-04` (`a7ba22d`, draft PR #28 untouched). Implementation (`access/service.py`, `ingestion/authority_bridge.py`) and tests (`test_authority_bridge.py`, `postgres_probe.py`, `test_postgres_integration.py` with 74 ingestion cases) passed local verification and independent preparation review (`development/evidence/timed-expiry-witness-pinning-preparation-review-2026-12-04.json`, 0 blocking defects).

Next: verify normal gated CI runs on `antigravity/timed-expiry-witness-pinning-2026-12-04` (74-case PostgreSQL 17 wrapper, fresh pre-use, teardown), download artifact to `work/`, run independent runtime evidence review, open/update draft PR against `antigravity/upload-withdrawal-authority-fence-2026-12-04`, and record closing runtime acceptance and handover. Do not merge held PRs, claim transfer-instant enforcement, or lift F3/native/real-upload holds.
