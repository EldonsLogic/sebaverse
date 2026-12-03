# CI audit for PR #23 and connected local alpha verification — 3 December 2026

Continuation branch: `antigravity/ci-audit-and-alpha-verify-2026-12-03`, branched from verified handover commit `5eb38588afe51a453c4563737d77a311f058303e` (`codex/worker-identity-preparation-2026-12-03`). Reviewed experiment source `6fc338ba1eeac3e07d21fdab54ff6ec5356fcdec`, PR #23 preparation files, and frozen connected-alpha implementation files were not modified.

## 1. Automatic CI audit for PR #23 (`codex/worker-identity-preparation-2026-12-03`)

Inspected via `gh run list` and `gh run view` without rerunning any failing workflow:

- Commit `5eb38588afe51a453c4563737d77a311f058303e`:
  - `Foundation checks`: **success** (push `47092806414`, pull_request `47092818324`).
  - `Dependency readiness`: **success** (push `47092805929`, pull_request `47092818164`).
  - `Local skeleton phase checks`: **failure** (push `47092805799`, pull_request `47092818315`) in job `skeleton`, step `Enforce native/image pre-use policy` (`python3 tools/security/check_reports.py --scope synthetic-ci`). Exact errors: `image-cves.json: unresolved high/critical/unknown advisories=5` and `image-cves.json: findings require explicit review=5`. This is the exact unchanged existing 5-match database pre-use hold; zero new regressions.
- Commit `6fc338ba1eeac3e07d21fdab54ff6ec5356fcdec`:
  - `Foundation checks` (`47092546417`, `47092616938`) and `Dependency readiness` (`47092546933`, `47092622506`): **success**.
  - `Local skeleton phase checks` (`47092546196`, `47092617032`): **cancelled** (superseded by `5eb3858`).
- Remote refs verified via `git ls-remote origin`:
  - `refs/heads/codex/worker-proof-authorized-20261203`: **absent** (one-run approval still pending).
  - `refs/heads/codex/cgroup-proof-authorized-20261202`: unchanged at `21a532977b6a1347e5e9d3474adfda53c6fc27c3` (AUTH-024 consumed).
  - `refs/heads/main`: unchanged at `eaf7a8805d7a502229587dc4d89c869ebc34a301`.
  - Draft PRs #20–23 remain open and unmerged.

## 2. Connected local teaching alpha verification (AUTH-023 / U37)

Because active F3 `DEV-010` runtime paths (restricted-worker Linux run, scanner qualification, native PDF/OCR fidelity) await founder decisions and `DEV-011`/`DEV-012` depend on `DEV-010`, this session verified the existing connected local teaching alpha's documented startup, test, and smoke-check instructions using already-installed dependencies only:

- `make test-alpha`: **pass** (`15 passed in 0.65s`, exit 0).
- `make alpha-build`: **pass** (`vite v8.3.8`, built in `130ms`, `alpha-dist/assets/index-27QZX7kf.js` 73.90 kB gzip, `index-qi2kEo7i.css` 2.25 kB gzip, exit 0).
- Live loopback server (`tools/run_teaching_alpha.py` on `127.0.0.1:5175`) + `work/demo-toolchain/24.22.3/node tools/browser/alpha-smoke.mjs`: **pass** (`{"status":"pass","checks":34,"report":"/Users/eldon/Documents/Sebaverse/work/alpha-browser/report.json"}`, exit 0). Temporary server stopped cleanly and port `5175` verified free afterward.
- Independent read-only documentation audit (`research` subagent `Connected Alpha Doc Auditor`, Gemini 4 Flash) compared `development/CONNECTED-ALPHA.md` against `Makefile`, `tools/run_teaching_alpha.py`, `tools/browser/alpha-smoke.mjs`, `web/vite.alpha.config.mjs`, and `README.md`.
- Documentation updates applied to `development/CONNECTED-ALPHA.md` (without modifying any frozen alpha code): added `make test-alpha`, documented the `tools/browser/alpha-smoke.mjs` invocation/prerequisites/output path, clarified `web/node_modules`, `web/alpha-dist/index.html`, Python 3.12 `backend/.venv/bin/python`, fixed port `5175`, and `SEBAVERSE_ALPHA_SECRET` `setdefault` behavior, and linked `connected-alpha-contract.md` and `evidence/connected-alpha-2026-11-29.md`.

## 3. Limits and unchanged gates

No new dependencies, native assets, spend, deployment, real learner data, PR merges, or security threshold/pin/binding/exception changes occurred. F3 and all later phase gates remain unchanged.
