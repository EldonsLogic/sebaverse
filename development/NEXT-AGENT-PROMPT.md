# Continue cleanup authority bridge

Use `/Users/eldon/Documents/Sebaverse`. Read AGENTS.md, CURRENT-STATE.md, QUALITY-BAR.md and ACTIVE-HANDOFF.md; verify Git and remote state, then run `python3 tools/brief.py DEV-010`. Current branch `codex/cleanup-authority-bridge-2026-12-04` starts at preserved `0362ea3` / PR #29. Previous source `a920153` was accepted with 74 PostgreSQL cases. Independent inherited source/hash review passed 193 portable checks.

Read `evidence/cleanup-authority-bridge-2026-12-04.md` and `agents/roster.json` before editing. Actual source/test/review agents own disjoint files; root owns records and contracts. New unit: explicit `run_cleanup_batch` and an internal `prepare_target` callback, with a short durable DB fence under the existing selective gate, file purge/settlement outside the gate, and legacy default behavior retained. Source passed initial review and existing local tests; new tests are still being authored. Actual PostgreSQL is not run. At most two correction cycles, currently zero used.

Next independently review stable source and tests, run relevant local checks, publish a checkpoint, then observe normal existing pre-use PostgreSQL CI. Keep failures, skipped tests, changed-after-test files and exact tested source clear. Current details in ACTIVE-HANDOFF take precedence over this checkpoint prompt.

Do not merge held PRs or repeat consumed triggers. No new dependency, schema, native asset, privilege, paid service, real data or deployment. Complete authority fencing, native first readability, strict transfer deadlines, supervisor authentication, physical teardown, real uploads and F3 remain held. Checkpoint frequently and verify the remote SHA after pushing; preserve prior branches and evidence.
