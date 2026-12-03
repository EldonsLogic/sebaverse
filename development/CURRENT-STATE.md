# Current checkpoint — 3 December 2026

Continuation branch `antigravity/ci-audit-and-alpha-verify-2026-12-03`, branched from verified handover commit `5eb38588afe51a453c4563737d77a311f058303e` (`codex/worker-identity-preparation-2026-12-03`, draft PR #23). Reviewed experiment source `6fc338ba1eeac3e07d21fdab54ff6ec5356fcdec` and its controller, child, tests and workflow remain untouched.

Automatic CI audit for PR #23 (`5eb38588afe51a453c4563737d77a311f058303e`): `Foundation checks` (47092806414, 47092818324) and `Dependency readiness` (47092805929, 47092818164) passed. `Local skeleton phase checks` (47092805799, 47092818315) failed at `Enforce native/image pre-use policy` with the exact unchanged 5-match database pre-use hold; zero new regressions. No failing workflow was rerun.

Independent authorized verification of the connected local teaching alpha (AUTH-023 / U37) passed using installed dependencies only: `make test-alpha` (15 passed), `make alpha-build` (built `web/alpha-dist/`), and live loopback `tools/run_teaching_alpha.py` + `tools/browser/alpha-smoke.mjs` (34/34 checks passed; server stopped and port 5175 verified free). Frozen alpha code was not modified; `development/CONNECTED-ALPHA.md` was updated to document `make test-alpha`, `alpha-smoke.mjs` invocation, and exact toolchain prerequisites. Details: `development/evidence/ci-audit-and-alpha-verify-2026-12-03.md`.

Reserved ref `codex/worker-proof-authorized-20261203` remains absent; one-run approval in `development/evidence/restricted-worker-run-decision-2026-12-03.md` is still pending founder decision. Consumed AUTH-024 ref `codex/cgroup-proof-authorized-20261202` remains unchanged at `21a532977b6a1347e5e9d3474adfda53c6fc27c3`. `main` remains at `eaf7a8805d7a502229587dc4d89c869ebc34a301`; draft PRs #20–23 remain held and unmerged.

F3 (`DEV-010`) remains in progress with scanner qualification, restricted-worker Linux proof, native PDF/OCR fidelity, and storage/retention runtime acceptance open. No paid services, installs, real learner data, deployment, or gate/threshold/pin changes occurred. See `ACTIVE-HANDOFF.md` and `NEXT-AGENT-PROMPT.md` for next options and commands.

U41/AUTH-025 recorded (3 December 2026): founder explicitly approved one push of exact reviewed source `6fc338ba1eeac3e07d21fdab54ff6ec5356fcdec` to absent `codex/worker-proof-authorized-20261203` (four SHA-256 hashes verified; AUTH-024 ref verified unchanged). Activating single run next; actual Linux results pending independent review.
