# Continue Sebaverse after AUTH-058 + local-alpha cleanup (8 December 2026)

Self-contained prompt for Antigravity, Codex or Claude; no chat history needed.

## Setup
- Repo `/Users/eldon/Documents/Sebaverse`. Branches: PR 40 `codex/pdf-worker-glibc-base-proposal-2026-12-06` (stacked on PRs 32-39); S2 records `codex/s2-bound-launcher-prep-2026-12-07` (head `b52bbf4a`); AUTH-053/054 `codex/clamav-definitions-rights-2026-12-07` (head `094190a7`); AUTH-055 `codex/tutoring-journey-2026-12-07`; AUTH-056 `codex/content-driven-alpha-2026-12-07` (checkpoint `15c93391`); AUTH-057 `codex/alpha-refinements-2026-12-07` (checkpoint `56e25c39`); PR 44 `codex/transfer-question-2026-12-08` → `codex/tutoring-journey-2026-12-07` (code `9c64c15a`, AUTH-058 + 8 Dec cleanup; all unmerged). Never push to `main`, never force-push, feature branches only, no attribution lines in commits or PR text. Do not merge held PRs #20-23 or PR 40.
- Read `AGENTS.md`, `development/CURRENT-STATE.md`, `development/QUALITY-BAR.md`, `development/ACTIVE-HANDOFF.md`; run `python3 tools/brief.py DEV-010`. Verify Git state and CI yourself; do not trust this file. Run Python on downloaded data with `-I`, in new empty directories.

## State (6 December 2026; later items below run to 7 December, AUTH-053)
- Ingestion broker and bridge: built, CI-tested (`6f60359`), typed registry-pinned scan verdicts. Scanner and parser images are NOT qualified. Official definitions, real uploads and F3 are held. `infra/scanner/approved-assets.json` is empty. Pins, thresholds (`critical=0, high=0, unknown=0, kev=0, ignored=0`) and review bindings are unchanged and must stay so.
- Parser route history:
  - P1, P2-1, P2-2 (AUTH-039, run 47640820899, ref `codex/parser-p2-2-authorized-20261206` **consumed**, stopped at scan gate: 3 Critical, 28 High, 0 KEV; image never loaded/run), P2-3 (AUTH-040) done.
  - **Alpine E1a (AUTH-041, data-only)** is complete: `development/evidence/parser-e1a-alpine-closure-2026-12-06/README.md` (pre-download manifest committed at `7a88b3a`; all 17 Alpine `v3.24/main/x86_64` `.apk`s and `pypdfium2 5.15.2` `musllinux_1_2_x86_64` wheel verified; concurrent disjoint inspection; independent review **ACCEPT WITH CORRECTIONS**, both minor corrections applied).
  - Key E1a result: minimal 4-package Alpine owned filesystem (`musl`, `python3`, `libffi`, `zlib`) cleanly omits `libexpat` and GPL-3 `readline` (11 `lib-dynload/*.so` pruned, 0 unmet `DT_NEEDED` across 70 ELFs, 0 control scripts/triggers, runtime-untested), **but** `auditwheel 6.8.2` bundled **Alpine GCC `14.2.0-r6` `libstdc++-5d72f927.so.6.0.33` and `libgcc_s-0cd532bd.so.1`** inside `pypdfium2.libs/` (declared in `dist-info/sboms/auditwheel.cdx.json`, loaded via `DT_RPATH=$ORIGIN/../pypdfium2.libs`). Alpine v3.24 cannot patch this vendored C++ runtime (`CVE-2026-95619`, `CVE-2026-102010`). **Recommendation: E1b is NOT justified on this wheel; hold E1b.**
- KEV gap: AUTH-039 fetched CISA KEV at runtime without saving it. Before ANY future CI scan (E1b or otherwise), the builder/gate must save the KEV JSON as an artifact and record `source_url`, `catalogVersion`, `dateReleased`, `count`, and `sha256` in the scan summary, and fail closed if missing or mismatched.

