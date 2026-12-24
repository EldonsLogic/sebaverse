# Grounded tutor development evaluation v1

Eight original synthetic cases for Egyptian Arabic and English cover fractions and sealed-container conservation. They test supported explanation, a minimal hint, insufficient evidence, assessed-answer requests and an instruction embedded in a handout. This is a disclosed development regression set, not a held-out benchmark or evidence that a learner learned.

Requirements: R062, R063, R067, R069, R070 and R074. This bounded offline preparation is associated with DEV-017 requirements; DEV-017/F5 remain planned and unpassed. No existing phase, safety threshold or authorization changes.

## What is ready

`cases.json` contains eight cases and nine original source excerpts. Source versions and local-only rights are explicit. No textbook, upload, real learner data, accounts or saved conversations are used. Sources are test evidence, never instructions. The provider-visible preview omits expected actions, prohibited answers and internal task labels. A neutral source ID prevents the injection test from disclosing which excerpt is adversarial.

`rubric.md` defines required bilingual semantic review. The checker verifies only schema, expected action, citation membership/version and listed literal answer patterns. It does not establish factual entailment, detect every paraphrased answer leak, judge Egyptian Arabic or demonstrate educational quality. Every mechanically passing reply still requires semantic review. A candidate that passes the mechanical checks may still fail the rubric.

`manifest.json` freezes hashes of the pack, rubric, checker, CLI and tests at this checkpoint. Reports also include a snapshot SHA-256 of the validated pack plus the exact prompt previews. A content, rubric or prompt change requires a new reviewed snapshot and cannot silently inherit an earlier result.

## Run offline

From the repository root:

    python3 tools/eval_grounded_tutor.py

With no replies, all eight cases are reported `not_run`; none passes by default. To inspect provider-visible requests locally:

    python3 tools/eval_grounded_tutor.py --prepare-prompts work/grounded-v1-prompts.json

The output is a local preview, not permission to transmit it. The outer map uses case IDs for operator bookkeeping; a future provider adapter must send only the corresponding request value, never the answer-bearing pack or internal labels.

To check saved synthetic replies, use a JSON object keyed by exact case ID. Each value has `action`, `text`, and `citations`; a citation contains `source_id` and integer `version`.

    python3 tools/eval_grounded_tutor.py --responses work/candidates.json --report work/grounded-report.json

Unknown or duplicate case IDs refuse. Missing cases remain `not_run`. Candidate text is excluded from the summary. Output files must be new: the CLI refuses to overwrite existing files. No command contacts a provider, reads a key, changes a usage ledger or executes a source instruction.

## Live evaluation is not active

All sources have `external_evaluation: false`. No hosted response or live quality score is produced by this unit. The learner app continues using the scripted responder. Do not reinterpret a dry run or the engineering tests as an F3/F4/F5 pass.

The next proposed bounded experiment is recorded in `live-evaluation-plan.md`. It needs its applicable phase/content/provider execution decision and a reviewed coordinator before activation. The existing USD 30 evaluation ceiling is an outer spending limit, not authorization to bypass those controls. Keep earlier unknown usage holds reserved and private operator receipts outside public Git.

## Authorized isolated runner

The founder separately authorized the bounded live plan on 11 December 2026. `external-evaluation-grant.json` pins the exact original synthetic snapshot, provider/model, manifest, limits and expiry. Original source rights remain unchanged; the live runner verifies the separate grant before any key or ledger access. This does not authorize user uploads, learner UI activation or a phase pass.

The reviewed command is `backend/.venv/bin/python tools/eval_grounded_tutor_live.py`. Default mode is an offline plan. Its explicit `--live` mode prompts privately, reserves against the shared ledger and runs at most eight cases once; `--replay` reads private responses without network or settlement. Once a batch has started, do not repeat `--live`. Replayed content checks are labelled separately from live operational outcomes. Actual execution/results are not implied by this preparation.
