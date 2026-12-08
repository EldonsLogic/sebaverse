# Current state — 7 December 2026 (DEV-010, F3 held)

Snapshot only. History lives in `development/evidence/`, `WORK-LOG.md`, `APPROVALS.md` and Git. Last refreshed after S1 (AUTH-048).

## Product focus (AUTH-055, 7 December 2026)
- **Try it:** the connected local teaching alpha (AUTH-023, on `main`) completes an authored lesson → learner answers → hint → server-checked feedback → honest session summary. Re-verified 7 Dec: `make test-alpha` 15 passed, `make alpha-build` same reviewed hashes, `make alpha-serve` on `127.0.0.1:5175`, browser smoke 34/34, manual walk-through. Run steps: `development/CONNECTED-ALPHA.md`.
- **Limits (AUTH-023 baseline; AUTH-056 adds a second lesson, typed numbers and two hints):** in-memory sessions (30 min), no accounts, persistence, models or uploads; loopback only.
- **AUTH-056 (7 Dec) built on `codex/content-driven-alpha-2026-12-07` (unmerged):** lesson picker, fail-closed lesson registry, fractions (unchanged learner text) plus the Arabic science lesson "التلج لما يسيح" (2 hints, typed-number answer accepting `50`/`٥٠`). test-alpha 121, backend 2133/56, browser smoke 94/94 (original 34 unchanged), doc checks 0, tools 713 OK. Reviews are AI only; no educator or native-speaker review. Evidence `development/evidence/content-driven-alpha-2026-12-07/README.md`. Not an F3/F4 pass. Superseded on the phone layout and the give-away question by AUTH-057 below.
- **AUTH-057 (7 Dec) on `codex/alpha-refinements-2026-12-07` (from `15c93391`, unmerged):** melting v2 = guided choice, numeric prediction (180 g jar, 230 g total; 50 never shown first) and reason choice; choices stack on phones. test-alpha 155, backend 2167/56, browser smoke 134/134, tools 713. AI reviews only. Checkpoint `56e25c39` (CI 3/3 green); code correction cycles exhausted; no further implementation authorized. The reason step can be answered by elimination from earlier feedback (see `reason-exposure-check.md`); founder ruling 8 Dec: it is guided practice, not independent evidence. Next decision: AUTH-058 proposal `development/evidence/transfer-question-proposal-2026-12-08.md` (fresh transfer question plus support labels; not authorized). Evidence `development/evidence/alpha-refinements-2026-12-07/README.md`.
- **AUTH-058 (8 Dec) on `codex/transfer-question-2026-12-08` (from `bfe54df6`, unmerged, PR 44 into `codex/tutoring-journey-2026-12-07`):** melting v3 adds a rusting-in-a-sealed-jar transfer question second; an explicit in-memory `AttemptEvidence` record drives server-derived support labels (hint / after_explanation / fresh_unassisted) for both lessons; the core `evidence_class` is not used for learner output. **Follow-up cleanup (8 Dec, `9c64c15`, records `fbc3be65`):** fractions `intro_body` removes «لوحدك» («من غير تلميح»); melting prediction step titled «سؤال التوقّع»; `POST /api/alpha/navigate` keeps reload state aligned with picker/intro navigation while preserving `answered_before` until explicit `reset` or 30-min expiry. test-alpha 266, backend 2278/57, browser smoke 160/160 (`index-CLSK1ccc.js`), tools 713, doc checks 0; CI 3/3 green on `9c64c15` and 6/6 green on `fbc3be65` (push + PR 44). AI reviews only (independent `APPROVE WITH NOTES`, 0 blocking). Contract `development/alpha-cleanup-contract-2026-12-08.md`; evidence `development/evidence/alpha-cleanup-2026-12-08/README.md`. Not an F3/F4 pass.
- ClamAV enquiry **held** (AUTH-055); scanner unqualified; definitions rights open; upload qualification is a separate workstream.

