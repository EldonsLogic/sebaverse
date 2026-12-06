# Active handoff — 6 December 2026

Restart snapshot. Historical checkpoints are in Git history and `development/evidence/`.

- **Branch:** `codex/pdf-worker-glibc-base-proposal-2026-12-06` (PR 40, stacked on PR 39). Code last tested by CI: `6f60359`. Everything after is records, evidence, the P2-2 builder/workflow (run once) and this assessment. The full SHA of this checkpoint is in the latest entry below and `git log`.
- **Ownership:** no agent holds source ownership; no agents running. Scratch (gitignored): `work/p2-2-run/`, `work/p2-3/`, earlier `work/p1-*`, `work/p2-*`.
- **Parser state (6 December 2026):** P1 and P2-1 done. P2-2 was prepared (AUTH-038) and **activated once and consumed** (AUTH-039, run 47640820899, commit d91c105, ref `codex/parser-p2-2-authorized-20261206`): build, reproducibility, inspection, negative controls, Syft and components passed; the security gate refused (3 Critical, 28 High, 0 KEV, no fixes); load and probes P1-P4 never ran; independent review ACCEPT WITH CORRECTIONS. Then P2-3 (AUTH-040) read-only assessment of fixed-package suppliers is done: Alpine 3.24 preferred over Wolfi; neither shown to clear; see `development/evidence/parser-p2-3-fixed-package-assessment-2026-12-06/README.md`.
- **KEV:** the AUTH-039 run did not save the KEV catalog; `kev_matches: 0` cannot be re-verified. Future experiments must capture KEV provenance (URL, version/date, count, sha256) and the gate must refuse without it (builder change, to be reviewed).
- **Not run / unresolved:** any candidate execution (docker load, P1-P4), Alpine or Wolfi data fetch, wheel review of the musllinux binary, the 3 libexpat ids (no fix upstream), libstdc++ need, definitions rights, scanner qualification, Rust crate inventory, licence items (source offers, readline, wheel library list, Python attributions).
- **Do not** reuse a consumed ref, merge held PRs, change pins/thresholds/bindings/approved-assets.json, download packages or images, install or run anything native, or claim a scanner or parser is qualified, without a new authorization.
- **Next action:** founder decision on E1a (data-only Alpine closure), or Wolfi/Ubuntu, or stop. Read `development/NEXT-AGENT-PROMPT.md`.

> Older checkpoints below are history. Where they say 'not run' or 'activation question pending', the AUTH-039 and P2-3 entries above and below supersede them.

## Checkpoint — P2-2 preparation complete, activation question pending (AUTH-038, 6 December 2026)
- Done: base-files fetched/inspected as data; V3 recomputed (5 stdlib extensions pruned, 0 unmet libs); owned builder `tools/proofs/parser_debian.py` + 87 tests + workflow `parser-p2-2-run.yml` + probe; exact manifest and file plan (plan_digest 58de6b27...a7c0); obligations record and authored notices; independent review ACCEPT WITH CORRECTIONS (applied, not re-reviewed). Record: `development/evidence/parser-p2-2-preparation-2026-12-06.md`.
- Not run: any candidate image build, load or execution; the workflow; real Syft/Grype output; docker load identity. Only `plan` ran on real data.
- Ownership: no agent running; no source ownership held.
- Next: founder answer to the single activation question (ref `codex/parser-p2-2-authorized-20261206`, previously absent). If yes: verify the pushed SHA equals the recorded commit, push that SHA to the new ref once, read CI, record the outcome, no retry.
- Do not: reuse a consumed ref, merge held PRs, change pins/thresholds/approved-assets.json, run anything native, claim qualification.

## Checkpoint — P2-2 activation consumed, stopped at security gate (AUTH-039, 6 December 2026)
- Done: one push of d91c105 to `codex/parser-p2-2-authorized-20261206`; run 47640820899 built twice (reproducible same-runner), inspected, rejected N1/N2/N3, passed Syft/components; Grype found 3 Critical + 28 High (0 KEV, no fixes) so `scan-gate` refused. Load and P1-P4 skipped; image never ran; no containers remained. Independent review ACCEPT WITH CORRECTIONS. Evidence: `development/evidence/parser-p2-2-run-2026-12-06/`.
- Not run: docker load identity, P1-P4. Reserved ref consumed; do not reuse, retry or alter d91c105 files for it.
- Next: founder chooses (stop; new fixed-package route with fresh authorization; or non-applicability evidence as a separate decision). Nothing native or any new ref without that authorization.

## Checkpoint — P2-3 fixed-package assessment complete (AUTH-040, 6 December 2026)
- Done: 19 CVEs mapped (13 fixed on Alpine 3.24 tracker, 3 libexpat no fix anywhere, 2 gcc no row, 1 glibc not applicable to musl); Alpine and Wolfi candidates assessed; independent review ACCEPT WITH CORRECTIONS; KEV gap recorded. Evidence: `development/evidence/parser-p2-3-fixed-package-assessment-2026-12-06/`.
- Not run: any download, install, build, scan or execution; no CI.
- Next: founder decides E1a (data-only Alpine closure, one day), alternative candidate, or stop.
- Checkpoint commit: `fde14ea4b9bcc9f31dbb40fa619a8cc268bcb6c5` on `codex/pdf-worker-glibc-base-proposal-2026-12-06` (pushed, remote SHA verified). Checks run: `validate_project.py` and `check_foundation.py` pass; tasks.json parses. No product or parser tests were run (records and read-only research only). Nothing uncommitted after the follow-up records commit.
