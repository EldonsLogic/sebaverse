# Current checkpoint — 11 December 2026

- Active branch: `codex/grounded-eval-pack-2026-12-11`, based on provider handover `9590b1d` (draft PR #58; six checks passed). Main last verified `84d25dfd`. Provider PRs #53–58 remain unmerged; no merge authorization.
- Added eight original synthetic development cases in Egyptian Arabic/English, a semantic review rubric, pure offline prompt/checker CLI and pinned manifest. This is isolated preparation associated with DEV-017; F5 remains planned and unpassed.
- The preview omits hidden answers, expected actions and internal task labels. Sources are untrusted data, not instructions. Mechanical checks cover schema/action, exact source versions and listed literal answer leaks; all replies still need semantic review.
- Final backend tests: 1,862 passed, 15 skipped; 30 focused tests independently passed after correcting prompt-label leakage. Tools suite and document/economics/foundation checks are recorded in the evidence folder. No live model, key, new spend, dependency or ledger mutation in this unit.
- Default CLI reports all eight cases not run. A local prompt preview was generated only in gitignored work/. Pack/checker/rubric/tests hashes are frozen in `evals/providers/grounded_v1/manifest.json`; reports also bind exact case/prompt snapshots.
- Next: inspect this branch's actual CI, then resolve the scoped execution/content/provider decision and build a reviewed coordinator for the inactive eight-case live plan. All source rights remain external_evaluation=false. No learner UI activation or quality score is implied.
- Prior private operator outcomes remain only in gitignored `work/api-connection-private-note.md`; preserve receipts and unknown holds. Claude USD 30 aggregate/Gemini free-tier-only ceilings are unchanged; do not reinstate a local model.
- Untracked `.claude/` is untouched. Upload, scanner, parser and F3/F4/F5 holds remain. Read ACTIVE-HANDOFF and NEXT-AGENT-PROMPT before continuing.