## Where ingestion stands
- **Built and CI-tested (synthetic):** broker, fences, authority bridge, release gate, typed `ScanVerdict` with registry-pinned digests, server-owned `RUNTIME_ASSETS` (empty), no public ungated `process()`; `process_upload` is the only entry. The PostgreSQL ingestion probe (90 cases) runs in the skeleton workflow (`skeleton.yml` → `tools/run_postgres_smoke.py` → `test_postgres_integration.py` → `ingestion/postgres_probe.py`) and passed on the tested source `6f60359` (run 47628794254, 1 passed in 34.69 s); earlier "not executed" records carry dated corrections.
- **Scanner:** Alpine v3.24 ClamAV 1.4.7 candidate image: zero High/Critical/Unknown/KEV match build (A2, run 47560170696); executed on authored signatures only, fail-closed mapper proved 10/10 (A3 re-run 47572788335; first run 47562863991 failed one classification assertion). **NOT qualified.** Official signature database rights unclear and never downloaded.
- **Parser:** PyPDFium2 5.15.2 wheel needs glibc. Parser P1 done (read-only, independently reviewed ACCEPT WITH CORRECTIONS): Debian 13.8 "trixie" closure 25 packages (V2, all `main`, 14.5 MB) plus security overlay (libssl3t64, openssl-provider-legacy 3.5.10, libzstd1); wheel max `GLIBC_2.16`, `syscall` imported; OpenSSL fixed-status and maintainer scripts OPEN. See `evidence/parser-p1-result-and-p2-proposal-2026-12-06.md`.
- `infra/scanner/approved-assets.json` is empty. Scanner qualification, official definitions, real uploads, isolation qualification, R039 fidelity and F3 remain held.

## Branch stack (all draft PRs, nothing merged; held PRs #20–23 untouched)
PR 32 `codex/registration-authority-fence-2026-12-05` (2e1027d) ← 33 `…scanner-pdf-recovery-decision-2026-12-05` ← 34 `…scanner-a2-alpine-clamav-prep-2026-12-05` ← 35 `…scanner-a3-test-signatures-prep-2026-12-05` (8fb2bef) ← 36 `…ingestion-typed-scan-verdict-2026-12-05` (e7b67ce) ← 37 `…ingestion-server-owned-assets-2026-12-06` (4a3dd19) ← 38 `…ingestion-verdict-digest-binding-2026-12-06` (ec6d1d8) ← 39 `…ingestion-remove-legacy-process-2026-12-06` (6f60359) ← 40 `codex/pdf-worker-glibc-base-proposal-2026-12-06` (current branch; head = latest commit).
Consumed reserved refs (never reuse): all earlier ones plus `codex/scanner-a2-authorized-20261205` @3fa7d5e, `codex/scanner-a3-authorized-20261205` @1aa7682, `codex/scanner-a3-authorized-20261205-r2` @543c253, `codex/scanner-s2-authorized-20261207` @394e5e6a (AUTH-052).

## Open
Parser: P1, P2-1, P2-2 (AUTH-039, run 47640820899 stopped at scan gate: 3 Critical, 28 High, 0 KEV; ref consumed), and P2-3 (AUTH-040) done. Alpine E1a (AUTH-041, data-only, independent review ACCEPT WITH CORRECTIONS) is complete (`evidence/parser-e1a-alpine-closure-2026-12-06/README.md`): all 17 Alpine `v3.24/main/x86_64` `.apk`s (0 scripts/triggers) and `pypdfium2 5.15.2` `musllinux_1_2_x86_64` wheel verified; minimal 4-package owned filesystem (`musl`, `python3`, `libffi`, `zlib`) omits `libexpat` and GPL-3 `readline` (11 `lib-dynload/*.so` pruned, 0 unmet `DT_NEEDED` across 70 ELFs, runtime-untested), **but** the musllinux wheel vendors Alpine GCC `14.2.0-r6` `libstdc++-5d72f927.so.6.0.33` and `libgcc_s-0cd532bd.so.1` (`auditwheel.cdx.json`, `DT_RPATH=$ORIGIN/../pypdfium2.libs`), which Alpine v3.24 cannot patch (`CVE-2026-95619`, `CVE-2026-102010`). **Recommendation: hold E1b on this wheel.** KEV provenance control (save KEV JSON + URL/version/date/count/sha256 + fail-closed gate) remains mandatory before any future CI scan. Founder decision pending: hold E1b and assess alternate route (Wolfi/manylinux or wait for rebuilt wheel), run diagnostic E1b anyway after KEV-control/builder prep, or stop parser image work. Software (needs no authorization): KEV-provenance builder/gate control and production scan-verdict controller from the A3 mapper. Official definitions rights, Rust crate inventory, Python 3.14 worker compatibility, and notice assembly remain open.

