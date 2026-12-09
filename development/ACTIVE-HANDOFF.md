# Active handoff — 9 December 2026 (Ubuntu `2.39-0ubuntu8.13` prerequisite on `codex/ubuntu-glibc-2-39-0ubuntu8-13-2026-12-09`)

- **Branch:** `codex/ubuntu-glibc-2-39-0ubuntu8-13-2026-12-09` from `origin/main` (`c6ff0eb424bbbe8637ff2c7fe851cd0e879bb877`), unmerged prerequisite PR into `main`.
- **Repair scope:** `infra/local/native-patch-approval.json` (6 exact `2.39-0ubuntu8.13` `USN-9730-1` packages verified against `noble-updates`/`noble-security` `Packages.xz`), `tools/security/prepare_ci_native.py` (`MINIMUM = "2.39-0ubuntu8.13"`), and dual-state tests in `tools/tests/test_ci_native_{transaction,patch}.py` (`tools/tests` 195 OK; `validate_project.py`, `model_economics.py`, `check_foundation.py` PASS). `infra/security-reviewed-findings.json` not auto-rebound (`CVE-2016-20013` checked via CI).
- **Unmerged PRs & held branches preserved untouched:** PR #48 (`codex/grounded-tutor-poc-2026-12-08`, `a45638bb`), PR #40 (`codex/pdf-worker-glibc-base-proposal-2026-12-06`), PR #44 (`codex/transfer-question-2026-12-08`), PRs #18–39, S2, ClamAV.
- **Ownership:** no agent holds source ownership.
