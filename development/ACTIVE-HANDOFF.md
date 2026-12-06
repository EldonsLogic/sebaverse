# Active handoff — 6 December 2026

Restart snapshot. Historical checkpoints are in Git history and `development/evidence/`.

- **Branch:** `codex/pdf-worker-glibc-base-proposal-2026-12-06` (PR 40, stacked on PR 39). Source tested for code: `6f60359` (CI run 47628794254 success, skeleton incl. PostgreSQL probe). Commits on this branch after `358a8fb` are records only (probe-record corrections, Parser P1 evidence, P2-1 evidence, snapshot rewrite, tasks.json evidence list).
- **Ownership:** no agent holds source ownership; no agents running. Scratch receipts are in gitignored `work/p1-debian/`, `work/p1-wheel/` and their `-scripts` folders.
- **Done this checkpoint:** reconciled the "probe not executed" records against CI logs (dated correction blocks in the four ingestion evidence files and WORK-LOG; the probe had run on c774ff4, df3f59e, ec730d8, 6a5e2a6, 6f60359); Parser P1 and P2-1 (AUTH-037, data-only; 25/25 hashes verified; review ACCEPT WITH CORRECTIONS; B1b recommended); snapshots rewritten.
- **Not run / unresolved:** P2-2; `base-files` download/inspection; wheel loading or execution; image build; maintainer-script execution; OpenSSL/glibc/Python CVE dispositions; `trixie-slim` digest; Python 3.13 worker-code compatibility; scanner qualification; official definitions; Rust crate inventory.
- **Do not** reuse a consumed ref, merge held PRs, change pins/thresholds/bindings/approved-assets.json, download packages or images, install or execute the wheel, or claim a scanner or parser is qualified, without a new authorization.
- **Next command:** `gh pr view 40 -R EldonsLogic/sebaverse` then read `development/evidence/parser-p2-1-result-and-p2-2-proposal-2026-12-06.md`. Only if the founder authorizes P2-2 (V3 = 14 of 25 + base-files, one CI attempt, new reserved ref), follow its scope and stop conditions.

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