**Software (6 Dec, PR 40):** KEV provenance enforced in `summarize_scan` and the parser_debian gate; scan-run mapper in `ScannerController.attest_scan_run` with `--database` bound to measured definitions. Three reviews ACCEPT WITH CORRECTIONS, fixed. Unit tests only; nothing qualified or run on a scanner/CI. Pending: launcher change, KEV pin (legacy `attest_scan` removal done 7 Dec). E1a CVE applicability is inferred, not confirmed. See `evidence/software-kev-and-scan-mapper-2026-12-06/README.md`.

**Software (7 Dec, PR 40):** legacy `ScannerController.attest_scan` removed; `attest_scan_run` (mapper-derived verdict) is the only controller signing path, tests migrated. KEV gate advisory-id fix reviewed (ACCEPT WITH CORRECTIONS, 3 minor corrections applied). AUTH-042 (7 Dec): P3 done (broker and bridge accept only a controller-signed result envelope; no `ScanVerdict` path) and P2 done (KEV pin controls, synthetic pins only; F2 standard scope needs a pin); P1 done (held launcher prepared with image, definitions, input, invocation, argv, output and exit-status binding; canary/count as supporting evidence only; result envelope v2 binds image; nothing executed). See section 6 of `evidence/launcher-binding-proposal-2026-12-07/README.md`. Launcher, scanner execution, E1b and qualification held.

