# Current checkpoint — 10 December 2026

- **Verified remote main:** `84d25dfd5e52d8c24f7c68df26e27e7c94ec60c9` (includes scripted alpha, Ubuntu repair and PR #52 rejection evidence).
- **Active proposal branch:** `codex/claude-gemini-adapter-proposal-2026-12-09`; starting local/remote HEAD `8fd52dd2f2cc38b7579cbe0c2b2a18a9f9254a4b`, verified with `git ls-remote` on 10 December. Proposal checkpoint is preserved; implementation now on `codex/provider-offline-adapters-2026-12-10`.
- **Learner-visible capability:** two authored Arabic lessons with deterministic grading, assistance summaries and scripted grounded Q&A. Pure offline Claude/Gemini codecs and simulated reservation ledger are implemented without runtime wiring. Focused tests: 52 passed. Final full backend: 1475 passed, 15 skipped; tools 195 passed; independent final recheck passed. No API calls.
- **Local-model experiment closed:** one of 24 cases ran, 23 did not. Rejected for this Mac/workload; rejection records merged in PR #52. The model/runtime directories were deleted in the prior session; no new model loading/install is authorized.
- **Provider preference:** proprietary frontier APIs are permitted; portable self-hosted open-weight deployment remains preferred long term. No paid budget or fixture permission for training-enabled API terms is authorized.
- **Next decision:** review the offline implementation PR; actual transport/session integration and live API evaluation remain separate. See `claude-gemini-adapter-proposal-2026-12-09.md`, section 4. No keys requested or collected.
- **Unowned local material:** `.claude/` is untracked; preserved and excluded from this task without reading its contents.
- **Holds:** PRs #40/#44/#51 and the remaining infrastructure stack remain unmerged. F3 is in progress; F4 is not passed. No upload, deployment, real-user or model-execution qualification is claimed.
- **KEV:** the pin on held PR #40 is not on main; do not apply its deadlines to main without inspecting the actual consumer.

Published implementation: draft PR #53 (https://github.com/EldonsLogic/sebaverse/pull/53), tested code commit `d3cfb209d852fa4f62b4f42c8728c8936a40989c`, remote SHA verified. Ordinary CI pending when this record was written; inspect actual checks before claiming readiness. No merge authorization.
