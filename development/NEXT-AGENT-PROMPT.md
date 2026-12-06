# Continue Sebaverse (DEV-010 parser route) after the P2-3 assessment

Self-contained prompt for Antigravity, Codex or Claude; no chat history needed.

## Setup
- Repo `/Users/eldon/Documents/Sebaverse`, branch `codex/pdf-worker-glibc-base-proposal-2026-12-06` (PR 40, stacked on PRs 32-39). Never push to `main`, never force-push, feature branches only, no attribution lines in commits or PR text. Do not merge held PRs #20-23.
- Read `AGENTS.md`, `development/CURRENT-STATE.md`, `development/QUALITY-BAR.md`, `development/ACTIVE-HANDOFF.md`; run `python3 tools/brief.py DEV-010`. Verify Git state and CI yourself; do not trust this file. Run Python on downloaded data with `-I`, in new empty directories.

## State (6 December 2026)
- Ingestion broker and bridge: built, CI-tested, typed registry-pinned scan verdicts. Scanner and parser images are NOT qualified. Official definitions, real uploads and F3 are held. `infra/scanner/approved-assets.json` is empty. Pins, thresholds (critical=0, high=0, unknown=0, kev=0, ignored=0) and review bindings are unchanged and must stay so.
- Parser route history: P1 and P2-1 done (data-only). P2-2 (Debian trixie owned image) was prepared (AUTH-038) and activated once (AUTH-039, run 47640820899, commit d91c105, ref `codex/parser-p2-2-authorized-20261206` **consumed**). It passed build, reproducibility, inspection, negative controls, Syft and components, then the scan gate refused: 3 Critical, 28 High, 0 KEV, no Debian fixes. Image never loaded or run; P1-P4 never ran. Record: `development/evidence/parser-p2-2-run-2026-12-06/README.md`.
- KEV gap: that run fetched the CISA KEV catalog at runtime without saving it, so `kev_matches: 0` cannot be re-verified. Any future experiment must save the KEV JSON and record URL, catalogVersion/dateReleased, entry count and sha256 in the scan summary, and the gate must refuse without them (builder change in `tools/proofs/parser_debian.py` or its successor; needs review before use).
- P2-3 (AUTH-040, read-only) assessed fixed-package suppliers: `development/evidence/parser-p2-3-fixed-package-assessment-2026-12-06/README.md` (reports, CVE map, independent review ACCEPT WITH CORRECTIONS). Result: Alpine v3.24 (python3 3.14.10-r2, expat 2.11.0-r0, musl 1.2.6-r3, musllinux pypdfium2 5.15.2) ranked first for provenance and method fit; Wolfi second. 13 of the 19 blocking CVEs have Alpine tracker fixes; 3 libexpat ids (141595, 141596, 137992) have no fix anywhere and Alpine `python3` hard-depends on libexpat; 2 gcc ids have no row; neither candidate is shown to clear the gate.

## Approvals still needed (founder only; none is granted)
1. E1a: data-only Alpine closure (fetch signed APKINDEX, exact apks, musllinux wheel as data; verify signatures/hashes; read wheel ELF NEEDED and licences; decide libexpat/pyexpat pruning and libstdc++ need). One engineering day, no CI.
2. E1b (only after E1a and fresh authorization): one CI attempt on a new absent ref, build plus scan only, no execution, KEV captured.
3. Any native probe: a third authorization.
Alternatives the founder may choose: Wolfi or Ubuntu candidate, a separate non-applicability decision (evidence only, never a waiver), or stop.

## You may do without new authorization
Software-only work: the production scan-verdict controller from the A3 mapper and `ScanVerdict.from_run`; the KEV-capture builder change (write it, test it, do not run anything native or in CI on a new ref); keep records current; read CI.

## Never without a new authorization
Reuse a consumed ref, retry AUTH-039, download packages/images/wheels, install or run any candidate, official definitions, real uploads, edits to approved-assets, pins or gates, qualification claims.

## Checkpoint rules
After each unit update CURRENT-STATE, ACTIVE-HANDOFF, this file, WORK-LOG, tasks.json evidence, APPROVALS; commit, push, verify the remote SHA; append `Decisions.md` and `Log.md` in the vault at `/Users/eldon/Documents/SecondBrain/01-Projects/Sebaverse/` (no secrets). Run `python3 tools/validate_project.py` and `python3 tools/check_foundation.py` for record changes.