**AUTH-043 (7 Dec):** 7-day max KEV pin age enforced (`0c5197e5`). One data-only fetch per allowlisted URL gave a byte-identical catalog 2026.12.04 (1814 CVEs). First pin `infra/security/kev-pin.json` (expires 2026-12-14T11:21:00Z) with evidence `evidence/kev-pin-initial-2026-12-07/`. AI-reviewed (ACCEPT WITH CORRECTIONS, applied; the founder accepted the AI review as sufficient for this checkpoint, with no human review and no authentication of CISA's catalog); CDN location headers redacted from the public fetch record; activation and refresh proposal at `evidence/kev-pin-activation-refresh-proposal-2026-12-07.md`, on branch `codex/kev-pin-initial-2026-12-07` as draft PR 41 into PR 40. Not merged, not activated in workflows. Scanner pins, registry, keys, approved-assets, E1b and qualification remain held.

**AUTH-046 (7 Dec):** PR 42 (A1 + A2 + A2b) is merged into the PR 40 branch as `55bda58bec1e3a97cefc7702b3913bb17f2fce44`, verified at head `480109bc`. Merge CI: 6/6 success (push and PR 40 pull_request). `skeleton` verified the pin with no KEV download. PR 40 is still draft and unmerged; `main` is `eaf7a880`.

The committed pin is accepted:
- by proof `summarize-scan` and the parser `scan-gate` until **2026-12-11T18:49:17.5459Z**;
- by `skeleton`/F2 until **2026-12-14T11:21:00Z**.

After the second date, `skeleton` is red on every branch containing A2b until an authorized refresh lands. No refresh is authorized.

**AUTH-045 (7 Dec):** A2 and A2b were applied with A1 on PR 42 (merged under AUTH-046).
- The proof workflows pass the committed pin and bytes; they run only on consumed refs.
- `skeleton` no longer downloads KEV and verifies the pin on its policy and smoke steps.
- CI 6/6 green on `40db9c5e`.
- Effective acceptance: proof consumers until 2026-12-11T18:49Z; skeleton until 2026-12-14T11:21Z, after which `skeleton` fails until a refresh lands.

**AUTH-044 (7 Dec):** PR 41 merged into the PR 40 branch (`5fbdb657`). A1 is on branch `codex/kev-pin-a1-no-fetch-2026-12-07`: the proof scan tools use only committed, pin-verified KEV bytes (no download path, no unpinned fallback), and a new allowlist-header fetch script exists for future authorized refreshes. AI-reviewed, corrections applied. A2/A2b workflow patches are presented for decision, not applied. `skeleton.yml` still downloads KEV live on every push (pre-existing).

**AUTH-042 final (7 Dec):** preparation complete within authorized scope at `f6294aaa`. Held: live KEV fetch/pin, scanner image pin/registry, key provisioning, definitions rights, scanner execution, E1b, qualification. Next is a founder decision; see section 8 of `evidence/launcher-binding-proposal-2026-12-07/README.md`.

**AUTH-051 (7 Dec): S2 preparation done, not executed.** Branch `codex/s2-bound-launcher-prep-2026-12-07`, reviewed code `394e5e6a0af3c11af9546da395c6a92438d1c791`. Probe, `tools/proofs/scanner_s2.py` (preflight, load-image, run-probe) and the held workflow `.github/workflows/scanner-s2-run.yml` (push to `codex/scanner-s2-authorized-20261207` only; must create the ref; first attempt only). Simulated probe passes on real PostgreSQL in skeleton CI. AI review APPROVE WITH NITS after two CHANGES REQUIRED rounds, re-confirmed after a fourth-round load-image change. Reserved ref never pushed. **AUTH-052 (7 Dec): executed once.** S2 run 47855400655 (attempt 1, only run): **success**, 17/17 cases as expected, 6 real clamscan launches on the gated image `sha256:1a81d949…` (platform manifest), security gate 0 critical/high/unknown/KEV/ignored, no containers or networks left, no key material. Independent AI review ACCEPT WITH NOTES (0 blocking); 7 refusal cases pass by outcome only (reason not isolated). Not qualified; embedded-component inventory unresolved. See `development/evidence/scanner-s2-run-47855400655/README.md`. See `evidence/s2-bound-launcher-preparation-2026-12-07/README.md`.

**AUTH-053 (7 Dec): definitions rights/provenance assessment done (records only).** `development/evidence/clamav-definitions-rights-assessment-2026-12-07/README.md`. No database licence or commercial-use statement found (unresolved, not cleared); download only via FreshClam/cvdupdate; redistribution undocumented and excluded from commits, artifacts, caches and public images. Definitions rights are one of several open scanner rows (§7). Branch `codex/clamav-definitions-rights-2026-12-07`, unmerged. Next: founder decision on a written licensing enquiry (recommended). AUTH-054: draft ready, not sent, **held under AUTH-055** (`development/evidence/clamav-definitions-rights-assessment-2026-12-07/enquiry-draft.md`); it addresses only the rights rows.

## Next step toward the synthetic upload pipeline (assessment, 7 December 2026)
*Superseded in part:* the key-custody step below was done (AUTH-047/048), S2 ran (AUTH-052) and the definitions assessment is done (AUTH-053). The current next decision is in the AUTH-053 paragraph above.
F3 blockers (`tools/brief.py DEV-010`):
- **R040:** scanner asset, definitions, rights and qualification.
- **RISK-F3-004:** live release/revocation fence, one-use claims, **key provisioning**, worker isolation.
- **R039:** Arabic/bilingual corpus fidelity.
- **RISK-F3-005:** cleanup scheduling and retention policy.
- Phase checks `test-authorization`, `test-consent`, `test-ingestion` and `test-content-isolation` are recorded `not_run` in the gate.

The synthetic path is already proved in tests: controller `attest_scan_run` → bridge `record_clean_scan` → release gate (`test_authority_bridge.py::test_record_clean_scan_end_to_end_from_controller`). Production code still refuses every upload, because:
- `RUNTIME_ASSETS` is empty, so every upload gets `scanner_unavailable`;
- `SCAN_RESULT_KEYS` is an empty `MappingProxyType` (`backend/modules/ingestion/service.py:193`), and only tests populate it;
- no loader, custody rule or rotation contract exists for that key.

**Software preparation (no new authorization):**
- result-key custody design, and a fail-closed loader tested with test keys only;
- recorded runs of the four phase-check targets on the current tree;
- extra synthetic composition and refusal tests.

RISK-F3-005: cleanup code exists and passed synthetic PostgreSQL runs. What remains is the founder/G3 retained-record and backup policy (D015) and runtime qualification (corrected 7 Dec under AUTH-047).

**Needs authorization:**
- *Scanner:* image pin, `approved-assets.json`/registry admission, definitions rights, any execution on a fresh ref.
- *Parser:* E1b or an alternate base (E1a Options A/B/C).
- *Keys:* generating or provisioning real keys outside the process; adding a crypto dependency (rights review under U39).
- *KEV:* merging the AUTH-049 refresh (PR 43); a further refresh once CISA publishes a newer catalog.
- *Other:* real or representative corpus (R039); qualification.

**Recommended bounded step (software only, records):** a RISK-F3-004 result-key custody proposal for `SCAN_RESULT_KEYS`.
- The trust problem: HMAC means a verifier can also sign.
- Options to compare:
  - per-scanner HMAC held only by the controller and broker host;
  - asymmetric signatures, where the broker holds a verify-only key. This needs a dependency rights check, with no install.
- Also define: key source and file permissions, key IDs and rotation, the fail-closed loading contract, and falsifiable acceptance tests.
- No key is generated, no dependency is installed and nothing is executed. It ends in a founder decision that turns "key provisioning" into a concrete authorization.

The KEV refresh decision is separate and time-critical.

**AUTH-047 (7 Dec):** result-key custody proposal at `evidence/scan-result-key-custody-proposal-2026-12-07.md`. AI-reviewed (ACCEPT WITH CORRECTIONS), corrections applied.
- **Recommended:** option A, an HMAC keyring with key IDs, rotation and revocation, environment separation, a strict loader and a durable invocation spend.
- **Production path:** Ed25519.
- **Decision requested:** S1, software with test keys only. R1 (real keys, crypto dependency) is separate.
- **Retention gap:** post-purge record fields and lifetime, plus backup expiry and restore replay (D015). Founder scope and full-purge decisions are unchanged.

**AUTH-048 (7 Dec), S1 done (software only, test keys only):**
- **Built:** scan-result keyring with a fail-closed, default-disabled loader; envelope v3 (`key_id`/`environment` signed, algorithm from the server); controller, broker and bridge integration.
- **Durable replay spend:** migration `0010`, unique invocation and dispatch, committed before the gate.
- **CI on `8957d4a2`:** 6/6 green, including 98 real PostgreSQL probe cases (8 new replay cases). Evidence: `evidence/s1-result-key-custody-2026-12-07/README.md`.
- **Unchanged:** `SCAN_RESULT_KEYS` and `RUNTIME_ASSETS` stay empty in every environment until R1 and scanner qualification, so all uploads stay quarantined.
- **Open founder decision:** automatic re-dispatch after a gate refusal that follows a spend.

**AUTH-049 (7 Dec), KEV refresh, draft PR 43 into the PR 40 branch, unmerged:** one GET per allowlisted address, no retries. CISA has published nothing newer: catalog 2026.12.04, byte-identical, 0 added / 0 removed. The new pin chains to the previous one and expires 2026-12-14T13:56:00Z.
- **Effective ends:** proof consumers 2026-12-11T18:49:17.5459Z (unchanged); skeleton/F2 2026-12-14T13:56:00Z after merge (was 11:21:00Z).
- **Review:** AI only (Claude Opus 5.5), ACCEPT WITH CHANGES, 0 blocking, applied. Evidence: `evidence/kev-pin-refresh-2026-12-07/README.md`. CI: 6/6 success on `5d7160c0` (push and pull_request: foundation, dependency readiness, skeleton).
- **Unchanged:** manual withdraw-and-re-upload recovery; no automatic re-dispatch; thresholds, triggers and every hold.

**AUTH-050 (7 Dec):** PR 43 merged into the PR 40 branch as `22e44efa5a626fce04d243df0d1bc89242c87d00` (guarded on head `7634992e`, green checks, no extra commits; no force-push). Merge CI: 6/6 success on `22e44efa` (push and PR 40 pull_request: foundation, dependency readiness, skeleton). Effective KEV acceptance on the PR 40 branch:
- proof consumers: **2026-12-11T18:49:17.5459Z** (unchanged);
- skeleton/F2: **2026-12-14T13:56:00Z**.

No further refresh, schedule or security-policy change is authorized. PR 40 is draft and unmerged.

## Upload-pipeline blockers, reconciled (7 December 2026, after AUTH-049/050)
| Area | Evidence now | What is missing |
|---|---|---|
| Scanner | Candidate Alpine ClamAV image built and scanned clean (A2); legacy `run-cases` on authored signatures passed 10/10 (A3 r2). Bound launcher (`BoundScanLauncher` in `tools/proofs/scanner_a3.py`) and controller → envelope v3 → bridge path are built and tested **only with fake runners**. | The bound launcher has never run a real container: it has no CLI mode and no workflow. No image pin or registry row; definitions rights unresolved; not qualified. |
| Parser | P2-2 stopped at the scan gate (3 Critical, 28 High); E1a shows the musllinux wheel vendors unpatchable GCC libs. | E1b held; Options A/B/C undecided. No parser image can run. |
| Isolation | Restricted-worker and cgroup-teardown kernel proofs (3 Dec) on consumed refs; scanner containers run `--network none`, read-only mounts. | No qualification of the complete worker isolation/teardown (RISK-F3-004). |
| Keys | S1: keyring, fail-closed loader, envelope v3, durable replay spend; test keys only. | R1 real-key custody; needs a controller OS identity first. `SCAN_RESULT_KEYS` empty in every environment. |
| Lifecycle | Allocate → bytes → process → review → approve → resolve → withdraw proved on real PostgreSQL (98 probe cases) with fake scanner/parser. | Every real upload refused (`RUNTIME_ASSETS` empty). |

**Recommended single step — S2, bound-launcher diagnostic (scanner half of the pipeline, live):** one CI run in which the real candidate ClamAV container, started by the bound launcher, scans synthetic fixtures with authored signatures; `ScannerController.attest_scan_run` signs an envelope v3 with a key generated inside the run; and the production bridge verification (`verified_scan_result` → release gate) accepts the clean fixtures and refuses the infected, malformed and tampered ones against an in-run synthetic asset row. This is the first time a real scanner process's output would cross the signed-result boundary into the release gate.
- **Existing authority (software preparation, fake runners only):** a `run-bound` CLI mode wiring the launcher, controller and bridge; its unit tests; independent review. No container, workflow change, ref push or run.
- **New founder decision needed (one authorization):** a new workflow file triggered only by a fresh, never-used ref, and one push to that ref (one diagnostic run, no retry). It should name the ref, the in-run test key (never persisted or uploaded), the in-run asset row (not `approved-assets.json`), and the evidence to keep. It would not qualify the scanner, admit a registry row, use official definitions or touch the parser.
- **Timing:** if the run rebuilds and re-scans the image, its KEV-pinned scan step must finish before 2026-12-11T18:49:17.5459Z; otherwise it fails closed and another KEV refresh is needed.
- **Why this and not the others:** the parser needs an E1a decision plus a new image, R1 needs a new OS identity, and a software-only composition test would add no new live functionality.