## Approvals still needed (founder only; none is granted)
1. **Option A (Recommended):** Hold E1b on the musllinux wheel; evaluate Candidate B (Wolfi glibc + `manylinux_2_17_x86_64` wheel, read-only security feed & static C++ runtime provenance check) or wait for an upstream `pypdfium2` musllinux wheel rebuilt on a patched GCC toolchain.
2. **Option B:** Authorize a diagnostic E1b scan-only attempt (only after KEV-provenance control + Alpine 4-package builder prep & independent review), knowing upfront that even a 0-High scan would not clear the known vendored GCC `14.2.0-r6` `libstdc++` finding.
3. **Option C:** Stop parser image work for now and keep the parser worker held.
(Any future native probe requires a separate authorization after a clean scan.)

## You may do without new authorization
Software-only work:
1. DONE (6 Dec, incl. integration into summaries/gate/controller; launcher change and KEV pin awaiting founder): KEV provenance control (`tools/proofs/kev_provenance.py`) and `workers/parser/scan_result_mapper.py`; both unwired. Remaining software: wire them in small reviewed changes (no CI run, no consumed ref) and get a second review of the post-review corrections.
2. DONE (7 Dec): legacy `attest_scan` removed; advisory-id gate fix reviewed and corrected. Proposals P1 (launcher, held file), P2 (KEV pin; fetch needs authorization) and P3 (broker/bridge accept only controller-signed scan results) are in `development/evidence/launcher-binding-proposal-2026-12-07/README.md`; AUTH-042 (7 Dec) authorizes all three as software only, in order P3 → P2 → P1; P3, P2 and P1 are done (section 6 of that README); live-validation decisions are listed in its section 7 and the final status table and next action in section 8. Status: preparation complete within authorized scope; do not start any fetch, pin, workflow change, scanner run or E1b work without a new authorization. Still not authorized: KEV fetch/real pin, workflow `--kev-pin` wiring, scanner runs, builds, CI activation, registry/approved-assets changes.
3. AUTH-043 (7 Dec) done:
   - 7-day pin age enforced;
   - first pin and evidence on branch `codex/kev-pin-initial-2026-12-07` (draft PR into PR 40);
   - AI review only.

   Pending founder decisions:
   - (a) the AI review was accepted as sufficient (it is still an AI review);
   - (b) merge PR 41;
   - (c) activation and refresh choices A1, A2 and R, in section 4 of `evidence/kev-pin-activation-refresh-proposal-2026-12-07.md`;
   - (d) the gates refuse this pin from 2026-12-11T18:49Z, and the pin expires 2026-12-14T11:21:00Z;
   - (e) the CDN headers were redacted; the unredacted record remains in public history.

   Do not refetch, merge or activate without that.
4. AUTH-044 (7 Dec):
   - PR 41 merged (`5fbdb657`).
   - A1 and the fetch script are done on branch `codex/kev-pin-a1-no-fetch-2026-12-07` (not merged; no PR unless the founder asks).
   - Next decision: A2, then A2b, per `evidence/kev-pin-a2-workflow-proposal-2026-12-07/README.md`.
   - Do not apply either patch, fetch, schedule, or touch `.github/` without that decision.
5. AUTH-045 (7 Dec): A1 + A2 + A2b are on draft PR 42 (CI 6/6 green on `40db9c5e`). Pending founder decisions:
   - (a) merge PR 42 into the PR 40 branch;
   - (b) authorize one KEV refresh (one GET per allowlisted URL with `tools/proofs/kev_fetch_once.py`, new pin chained to the current one, review, PR) before 2026-12-11T18:49Z if proof consumers are needed, and in any case before 2026-12-14T11:21Z, when `skeleton` turns red.

   No reserved proof runs, candidate runs, schedules, threshold or trigger-ref changes.
