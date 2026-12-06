# Continue Sebaverse after P2-2 preparation

Use /Users/eldon/Documents/Sebaverse. Read AGENTS.md, development/CURRENT-STATE.md, QUALITY-BAR.md and ACTIVE-HANDOFF.md; verify Git, the PR 32–40 stack and CI actually (do not trust this file); run `python3 tools/brief.py DEV-010`. Then read `development/evidence/parser-p2-2-preparation-2026-12-06.md`.
State: ingestion broker/bridge are built and CI-tested with typed registry-pinned scan verdicts; scanner and parser images are NOT qualified; official definitions, real uploads and F3 are held; approved-assets.json is empty.
Do nothing native, no downloads of packages or images, and no wheel loading until the founder answers the activation question in that record. P2-1 and P2-2 preparation are done (data-only/non-candidate, reviewed). Activation (one push of the recorded commit to `codex/parser-p2-2-authorized-20261206`, one CI attempt, no retry) needs that explicit approval.
Without new authorization you may: build the production scan-verdict controller from the A3 mapper and `ScanVerdict.from_run` (software only, no speculative extras), keep records current, and read CI.
Record every checkpoint in CURRENT-STATE, ACTIVE-HANDOFF, this file, WORK-LOG and tasks.json evidence; commit and push to feature branches only; verify remote SHAs; never touch main, held PRs #20–23 or consumed refs.
