# S2 bound-launcher diagnostic — run 47855400655 (AUTH-052, 7 December 2026)

**Result: the single authorized attempt succeeded.** Diagnostic only: the scanner is **not qualified**, no parser ran, and
nothing in production changed. The files in this folder are the uploaded artifact `scanner-s2-evidence`, copied unchanged
(19 JSON files, about 100 KB; the SBOM is deliberately not uploaded).

**Correction notes (added later under AUTH-053):** see `CORRECTIONS.md`, covering stale authority labels, stage-specific execution fields and review notes stated incompletely here. A bounded log excerpt is in `run-log-excerpt.txt`.

## Activation
| Item | Value |
|---|---|
| Authorization | AUTH-052 (one push), prepared under AUTH-051 |
| Pushed | `394e5e6a0af3c11af9546da395c6a92438d1c791` → `refs/heads/codex/scanner-s2-authorized-20261207`, once, 2026-12-07T15:32:48Z. **Ref consumed.** |
| Pre-push checks | Reviewed commit is an ancestor of the prep branch; `tools/run_postgres_smoke.py` digest unchanged and still bound; `infra/` unchanged since `f1567b1d`; remote ref absent; workflow gates the new archive's exact digests before load (see `../s2-bound-launcher-preparation-2026-12-07/README.md` §3 and APPROVALS AUTH-052). |
| Run | 47855400655, attempt 1, push event, 15:32:52 → 15:36:38Z (3 min 46 s; probe step 32 s). Only run of this workflow. All 24 steps succeeded. |
| Ordinary CI on the same push | Foundation 47855400461, Dependency readiness 47855400468, Local skeleton 47855400403: all success. |
| KEV | Pin `5fe4ecef…0c66`, catalog 2026.12.04 (1814 CVEs), accepted before the 2026-12-11T18:49:17.5459Z cutoff. No override exists or was used. |

## Image identity established in the run
| Item | Value |
|---|---|
| OCI archive sha256 | `33e6571f35b53865d29dbfbd3f74d4d5896b05270debd694b3dd492ad2830966` |
| Platform manifest (= executed image ID) | `sha256:1a81d9492810c87db078bb263ff5fa40d86f8d0c50c108ae0678415c37b44366` |
| Config | `sha256:01fb2afd69406d1a0c458d9bb0d3ef1548e7ebc8fd70bff6d2723ce6a5afae16` |
| Index | `sha256:542f5874fa5e528ad2d319156b742714c6b7a0b94716604bdf61400600b503dd` |
| Security gate | critical 0, high 0, unknown 0, KEV 0, ignored 0; 3 Medium (CVE-2025-60876, busybox/ssl_client, no fix); `CANDIDATE_ZERO_HIGH_CRITICAL_UNKNOWN_KEV`; Grype 0.121.3, DB v6.1.10 built 2026-12-07T06:29Z |
| Binaries | Five binaries equal the A2 digests (`binary-verification.json`, every launch receipt) |

The same platform-manifest digest appears in `inspection.json`, `build-receipt.json`, `image-cves.json` (`source.target`),
`preflight.json`, `image-identity.json` (containerd store, `matches: [platform_manifest_digest]`), `binary-verification.json`,
all six `bound-launch-*.json` (`image_id`, `image_ref`, `docker_argv`) and `s2-summary.json`. Order: scan summary 15:34:48 →
preflight 15:34:48 → load 15:35:53–55 → first scan 15:36:06.

## Cases (all 17 matched; `problems: []`)
| Status | Cases |
|---|---|
| **Passed, reason isolated by the evidence** | clean accepted (1 spend, gate clean); clean parser-stage release; tampered payload field and tampered signature (0 spends, original then accepted on the same dispatch); tampered-then-original accepted; non-clean controller refuses (`verdict_rejected:infected`, receipt `d8b2718c…` shows the authored marker `FOUND`); non-clean parser-stage release refused; malformed empty, no-signature, not-a-dict |
| **Passed, outcome only (specific reason unproven)** | wrong key; wrong key environment; replay same bridge; replay new bridge and gate; replay fresh invocation for the same dispatch; malformed wrong schema (reuses another job's payload, so signature/binding would also refuse); non-clean unsigned result. All refusals surface as `invalid_argument`, so the evidence shows refusal before any spend (or no second spend), not which check refused. |
| **Failed** | none |
| **Skipped** | none (no step skipped) |

Six real clamscan 1.4.7 executions: each receipt has real clamscan output, `Known viruses: 2`, the canary detected, empty
stderr, no timeout or truncation, `launcher_errors: []`, input hash unchanged before and after. Every exit code is 1 because
the canary always hits; clean versus infected rests on the parsed per-file line. Spend and gate values are the probe's own
records (no envelope or database row is preserved).

## Isolation, cleanup and secrets
- Every launch: `--rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges --pids-limit 64 --memory 512m
  --cpus 1 --user 65534:65534`, 64 MiB noexec tmpfs, read-only `/in` and `/sigs`, image by `sha256:` ID.
- `final-teardown.json`: no containers, no task networks. `postgres-teardown.json`: pass, no errors.
- No key material in any evidence file or the run log (independent search; every long hex value is a named digest or id).

## Independent review
AI review (fresh read-only Claude agent; not a human review): **ACCEPT WITH NOTES**, 0 blocking. Notes:
1. Reviewed-commit records inside the tested tree are stale (README §8 at `394e5e6a` names `823d0dba`, 34 tests; the run ran
   36). Round 4 is recorded in later records commits.
2. Network use also included anonymous Docker Hub pulls of the Alpine and PostgreSQL parents by digest (not listed in the
   preparation README §4). During the offline build, apk tried to reach dl-cdn and was blocked by `--network none`; only the
   24 local APKs were installed (`apk_log_verified: true`).
3. `binary-verification.json` carries the hard-coded label `AUTH-036` and the old A2 `expected_source`; only launch receipts
   take `receipt_authority`.
4. `build-receipt.json:image_executed=false` and the scan summary's qualification note describe the state when written; the
   image was executed later in this run by the probe, under AUTH-052.
5. Known open nits: no `--pull=never` in the launcher; `run-probe` does not compare the identity archive hash with
   `preflight.json` (values match here).

## What this run does not prove
Scanner qualification or detection quality; behaviour with official definitions (only 2 authored signatures); real uploads,
real keys, keyring files or a production registry (`approved-assets.json` untouched); parser execution (released, not run);
byte identity with the A2 image or an image ID fixed before the run; coverage of statically embedded components
(`embedded_inventory_inconclusive: true`, **unresolved**); that every pinned definition loaded; the specific refusal reason for
the outcome-only cases; durability across a real process restart (the restart case is a new in-process bridge and gate on
the same database); trustworthiness of the Docker daemon, kernel and controller (assumed).
