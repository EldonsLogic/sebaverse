# Browser runtime observation — 21 December 2026

The small preparation unit records the actual Linux CI browser process executable and executable-file mappings from the browser the suite already runs after PostgreSQL teardown. It does not start a combined browser/database test or qualify Chromium. Contract: ../../browser-runtime-receipt-contract.md. Requirements R075/R077/R081. Active branch: codex/browser-runtime-receipt-2026-12-21, based on green PR71 closing94c3f48.

Root owned the observer and harness/Makefile integration; a disjoint worker wrote hermetic filesystem/CDP tests. Independent available read-only AI review accepted the plan constraints and final source. Opus was not invoked for this small follow-up. Local exact Node24.22.3: 41 hermetic tests pass; Mac routed browser34 groups pass and runtime inspection explicitly returns not_run. Syntax and document/foundation checks pass. Initial tests-first missing-helper/preflight assertions failed before implementation, then passed; no Linux receipt exists yet.

The helper validates one browser PID, canonical allowed paths, inode/device identity and before/after file metadata, hashes open regular ELF files and bounds maps, file counts/bytes and elapsed capture. It records no arguments, environment, profile, response or raw maps. Linux CI writes its sanitized receipt into existing results.json before refusing on a failed capture; Mac mode touches no process metadata. No dependency, workflow, gate, threshold, supplier pin, browser launch or database lifetime changes. Exact source hashes/limits: preparation.json.

The receipt is a filesystem observation of one process, not loaded memory or complete native/license coverage. Renderer/GPU/utility processes remain omitted. The capture budget is checked between synchronous local reads, CDP waits have timers and detach has a separate250ms grace; a stalled kernel call remains subject to the existing job timeout. See ../account-browser-backend-proposal-2026-12-21/ for the separate unactivated execution-boundary proposal.

Next: publish the reviewed source in a draft PR stacked on PR71, inspect unchanged standard CI and review the actual Linux receipt. Preserve any refusal; do not label preparation as qualification or run the combined journey.

## Published checkpoint
Source4549c6000f395b21590130500794f605cf171f6e is pushed and remote verified in draft PR72 (https://github.com/EldonsLogic/sebaverse/pull/72), stacked on PR71. Exact-source CI and Linux receipt review are pending. Reviewed source hashes still match preparation.json.

## Accepted Linux outcome
Source4549c6000f395b21590130500794f605cf171f6e passed all six standard CI checks. Inspected run50866135331: 41 hermetic tests and 34 routed browser groups/27 accessibility states passed; real PostgreSQL three tests in47.63seconds with28 account cases/four HTTP checks and successful teardown. DB-free tests: 2,220 passed, three deselected. This supersedes pending CI above.

The measured browser was headless-shell151.0.7922.34, revision1234. Its executable SHA-256 is e11fc9ce65c96313476f7ee9844b6fb6a9220fb048693cfe9eee00acf4170a9f. Capture observed52 ELF files totaling215,738,472bytes in143ms and two anonymous executable mappings. Full bounded metadata: observed-runtime.json; source/run/artifact bindings: runtime-outcome.json. Independent read-only AI review checked receipt equality, artifact hash and counts and accepted runtime metadata only.

Current boundary: this resolves the missing executable/mapped-file observation for one browser process. It does not resolve renderer/GPU/utility coverage, complete transitive license/native coverage or authorization for browser/database lifetime overlap. The combined real-browser/backend journey remains a preparation-only proposal. No new experiment or phase is activated. Next requires a concrete reviewed execution-boundary adoption; do not infer it from this receipt. Closing records are the only changes after tested source4549c60.
