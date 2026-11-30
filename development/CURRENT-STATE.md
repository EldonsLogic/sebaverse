# Current checkpoint — 30 November 2026

Branch codex/immutable-source-2026-11-30 now based on shared main ae568ac. PR 14/15 independently accepted, all six hosted checks passed for each, merged normally (worker 6b072bf, alpha ae568ac). Accepted alpha remains available locally on 5175; no further changes under exhausted AUTH-023 corrections.

Active DEV-010 sealed-source prerequisite: reviewed source/tests frozen, stdlib Linux memfd with full seals, two independent RO/noninheritable handles and creator closure. Trusted-process fixture only, no transfer/engine/scanner/DB/active broker. Darwin focused 11 pass / 14 Linux skips, independent 231/14, root backend 979/14 with 1 PG deselected, Django clean, foundation 184 PASS. Linux positive proof pending; do not mark accepted/done yet.

F3 remains in_progress and phase-exit tests not_run. Ingestion command availability and actual scanner/release/fidelity/retention blockers corrected, no required threshold/result changed. Canonical Noble metadata still needs-triage; no new scanner assets/hunt. RISK-F3-006 records an unconfirmed manifest transaction/file-staging risk for later fault tests.

Next: push pending-proof checkpoint, run existing hosted Linux CI on exact source, inspect positive tests and independent verdict, then record actual outcome. Digests and ownership in evidence/sealed-source-review-2026-11-30.md and ACTIVE-HANDOFF.
