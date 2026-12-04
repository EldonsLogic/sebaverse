# Current checkpoint — 4 December 2026

Branch `codex/synthetic-authority-bridge-2026-12-04` starts at published `a546b4d`. New bounded DEV-010 R040/R046 unit connects the existing release gate to real durable claims and wrapped canonical consent withdrawal. Preparation is independently accepted after one correction cycle. Focused 170 and root backend 1278 tests passed (56 skipped, one deselected); foundation 301 and system checks passed. Actual PostgreSQL remains not run.

Three real parallel agents own implementation, tests and independent read-only review; root owns documentation and integration. See `agents/roster.json`, `ACTIVE-HANDOFF.md` and `evidence/synthetic-authority-bridge-2026-12-04.md`. One of two correction cycles is used. Source/test ownership is released; reviewer will audit runtime receipts. Next: publish this reviewed checkpoint, then observe normal fresh-pre-use PostgreSQL CI.

Previous ledger acceptance remains source `aa98a0cd9e7a36c0627dbd86cc460de4c74e4e00`, run `47212639264`, real PostgreSQL wrapper 60 cases, 1311 DB-free and 301 foundation tests; later `a546b4d` records only. Both ledger correction cycles were consumed; first failure is preserved. Draft PR #26 and earlier branches remain unmerged.

This bridge covers explicit same-process authored controllers and wrapped withdrawal only. Existing broker source staging happens before it. Direct canonical calls, other invalidators, ORM/admin/SQL, other processes, native source readability, strict transfer expiry, supervisor identity and physical teardown remain unsupported. Changing gate source does not extend the old restricted-worker proof to the changed import closure.

No learner-visible feature is added in this unit. F3, real uploads, scanner/PDF qualification, production retention and scheduling remain held. No new asset, dependency, privileged experiment, paid service, real data, deployment or merge is authorized. Preserve main, prior reviewed branches and all seven consumed experiment refs.
