# Current checkpoint — 3 December 2026

Branch `codex/worker-identity-preparation-2026-12-03`, based on `7f1798149141ff0302571d0fa342efd5a7abe673`. Main remains eaf7a88; PR20–22 remain held. New work is a design checkpoint only: `workers/parser/restricted-worker-proof-contract.md`. No new product, helper, workflow or test implementation.

Two real read-only agents reviewed identity/source trust and systemd cleanup. They found NSS alone insufficient for running identity and that RemainAfterExit does not retain an empty service cgroup. Proposed next experiment uses distinct simultaneous DynamicUser workers, original sealed-source channel over FD0, trusted process observations and per-worker active parent slices for recursive cleanup observation. This is unqualified design, not runtime evidence. Next: review that combined contract, implement minimal fixture/portable negatives on this branch, then independently review before any new privileged run request.

Prior U40/AUTH-024 is consumed: actual run 47076023115 passed four authored same-UID cgroup teardown cases only. Preserve used execution ref `codex/cgroup-proof-authorized-20261202` exactly at `21a532977b6a1347e5e9d3474adfda53c6fc27c3`; no rerun or trigger edits. Exact receipt and independent acceptance remain in cgroup-teardown-kernel-review-2026-12-03.json.

Database image pre-use hold remains unchanged (five matches); no merge, binding, exception, expiry, threshold or pin changes. F3, hostile containment, live authorization/revocation, first-readability, scanner/PDF assets/fidelity and retention remain open. No learner-visible upload activation, installations, spend, real data or deployment. Closing checks are recorded in ACTIVE-HANDOFF; they validate documents, not this proposed runtime.