6. AUTH-046 (7 Dec): PR 42 is merged into the PR 40 branch as `55bda58bec1e3a97cefc7702b3913bb17f2fce44`; merge CI 6/6 green.
   - KEV pin accepted by proof consumers until 2026-12-11T18:49:17.5459Z, and by `skeleton`/F2 until 2026-12-14T11:21:00Z (then red until a refresh).
   - PR 40 stays unmerged.
   - Pending founder decisions:
     - (a) the recommended software step: the result-key custody proposal for `SCAN_RESULT_KEYS` (RISK-F3-004), records only, no key, install or execution; see "Next step toward the synthetic upload pipeline" in `CURRENT-STATE.md`;
     - (b) a KEV refresh authorization.
7. AUTH-047 (7 Dec): the key-custody proposal and retention reconciliation are done (documentation only).
   - Pending: the founder decision on S1 (section 9 of `evidence/scan-result-key-custody-proposal-2026-12-07.md`).
   - Do not generate or provision keys, install `cryptography`/PyNaCl, or implement S1 without that decision.
8. AUTH-048 (7 Dec): S1 is done and CI is green on `8957d4a2`; see `evidence/s1-result-key-custody-2026-12-07/README.md`.
   - Pending founder decisions:
     - (a) a KEV refresh before 2026-12-11 / 2026-12-14;
     - (b) automatic re-dispatch after a gate refusal that follows a spend;
     - (c) R1 real-key custody, later.
   - Do not create real keys, adopt `cryptography`, populate `SCAN_RESULT_KEYS` outside tests, or reverse migration 0010 within 180 s of a spend.
9. AUTH-049 (7 Dec): one KEV refresh done; draft PR 43 into the PR 40 branch, **unmerged**. Catalog unchanged (2026.12.04, byte-identical, 0 added / 0 removed); new chained pin expires 2026-12-14T13:56:00Z. Proof consumers still end 2026-12-11T18:49:17.5459Z; skeleton/F2 ends 2026-12-14T13:56:00Z once merged. See `evidence/kev-pin-refresh-2026-12-07/README.md`.
   - Pending founder decisions: (a) merge PR 43; (b) a further refresh once CISA publishes a newer catalog (the only way to extend proof consumers); (c) automatic re-dispatch, still not implemented; manual withdraw-and-re-upload stays the recovery.
   - Do not fetch again, merge PR 43 or PR 40, or touch triggers without authorization.
10. AUTH-050 (7 Dec): PR 43 merged into the PR 40 branch as `22e44efa`. KEV acceptance: proof consumers 2026-12-11T18:49:17.5459Z, skeleton/F2 2026-12-14T13:56:00Z. No further refresh is authorized.
   - Recommended next step: S2 bound-launcher diagnostic (see "Upload-pipeline blockers, reconciled" in `CURRENT-STATE.md`). Software prep with fake runners needs no new authorization; the workflow file and the single run do.
   - Do not start S2's workflow, push a ref or run a container without that authorization.
11. AUTH-051/AUTH-052 (7 Dec): S2 prepared (reviewed `394e5e6a0af3c11af9546da395c6a92438d1c791`) and run once. Ref `refs/heads/codex/scanner-s2-authorized-20261207` is **consumed**. S2 run 47855400655 (attempt 1, only run): **success**, 17/17 cases as expected, 6 real clamscan launches on the gated image `sha256:1a81d949…` (platform manifest), security gate 0 critical/high/unknown/KEV/ignored, no containers or networks left, no key material. Independent AI review ACCEPT WITH NOTES (0 blocking); 7 refusal cases pass by outcome only (reason not isolated). Not qualified; embedded-component inventory unresolved. Evidence: `development/evidence/scanner-s2-run-47855400655/README.md`.
   - ~~Pending founder decision~~ (resolved: AUTH-053 did the assessment, item 12). Was: the next step toward scanner qualification (R040), recommended: a records-only rights and provenance assessment of official ClamAV definitions; alternatives are a software-only follow-up (typed refusal reasons in the probe, the review nits) or R1 key custody.
   - Do not re-run S2, push or recreate that ref, download official definitions, change the registry or approved-assets, or claim qualification without a new authorization.
