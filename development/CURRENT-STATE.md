# Current checkpoint — 30 November 2026

Branch codex/manifest-settlement-2026-11-30 from accepted sealed-source checkpoint 1ab6c41. AUTH-004/AUTH-022 scoped DEV-010 manifest settlement implementation is pending actual PostgreSQL proof, not accepted yet. Alpha and all runtime/phase/security holds remain unchanged.

Reviewed contract implemented by disjoint broker and storage owners: output reservation/binding precedes immutable file creation, I/O outside DB transactions, fresh checked settlement, closure/durable purge before refund, conservative failure hold and legacy canonical compatibility. Reversible migration 0008 added. Root expanded actual PostgreSQL probe from historical 37 to 45 cases under the same pre-use policy, preserving 30 injections and native=False.

Local targeted 51 passed, full backend 1006 passed / 14 existing Linux-only skips / 1 PG deselected, Django clean; migration consistency no changes; foundation 184 PASS. Earlier 12 stale read-hook fixture failures resolved by intercepting actual bound reads without dropping negatives. Source/PG test design independently reviewed; actual rollback, concurrency and migration cases not run locally.

Next: save pending-proof checkpoint, execute unchanged hosted pre-use + PostgreSQL suite on exact head, inspect results, independent source/results acceptance. One engineering day/two correction cycles; no fix or phase success claimed before proof. Source owners released; current ownership/details in ACTIVE-HANDOFF and manifest-settlement contract.
