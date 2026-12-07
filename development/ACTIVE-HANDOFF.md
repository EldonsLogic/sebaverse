# Active handoff — 7 December 2026

Restart snapshot. Historical checkpoints are in Git history and `development/evidence/`.

- **Branch:** `codex/pdf-worker-glibc-base-proposal-2026-12-06` (PR 40, stacked on PR 39). Code last tested by CI: `6f60359`. Everything after is records, evidence, the P2-2 builder/workflow (run once) and this assessment. The full SHA of this checkpoint is in the latest entry below and `git log`.
- **Ownership:** no agent holds source ownership; no agents running. Scratch (gitignored): `work/e1a-meta/`, `work/e1a-data/`, `work/e1a-extract/`, `work/p2-2-run/`, `work/p2-3/`, earlier `work/p1-*`, `work/p2-*`.
- **Parser state (6 December 2026):** P1, P2-1, P2-2 (AUTH-039, consumed, stopped at scan gate), and P2-3 (AUTH-040) done. **Alpine E1a (AUTH-041, data-only)** is complete (`development/evidence/parser-e1a-alpine-closure-2026-12-06/README.md`, independent review **ACCEPT WITH CORRECTIONS**, both minor corrections applied): pre-download manifest committed at `7a88b3a`; all 17 Alpine `v3.24/main/x86_64` `.apk`s (0 scripts/triggers/special bits) and `pypdfium2 5.15.2` `musllinux_1_2_x86_64` wheel passed cryptographic verification; minimal 4-package owned filesystem (`musl`, `python3`, `libffi`, `zlib`) can omit `libexpat` and GPL-3 `readline` (11 `lib-dynload/*.so` pruned, 0 unmet `DT_NEEDED` across 70 retained ELFs, runtime-untested), **but** `auditwheel 6.8.2` bundled Alpine GCC `14.2.0-r6` `libstdc++-5d72f927.so.6.0.33` and `libgcc_s-0cd532bd.so.1` inside `pypdfium2.libs/` (`auditwheel.cdx.json`, `DT_RPATH=$ORIGIN/../pypdfium2.libs`), which Alpine v3.24 cannot patch (`CVE-2026-95619`, `CVE-2026-102010`). **Recommendation: E1b is NOT justified on this wheel; hold E1b.**
- **KEV:** the AUTH-039 run did not save the KEV catalog; `kev_matches: 0` cannot be re-verified. Future experiments must save the KEV JSON artifact and record URL, `catalogVersion`/`dateReleased`, count and sha256 in the scan summary, and the gate must refuse without them (software-only builder/gate change, to be reviewed before any future CI scan).
- **Not run / unresolved:** any candidate install/import/execution/build/CI (E1b held, docker load, P1-P4), wheel-vendored GCC `14.2.0-r6` `libstdc++` CVEs (`CVE-2026-95619`, `CVE-2026-102010`), bundled PDFium statically linked libraries (heuristic inventory only), Python 3.14 worker runtime compatibility, definitions rights, scanner qualification, Rust crate inventory, external-redistribution notice assembly (16/17 Alpine APKs omit license files; wheel bundles 37 license files including GPLv3 + GCC Runtime Library Exception 3.1).
- **Software units done (6 Dec):** KEV provenance control and `map_scan_run` scan mapper, tested and reviewed (see `evidence/software-kev-and-scan-mapper-2026-12-06/README.md`). Next software step, needing a separate small reviewed change: wire `kev_provenance` into `summarize_scan`/parser_debian gate and `map_scan_run` into the controller; re-review the corrections. No agents running.
- **Integration done (6 Dec):** see evidence README second section. Next: founder go-ahead for the `scanner_a3.py` launcher change (proposal in that README); decide KEV catalog pin/min_count; ~~rewrite 32 `attest_scan` tests then remove it~~ (done 7 Dec, see next line). No agents running.
- **7 Dec checkpoint:** legacy `attest_scan` removed (tests migrated, mutation-checked); KEV advisory-id fix independently reviewed and 3 corrections applied; second independent review of removal + corrections recorded in `evidence/launcher-binding-proposal-2026-12-07/README.md`. Consolidated proposal there: P1 launcher binding (held file, founder go-ahead), P2 KEV catalog pin (code: confirm; fetch: separate authorization), P3 broker/bridge accept only controller-signed results (DEV-010 scope, confirm). No agents running. Next: founder decision on P1-P3.
- **AUTH-042 in progress (7 Dec):** founder authorized P3 → P2 → P1 software changes (APPROVALS.md AUTH-042). Ownership now: P3 worker owns `workers/parser/scan_result_envelope.py` (new), `scanner_controller.py`, `scanner-controller-contract.md`, `backend/modules/ingestion/{service,authority_bridge}.py`, `backend/tests/ingestion/`; P2 worker owns `tools/proofs/{kev_provenance,kev_pin,scanner_alpine,postgres_option_c,parser_debian}.py`, `tools/security/check_reports.py`, `tools/tests/`. P1 (`tools/proofs/scanner_a3.py`) starts only after P3 is reviewed and checkpointed. Uncommitted worker edits are unreviewed; if this session ends, re-run tests and review before committing. F2 pin design: required in `standard` scope; in `synthetic-ci` a missing pin is recorded `unpinned` (keeps current CI), a supplied pin must verify.
- **AUTH-042 checkpoint (7 Dec):** P3 and P2 committed separately, each independently reviewed (ACCEPT WITH CORRECTIONS) with corrections verified by a third read-only agent (VERIFIED WITH NOTES; its 3 minor test gaps closed and mutation-checked). Tested tree (P3+P2 together): ingestion 1212 passed/56 skipped; backend 1679 passed/57 skipped; tools/tests 584 OK; KEV tests OK on py3.12; validate/foundation/economics exit 0. Unreviewed: the 3 last test-gap fixes (race-widening set, forged-source pin test, static-lint update/exec rule). No agents running. Next: P1 launcher prep (`tools/proofs/scanner_a3.py`, mapper canary/known-count inputs, tests). Recovery branch `codex/checkpoint-auth042-p3-p2-unreviewed-20261207` (e9fd836a) is superseded; do not treat it as reviewed.
- **P1 in progress (7 Dec):** one worker owns `tools/proofs/scanner_a3.py`, `tools/tests/test_scanner_a3.py`, `workers/parser/{scan_result_mapper,scanner_controller}.py`, `scanner-controller-contract.md` and the mapper/controller tests. Preparation edits only, fake runners, no docker. Uncommitted P1 edits are unreviewed.
- **AUTH-042 complete (7 Dec):** P3, P2, P1 done as software only, each independently reviewed (ACCEPT WITH CORRECTIONS) with corrections verified (VERIFIED WITH NOTES); last three P1 notes fixed but not re-reviewed. No agents running. Recovery branches `codex/checkpoint-auth042-p3-p2-unreviewed-20261207` and `codex/checkpoint-auth042-p1-unreviewed-20261207` are superseded snapshots, never reviewed. Next: founder decisions in section 7 of `evidence/launcher-binding-proposal-2026-12-07/README.md`.
- **FINAL (7 Dec), AUTH-042: preparation complete within authorized scope.** Code `f6294aaa6ef96df334a61317d32008bf6c63a79e`; records commit follows. Tests after the timeout and reader-exception fixes: ingestion 1322/56 skipped, backend 1789/57, tools 645 OK, KEV py3.12 OK, doc checks exit 0; CI green on `b54072b1` (f6294aaa runs cancelled by concurrency; tree identical except WORK-LOG). Those last fixes were **not** independently reviewed. Binary-path labels: established by inspection that they never reach filesystem/exec except from hard-coded constants (section 8 of `evidence/launcher-binding-proposal-2026-12-07/README.md`). Held: live KEV fetch/pin, workflow `--kev-pin`, image pin/registry, key provisioning, definitions rights, scanner execution, E1b, qualification. No agents running. Next: founder decision (recommended AUTH-043: KEV window + reviewer + one data-only KEV acquisition and pin PR).
- **AUTH-043 done (7 Dec), draft PR 41 (https://github.com/EldonsLogic/sebaverse/pull/41), unmerged:** branch `codex/kev-pin-initial-2026-12-07` (from `ec37ac4c`).
  - Contents:
    - 7-day max pin age (`0c5197e5`);
    - first pin `infra/security/kev-pin.json` (catalog 2026.12.04, 1814 CVEs, sha256 `ae395f25…d7e6`, expires 2026-12-14T11:21:00Z);
    - evidence `development/evidence/kev-pin-initial-2026-12-07/README.md`.
  - Review: the founder accepted the **AI review** (Claude Opus 5.5) as sufficient for this checkpoint. It is recorded as AI only, with no human review and no authentication of CISA's catalog.
  - Follow-up: location-revealing CDN header values in `raw/fetch-record.json` were redacted (README section 8); catalog bytes and hashes are unchanged. The unredacted record stays in public history at `738c401a` and `6ca49127` (no force-push).
  - Proposal for activation and refresh: `development/evidence/kev-pin-activation-refresh-proposal-2026-12-07.md`.
    - With the pin, the gates refuse from 2026-12-11T18:49Z (dateReleased + 7 days).
    - The `summarize-scan` CLI would fetch live unless A1 lands.
    - `skeleton.yml` already downloads the KEV catalog unpinned on every push and PR. This predates AUTH-043, and it ran for PR 41's pushes.
  - Second AI review (Claude Opus 5.5) of PR 41 at `7bcaeea6`: READY WITH NOTES, nothing blocking; all 7 notes were applied as record/proposal wording only.
  - Not merged, not activated; workflows unchanged; no fetch or schedule. Next: founder decisions in section 4 of the proposal, and merge of PR 41.
- **PR 41 merged (7 Dec):** merge commit `5fbdb657eeb9217bd490a5c8a7455a71037c522d` on `codex/pdf-worker-glibc-base-proposal-2026-12-06` (parents `ec37ac4c`, `d151060f`); CI was green on `d151060f` (6/6). PR 40 stays draft and unmerged; `main` unchanged (`eaf7a880`).
- **AUTH-044 A1 done (7 Dec), branch `codex/kev-pin-a1-no-fetch-2026-12-07`** (from `5fbdb657`). Final SHA: see WORK-LOG and `git log`.
  - `resolve_kev` never downloads: `_fetch_kev_bytes` and `fetcher` are removed.
  - It requires the pin first, then committed bytes or a path (`--kev-json` on all three `summarize-scan` CLIs).
  - The digest is checked before parsing.
  - Retrieval time and source come from the pinned source that served those bytes; any other caller time fails with `kev_fetched_at_mismatch`.
  - The 7-day `fetched_at`/`dateReleased` limits and pin expiry are unchanged. The committed pin stops passing the proof gates after 2026-12-11T18:49Z (`dateReleased` + 7 days) and expires 2026-12-14T11:21Z.
  - `tools/proofs/kev_fetch_once.py` records headers from an allowlist only: no location headers, CDN request IDs or X-Cache, and exception text capped. It is not referenced by CI or tools.
  - Review: AI (Claude Opus 5.5), ACCEPT WITH CORRECTIONS, 0 blocking. Corrections 1–5 applied and mutation-checked. Verification by a second AI agent is recorded in WORK-LOG.
  - Tests: tools 665 OK; KEV tests on py3.12 OK; ingestion 1322/56 skipped; backend 1789/57; doc checks exit 0.
  - Proof workflows still call `summarize-scan` without `--kev-pin`/`--kev-json`, so they would refuse (fail-closed). They run only on consumed reserved refs.
- **AUTH-045 (7 Dec), being pushed:** A1 + A2 + A2b on `codex/kev-pin-a1-no-fetch-2026-12-07`, with a PR into the PR 40 branch (not to be merged).
  - `.github` diff = `a2-proof-workflows.patch.txt` + `a2b-skeleton-v2.patch.txt`. `on:` blocks are unchanged and no consumed ref was touched.
  - `skeleton` has no live KEV download: it copies the committed `source-1.bytes`, and `SEBAVERSE_KEV_PIN` is set step-level on the policy and smoke steps.
  - Reviews (AI, Claude Opus 5.5):
    - combined diff: NOT READY, 1 blocker (the smoke-step replay would fail without the pin) — fixed;
    - re-review: READY WITH NOTES, 0 blocking; both notes applied (CI-mode replay test, per-case refusal assertions).
  - Effective acceptance: proof consumers until 2026-12-11T18:49:17.5459Z; skeleton/F2 until 2026-12-14T11:21:00Z.
  - Local: tools 675 OK (also with `GITHUB_ACTIONS=true`), KEV tests on py3.12 OK, ingestion 1322, backend 1789, doc checks exit 0.
  - **CI on `40db9c5e` (pushed, PR 42 https://github.com/EldonsLogic/sebaverse/pull/42, draft into the PR 40 branch): 6/6 success.** Runs: foundation 47818238503/47818280754, dependencies 47818238599/47818281025, skeleton 47818238381/47818280824.
    - The skeleton log shows `cp …/source-1.bytes work/f2-security/kev.json`, the policy step reporting `kev_pin_status: "verified"`, and the PostgreSQL smoke step succeeding with the same pin.
    - No KEV download step ran. The KEV URL appears only as a `source_url` label in offline test output.
    - The rest of CI still uses the network (installs, the Grype DB, Playwright).
  - Not merged; PR 40 not merged. Recommendation: merge PR 42 into the PR 40 branch on founder approval, and plan an authorized refresh before 2026-12-11T18:49Z (proof consumers) and 2026-12-14T11:21Z (when `skeleton` turns red).
- **AUTH-046 (7 Dec): PR 42 merged into the PR 40 branch.**
  - Verified before the merge: head `480109bc1e1deb4bf13db5d520118400947c4c46`; 6/6 checks green on it (runs 47819084083/84259/84884 push, 47819088606/88339/88275 pull_request); no later commits; base `5fbdb657` unchanged.
  - Merge commit **`55bda58bec1e3a97cefc7702b3913bb17f2fce44`** (parents `5fbdb657`, `480109bc`; tree equal to the PR head). No force-push. `main` is still `eaf7a880`; PR 40 is open, draft and unmerged.
  - **Merge CI on `55bda58b`: 6/6 success.**
    - push: foundation 47821234275, dependencies 47821234282, skeleton 47821234372;
    - pull_request (PR 40): foundation 47821250498, dependencies 47821250327, skeleton 47821250305.
    - The skeleton push log shows `cp …/source-1.bytes work/f2-security/kev.json`, `kev_pin_status: "verified"` and the smoke step succeeding. No KEV download step ran. The rest of CI still uses the network.
  - **Effective KEV deadlines for the committed pin:**
    - proof `summarize-scan` and parser `scan-gate`: accepted until **2026-12-11T18:49:17.5459Z**, then `dateReleased is stale`;
    - `skeleton`/F2 `check_reports`: accepted until **2026-12-14T11:21:00Z**, then `kev_pin_expired`. From then, every `skeleton` run on the PR 40 branch and its descendants is red until an authorized refresh lands.
  - Not authorized: refresh fetch, schedule, proof runs, candidate execution, registry admission, threshold change or qualification.
  - Next-step assessment and recommendation: `CURRENT-STATE.md` "Next step toward the synthetic upload pipeline".
- **AUTH-047 (7 Dec): result-key custody proposal and retention reconciliation, documentation only.**
  - Proposal: `development/evidence/scan-result-key-custody-proposal-2026-12-07.md`. Crypto rights notes: `development/evidence/scan-result-key-custody-crypto-rights-2026-12-07.md`.
  - **Trust boundary:**
    - HMAC lets every key holder forge.
    - Ed25519 stops verifier-only holders from signing.
    - Neither protects against a compromised signer, a verifier that skips verification, or same-process code.
  - **Recommended for the synthetic milestone, option A:**
    - per-scanner HMAC keyring with `key_id` and `not_after`, `alg` taken from the keyring entry;
    - envelope v3 (`key_id` and `environment` signed);
    - strict, default-disabled file loader;
    - durable invocation spend committed before the gate.
    - Ed25519 (`cryptography`) is the production path once the controller has its own OS identity.
  - **Decision requested:** authorize **S1**, a software change with test keys only. Real keys and dependency adoption are **R1**, separate and not requested now.
  - **Retention:** U25/AUTH-015 are preserved and the code matches them. The remaining founder/G3 gap is the fields, access and lifetime of post-purge records, plus backup expiry and replay after restore (D015). Two imprecise records were corrected (CURRENT-STATE line; appended note in `consent-cleanup-acceptance.md`).
  - **Review:** AI (Claude Opus 5.5) ACCEPT WITH CORRECTIONS, 1 blocking finding (spend-before-gate ordering). All 12 findings applied; verification is in WORK-LOG.
  - Nothing executed; no key, dependency, registry or KEV action. PR 40 unmerged.
- **AUTH-048 S1 done (7 Dec), software only.** Evidence: `development/evidence/s1-result-key-custody-2026-12-07/README.md`. Code tested by CI: `8957d4a2`.
  - **What it adds:** keyring and fail-closed loader; envelope v3 with signed `key_id`/`environment` and the algorithm owned by the server; controller, broker and bridge integration; durable spend (migration `0010`, unique invocation and dispatch, committed before the gate).
  - **Reviews (AI, Claude Opus 5.5):** units A, B and C each ACCEPT WITH CORRECTIONS; corrections verified; the post-CI probe fixes were re-checked as VERIFIED WITH NOTES.
  - **Local:** ingestion 1549 passed / 56 skipped; backend 2016; tools 675 OK; migrations clean.
  - **CI on `8957d4a2`: 6/6 success.** The real PostgreSQL probe has 98 cases, including the 8 replay cases: restart, unique dispatch, race, holding commit and rollback, refusal after spend with withdraw recovery, ambiguous commit, reverse guard, constraints.
  - **Rollback limit:** reversing 0010 loses consumption history. It is safe only 180 s after the last spend, with code and schema rolled back together.
  - **Unchanged:** no real keys, crypto dependency, scanner run, registry admission, real uploads, KEV refresh or qualification. PR 40 is draft and unmerged; thresholds are unchanged.
  - **Open founder decision:** should a gate refusal after a spend (including transient `epoch_mismatch`/`reconciliation_required`) become a scan failure that re-dispatches automatically? Today the upload stays `processing` until withdrawn and re-uploaded.
  - No agents are running.
- **AUTH-049 KEV refresh (7 Dec), draft PR 43 (https://github.com/EldonsLogic/sebaverse/pull/43) into the PR 40 branch, unmerged.** Branch `codex/kev-pin-refresh-2026-12-07`, refresh commit `5d7160c05d54557d423d60dd11691de8c2b6fa66` (remote verified). Evidence: `development/evidence/kev-pin-refresh-2026-12-07/README.md`.
  - **Result:** one GET per allowlisted address, no retries, both 200. CISA has published nothing newer: catalog 2026.12.04, bytes identical to the previous pin, 0 added / 0 removed. The new pin chains to the old one (`previous_pin_sha256` `60ddaf6a…`). Allowlisted headers only.
  - **Effective deadlines:** proof consumers **2026-12-11T18:49:17.5459Z (unchanged; `dateReleased` did not move)**; skeleton/F2 **2026-12-14T13:56:00Z** (was 11:21:00Z) once PR 43 is merged; the F2 30-day limit is 2027-01-03. Until merge, the PR 40 branch keeps the old pin (skeleton end 2026-12-14T11:21:00Z).
  - **Review (AI, Claude Opus 5.5):** ACCEPT WITH CHANGES, 0 blocking; 3 applied, 1 earlier finding recorded (`EffectiveExpiry` uses a cwd-relative pin path).
  - **Local:** tools 677 OK; ingestion 1549/56 skipped; doc checks exit 0. **CI:** 6/6 success on `5d7160c0` (push and pull_request: foundation, dependency readiness, skeleton).
  - **Unchanged:** manual withdraw-and-re-upload stays the recovery after a gate refusal that follows a spend; automatic re-dispatch was not implemented. No proof runs, scanner, candidates, real keys, registry or qualification changes. No agents running.
- **AUTH-050 (7 Dec): PR 43 merged** into the PR 40 branch as `22e44efa5a626fce04d243df0d1bc89242c87d00` (parents `5f6c98f2`, `7634992e`), guarded on head `7634992e` with 6/6 green and no extra commits; no force-push. Merge CI: 6/6 success on `22e44efa` (push and PR 40 pull_request: foundation, dependency readiness, skeleton). KEV acceptance on this branch: proof consumers **2026-12-11T18:49:17.5459Z** (unchanged), skeleton/F2 **2026-12-14T13:56:00Z**. PR 40 is draft and unmerged. No further refresh, schedule or policy change is authorized. Blockers reconciled in `CURRENT-STATE.md` ("Upload-pipeline blockers, reconciled"). No agents running.
- **AUTH-051 S2 preparation (7 Dec), in progress.** Branch `codex/s2-bound-launcher-prep-2026-12-07` (from `f1567b1d`), code head `5e6ed589daaa45ade27f5af243cad5db5c50b503` (remote verified). Evidence: `development/evidence/s2-bound-launcher-preparation-2026-12-07/README.md`. CI on `5e6ed589`: 3/3 success (runs 47845586762, 47845586696, 47845586664; the skeleton real-PostgreSQL smoke ran the simulated S2 probe). The first push `2d69a7d5` failed skeleton because it edited the review-bound `tools/run_postgres_smoke.py`; reverted. Independent AI review of `5e6ed589`: CHANGES REQUIRED (1 blocking: one attempt was per run, not per ref; 6 should-fix; 4 nits). All corrections applied in the next commit (ref-creation guard, leak check on every path, launch-count check, SBOM/Grype digest binding, embedded-inventory flag, 600 s command timeout, teardown JSON, single loaded image, identity check, README); re-check pending. Reserved ref `codex/scanner-s2-authorized-20261207` has never been pushed; do not push it without the founder's activation answer.
- **Do not** reuse a consumed ref, activate E1b or native probes, merge held PRs, change pins/thresholds/bindings/approved-assets.json, install or run anything native, or claim a scanner or parser is qualified, without a new authorization.
- **Next action (7 Dec, after AUTH-050):** founder decisions.
  - (1) **S2 bound-launcher diagnostic** (recommended): one authorization for a new workflow on a fresh ref plus one push, so the real candidate scanner's output crosses the signed-result boundary into the release gate. Software prep (CLI mode, fake-runner tests, review) needs no new authorization. Details in `CURRENT-STATE.md`. A KEV-pinned scan step would need to finish before 2026-12-11T18:49Z.
  - (2) **Re-dispatch after a refusal:** whether a refusal after a spend should re-dispatch (S1 README).
  - (3) **R1 real-key custody:** later; needs the controller to have its own OS identity first.
  - The parser E1a Options A/B/C question remains open. Read `development/NEXT-AGENT-PROMPT.md`.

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

## Checkpoint — Alpine E1a data-only closure & wheel inspection complete; E1b NOT justified (AUTH-041, 6 December 2026)
- Done: pre-download manifest and verification plan committed (`7a88b3a`) before downloading; 17/17 Alpine `v3.24/main/x86_64` `.apk`s (13,873,904 B; 0 control scripts/triggers/special bits) and `pypdfium2-5.15.2-py3-none-musllinux_1_2_x86_64.whl` (5,193,509 B; 92/92 RECORD verified) passed full cryptographic verification; concurrent disjoint inspection (`alpine-closure-and-pruning.md`, `proposed-minimal-files.json`, `wheel-and-licensing.md`) and independent review (`independent-review.md`, **ACCEPT WITH CORRECTIONS**, 2 minor corrections applied) completed. Minimal 4-package filesystem (`musl`, `python3`, `libffi`, `zlib`) omits `libexpat` + GPL-3 `readline` (11 `lib-dynload/*.so` pruned, 0 unmet `DT_NEEDED` across 70 ELFs), but wheel vendors Alpine GCC `14.2.0-r6` `libstdc++-5d72f927.so.6.0.33` and `libgcc_s-0cd532bd.so.1` (`auditwheel.cdx.json`), unpatchable by Alpine v3.24 (`CVE-2026-95619`/`CVE-2026-102010`). Evidence: `development/evidence/parser-e1a-alpine-closure-2026-12-06/README.md`.
- Not run: any package install, wheel import, binary/script execution, image build/load, CI run, or native probe; E1b not activated.
- Next: founder chooses Option A (hold E1b on musllinux wheel, do zero-auth KEV-control + scan-verdict controller work, and evaluate Wolfi/manylinux or wait for rebuilt wheel), Option B (diagnostic E1b scan-only after KEV-control/builder prep), or Option C (stop parser image work).