12. AUTH-053 (7 Dec): records-only definitions rights/provenance assessment done: `development/evidence/clamav-definitions-rights-assessment-2026-12-07/README.md`. Database licence and commercial-use terms are **unresolved** (no statement found; a `COPYING` member inside the containers is unread). Definitions rights are one blocker among several (§7).
   - AUTH-054: enquiry drafted, **not sent, held under AUTH-055** (no subscribe/send): `development/evidence/clamav-definitions-rights-assessment-2026-12-07/enquiry-draft.md` (recipient `clamav-users@lists.clamav.net`, public archive). Held; the founder decides later whether to send.
   - Recommended next decision (was): a founder-approved written enquiry to the ClamAV/Cisco Talos team on database licensing for internal commercial SaaS scanning (an external send; needs explicit approval of recipient and text). Alternatives: an authorized one-time FreshClam download to read only the `COPYING` member (no redistribution, no commit or artifact), or a software-only follow-up (internal reason codes, `--pull=never`, tmpfs `nodev`, `--memory-swap`).
   - Do not download definitions, contact Cisco/ClamAV, run a scanner or claim qualification without that authorization.
13. AUTH-055 (7 Dec): ClamAV enquiry **held**; focus is the tutoring journey. The connected alpha (`development/CONNECTED-ALPHA.md`) is the working journey (re-verified). Pending founder decision: AUTH-056 in `development/evidence/tutoring-journey-next-step-2026-12-07.md` §3. Do not change `backend/teaching_alpha/` or `web/src/teaching_alpha/` source without it.
14. AUTH-056 (7 Dec): content-driven alpha built (picker, registry, fractions + melting science lesson, numeric answers, two hints); contract `development/content-driven-alpha-contract.md`, evidence `development/evidence/content-driven-alpha-2026-12-07/README.md`. Correction cycles: content 1/2, code 1/2. Reviews AI only. Next: founder decision; do not label content educator-approved, do not merge PR 40.
15. AUTH-057 (7 Dec): melting v2 (prediction plus reason, three steps) and mobile choice stacking; contract `development/alpha-refinements-contract.md`, evidence `development/evidence/alpha-refinements-2026-12-07/README.md`. Code correction cycles 2/2 used (exhausted); content 1/2. Reviews AI only. Checkpoint `56e25c392a1b8184cdc737ba6ad6096be63eef9a`; no further implementation authorized; the founder is trying the alpha and will give product feedback. Reason-step exposure analysis: `development/evidence/alpha-refinements-2026-12-07/reason-exposure-check.md`.
16. 8 Dec: founder ruling: the melting reason question is guided practice, not independent evidence. Pending decision: AUTH-058 proposal `development/evidence/transfer-question-proposal-2026-12-08.md` (AI-reviewed, corrections applied). Do not implement without authorization.
17. AUTH-058 (8 Dec): authorized and built. Melting v3 transfer question (rusting in a sealed jar), explicit in-memory evidence record, support labels for both lessons, interface restart keeps the session. Contract `development/transfer-question-contract.md`, evidence `development/evidence/transfer-question-2026-12-08/README.md`. Correction cycles content 1/2, code 1/2; AUTH-057 allowance stays exhausted. Reviews AI only. Next: founder product feedback; open founder item: fractions intro «لوحدك». Do not merge PR 40.
14. Keep handover records current and read CI.

## Never without a new authorization
Reuse a consumed ref, retry AUTH-039, activate E1b or native probes, download new packages/images/wheels, install or run any candidate, download official definitions, use real uploads, edit `approved-assets.json`/pins/gates/thresholds, or make qualification claims.

## Checkpoint rules
After each unit update `CURRENT-STATE.md`, `ACTIVE-HANDOFF.md`, this file, `WORK-LOG.md`, `tasks.json` evidence, `APPROVALS.md`; commit, push, verify the remote SHA; append `Decisions.md` and `Log.md` in `/Users/eldon/Documents/SecondBrain/01-Projects/Sebaverse/` (no secrets). Run `python3 tools/validate_project.py`, `python3 tools/model_economics.py` (when docs change), and `python3 tools/check_foundation.py` + negative-fixture tests for record/foundation changes.
