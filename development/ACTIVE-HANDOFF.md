# Handover checkpoint — AUTH-026 correction note & AUTH-027 DB-hold proposal complete — 3 December 2026

Working branch: `antigravity/worker-cleanup-recovery-2026-12-03`. No active writers remain. No runtime files, digests, Dockerfiles, security scripts, review JSONs, thresholds, or held PRs #20–23 were modified.

## Completed in this unit

1. **AUTH-026 evidence correction note (preserving original evidence untouched):**
   - Created `development/evidence/restricted-worker-recovery-correction-2026-12-03.md` clarifying against `tools/proofs/restricted_worker_child.py` (SHA-256 `ad03a65c...`) that the `setsid` descendant repeats `_post_transfer` only (line 181) and `F_SETFL` (lines 109–111) proves `O_RDONLY` retention without requiring `F_SETFL` itself to fail. Original `restricted-worker-recovery-2026-12-03.md` preserved byte-for-byte.
2. **U43 / AUTH-027 bounded assessment of the 5-match database pre-use hold (assessment only):**
   - Recorded `U43` (`sources/db-hold-assessment-instruction.md`) and `AUTH-027` (`development/APPROVALS.md`).
   - Parallel independent forensic (`DB Hold Forensic Investigator`) and live upstream (`Upstream Postgres 17 & CVE Investigator`) investigations verified:
     - Exact 5 blocking matches in run `47096720911`: `CVE-2026-140044` (High) on `busybox`/`busybox-binsh`/`ssl_client` `1.37.0-r31` -> fixed `1.37.0-r32` (`2026-12-01T09:54:04Z`); `CVE-2026-120666` (Unknown) on `libcrypto3`/`libssl3` `3.5.9-r0` -> fixed `3.5.10-r0` (`2026-12-01T15:27:55Z`).
     - Latest official `postgres:17.12-alpine3.24` (`index sha256:f9cf3e1f...`, `amd64 sha256:e80acae3...`) was built `2026-11-18` (pre-fix); `17.12-trixie` (`sha256:97fb5337...`) and `17.12-bookworm` (`sha256:1eff563f...`) remain exhausted (`AUTH-006`) with 15 and 6 open OpenSSL CVEs respectively.
   - Produced single concrete remediation proposal in `development/evidence/db-hold-remediation-proposal-2026-12-03.md` (pin `17.12-alpine3.24@sha256:e80acae3...` + one exact-version `RUN apk add --no-cache --upgrade` layer for the 5 fixed Alpine `v3.24/main` packages + retire `AUTH-007` OpenSSL exception + update `tools/security/*` contracts/tests + 1 CI `skeleton.yml` verification run).
   - Fresh independent review (`Independent DB Proposal & Correction Reviewer`) verified both documents and issued **`ACCEPTED_FOR_ASSESSMENT_PROPOSAL_ONLY`**.

## Preserved refs & next action

- **All three consumed execution refs remain frozen and untouched:** `codex/worker-proof-authorized-20261203-r2` (`7693448`), `codex/worker-proof-authorized-20261203` (`6fc338b`), `codex/cgroup-proof-authorized-20261202` (`21a5329`).
- **Next action:** Present `development/evidence/db-hold-remediation-proposal-2026-12-03.md` for explicit founder approval (`AUTH-028`) before editing any digest, Dockerfile, security script, or review binding.
- **Next command:** `git status -sb && git log -4 --oneline && python3 tools/brief.py DEV-010`.
