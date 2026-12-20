# Synthetic authenticated resume — preparation

Pre-provisioned marked fake learners can use the new dedicated account API. It reuses Django login/logout/database sessions and the existing permission service. Owned progress is separate from anonymous cookies, binds the current learner/resource/lesson/generation/deadline, and creates or resumes atomically without resetting assistance. Original30minute deadlines and terminal generation/expiry rules remain.

Founder explicitly delegates continued recommended MVP tasks and checkpoint decisions while unavailable, until platform usage limit. Contract: ../../authenticated-resume-contract.md. Scoped DEV-008/DEV-013/DEV-014; R023/R025/R057/R060/R067/R075. No signup/email, real learners, production activation, spend, installation, deployment or merge. Native pins/thresholds and default anonymous alpha remain unchanged.

Root owns HTTP/settings/service adapter integration. owned_progress_store worker owns model/store/migration and focused scope tests; account_resume_tests owns real PostgreSQL HTTP/session/race probe and integration hooks. Available independent reviewer accepted corrected plan and source, including fresh fact locking and actual row binding. Opus CLI is signed out; no Opus/human review is claimed.

The source review required explicit owned create-or-resume, complete ContextVar store/scope/revision selection, learner-first authority locking, terminal attempts and immutable row/deadline binding. A pre-push review then tightened resource discovery/rebinding and affirmative held-fact checks; current resource is locked/reloaded before its current course, and positive consent/membership/enrollment/entitlement/marker evidence stays within locked sets. A deterministic actual-PG fault-injection case is prepared for the resource discovery race. This is a source-level correction, not an exploit claim or runtime pass.

Root full backend2195passed/17skipped; alpha356passed; tools211passed. System check, migration drift, document/economics/foundation/whitespace checks pass. Hashes in preparation.json identify the tested implementation. Existing UI/lesson text remains unchanged in this backend unit; prior184browser checks are historical, not rerun here.

27actualPGcases are prepared: login CSRF/fixation/logout, owner and tenant denial, guessed IDs, copied/corrupt snapshots, resource rebinding/discovery race, consent/entitlement/source/version/actor/marker/generation/expiry refusal, fresh-process sign-in and hint/replay/summary/deadline recovery, concurrent start/action, write/commit rollback, canonical withdrawal race and persistent login limit. The case receipt is written only after all completed phases/assertions and successful cleanup; child credential/view data stays in pipes. The integration hook clears old receipts. Actual native-gated PostgreSQL has not run yet and is mandatory before the UI checkpoint.

Expired or invalid-generation attempts remain terminal; this backend does not invent restart/production retention policy. Test fixtures and current real-data/phase holds remain. Next: independent source is accepted; push/open draft stacked PR and inspect the existing qualified CI's actual27case proof.

## Runtime checkpoint (supersedes preparation status)

Source `a30caa44ea61429be60e017a4733d264efae7be2` is remote verified in draft PR68. All six standard push/PR checks passed. Run50676428139 completed the unchanged pre-use gate, actual PostgreSQL tests (3 passed in40.98seconds), and successful task-owned teardown. The new account receipt lists all27 completed cases, written after successful assertions and cleanup. DB-free CI:2,209passed/3deselected. Artifact hashes and bounded case receipt: runtime-outcome.json; raw artifacts/log remain in ignored work/authenticated-resume/.

This establishes synthetic backend HTTP/session and process-restart behavior. Browser account interaction is the next unit; the anonymous browser/default memory preview is separate. No real-account activation or phase qualification follows.

Available independent closing reviewer verified all four artifact hashes, source/log linkage, all27 case names and successful teardown; no blocker before the separately reviewed Arabic synthetic UI unit. Review is AI only.
