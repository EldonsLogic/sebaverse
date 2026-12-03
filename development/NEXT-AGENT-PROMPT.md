# Continue Sebaverse from AUTH-027 database-hold remediation proposal

Use existing `/Users/eldon/Documents/Sebaverse` (https://github.com/EldonsLogic/sebaverse). Read root `AGENTS.md`, `development/CURRENT-STATE.md`, `development/QUALITY-BAR.md`, and `development/ACTIVE-HANDOFF.md`. Inspect actual Git status, branches, remote refs, open PRs, and CI before trusting narrative records, and run `python3 tools/brief.py DEV-010`.

Current branch: `antigravity/worker-cleanup-recovery-2026-12-03`.
- `AUTH-026` bounded worker-composition mechanics acceptance (`47100323047`) is preserved untouched, with a separate source-verified correction note in `development/evidence/restricted-worker-recovery-correction-2026-12-03.md`.
- `U43` / `AUTH-027` assessment-only investigation of the 5-match database pre-use hold is complete and independently reviewed (`ACCEPTED_FOR_ASSESSMENT_PROPOSAL_ONLY`): `development/evidence/db-hold-remediation-proposal-2026-12-03.md`.

Next: check whether the founder has explicitly approved `AUTH-028` for the concrete remediation proposal in `development/evidence/db-hold-remediation-proposal-2026-12-03.md` (pinning `postgres:17.12-alpine3.24@sha256:e80acae3f1109e8e4533618b594918936f2858c63afc7204c4773148a673add8`, adding one exact-version `RUN apk add --no-cache --upgrade` layer for `busybox=1.37.0-r32`, `busybox-binsh=1.37.0-r32`, `ssl_client=1.37.0-r32`, `libcrypto3=3.5.10-r0`, `libssl3=3.5.10-r0`, retiring `AUTH-007`, updating `tools/security/*` contracts/tests including `+2`/`[:-2]` layer checks and bounded `AUTH-022` cap preservation, and running one CI verification of `.github/workflows/skeleton.yml` on a dedicated branch). Do NOT modify any runtime file, digest, Dockerfile, security script, or review binding without that explicit founder decision.

Preserve ALL THREE consumed execution refs unchanged (never push, rerun, delete, or recreate):
- `codex/worker-proof-authorized-20261203-r2` at `7693448de4dd5456699411c6cdf0911779dcac3a` (`AUTH-026` consumed)
- `codex/worker-proof-authorized-20261203` at `6fc338ba1eeac3e07d21fdab54ff6ec5356fcdec` (`AUTH-025` consumed)
- `codex/cgroup-proof-authorized-20261202` at `21a532977b6a1347e5e9d3474adfda53c6fc27c3` (`AUTH-024` consumed)

Do not merge held PRs #20–23, weaken security thresholds, install unapproved dependencies, spend money, deploy, or mark F3 passed. Keep continuity records updated, run `make foundation-check`, commit, push, and verify remote SHA.
