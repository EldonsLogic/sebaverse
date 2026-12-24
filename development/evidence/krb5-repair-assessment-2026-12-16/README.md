# Exact Kerberos package assessment — 16 December 2026

DEV-006; R075/R078. Threat: three newly reported High findings block the synthetic database image. Budget: one engineering day for the exact maintained-package replacement; no vulnerability exception.

The founder asked to continue. This checkpoint performs reversible data-only assessment of the prepared exact repair. The model comparison remains behind full CI; an isolated evaluation exception has not been inferred.

Downloaded only `krb5-libs-1.22.4-r0.apk` from the official Alpine v3.24/main/x86_64 repository. The existing verifier confirmed its RSA signature using the pinned Alpine key, SHA-256, size, control structure, metadata and 32 data entries. Signed architecture is x86_64. The archive has no maintainer scripts and no licence text. MIT is signed package metadata, not a complete notice assessment. See package-inspection.json for exact facts. APK bytes remain ignored under work/.

No package binary, installation, image build or model request ran. Recipe, manifest, source bindings, thresholds and existing reviews are unchanged. Still required: compare dependencies/provided libraries with the exact existing image, establish notice completeness and ABI closure, independently review preparation, then implement the bounded replacement and run unchanged complete checks. Old artifact receipts must not be attributed to a changed recipe.

The operational builder is tools/security/build_postgres_candidate.py. The imported historical verifier tools/proofs/postgres_option_c.py has a standalone recipe command pointing to an absent historical directory; do not use that command as operational acceptance.

## Independent comparison and source provenance

A separate read-only reviewer compared signed new metadata with retained Alpine 1.22.3-r0 SBOM: all seven dependencies, nine SONAME declarations, 32 normalized payload paths, architecture and MIT metadata match. This is metadata equivalence, not ELF symbol/loader compatibility. The exact Alpine build commit lists all three blocking CVEs under 1.22.4-r0 security fixes. Downloaded upstream source as data only; its SHA-512 matches that recipe. Source/provenance hashes are recorded separately. The archive contains an upstream NOTICE; its review is pending. No source script was run.

Checkpoint document, economics and foundation checks passed; these do not clear the package or image.

## Independent notice assessment

The reviewer inspected the exact source NOTICE and GSSAPI LICENSE. They permit commercial use and binary redistribution subject to retaining applicable copyright notices, conditions and disclaimers. Both unmodified texts are preserved under notices/ and must accompany a distributed OCI archive. Documentation-only CC BY-SA content is outside this APK payload. This is a recorded engineering rights assessment, not legal advice or clearance of export controls. The Alpine build-only autoconf patch terms and actual ELF closure remain to check before adoption. Existing Ubuntu/parser notice assets are separate and unchanged.

## Current preparation status (supersedes the initial assessment-only status)

The founder continuation advances the prepared exact repair. The active recipe now includes seven pinned APKs; only krb5-libs is added to replace its installed prior version. The same parent and all six existing package pins remain unchanged. Proposal/runtime-source hashes bind the changed recipe and manifest; previous build receipt/digest are explicitly historical. No new artifact has yet been built.

The checksum-pinned Alpine patch was read as data and changes only Autoconf compatibility and version extraction. It contains upstream contribution provenance; upstream release notices are preserved. No source build or patch execution occurs in this repair. The APK verifier now optionally checks the signed architecture; five synthetic cases include wrong, absent and duplicate architecture refusal and legacy compatibility. Focused PostgreSQL test discovery passed 28 tests. Independent preparation review accepted the recipe/bindings without gate changes; ELF review and fresh artifact-bound CI are still required. No existing security-review dates or conditions were changed.

## Data-only ELF result

All 14 prior Kerberos ELF objects were recovered by exact per-path SHA-256 against the current image SBOM. Candidate SONAMEs, DT_NEEDED and 1,600 dynamic exports match the prior objects under the checked binding/type/visibility/data-size/version metadata. All six external providers were recovered by exact current-file hashes; checked versioned strong imports resolve. No PostgreSQL reverse consumer was recovered, so application compatibility and runtime behavior remain unverified until CI. The saved analysis script uses retained ignored artifacts and its historical parser path; both analysis sources are preserved here for inspection, not installed as production tools. See elf-assessment.json for exact identities and limitations.

Final local checks before CI: all 204 tools tests passed; focused PostgreSQL discovery passed 28; document/economics/foundation checks and whitespace validation passed. The tools suite emits an expected refusal fixture about an npm metadata timeout while exiting successfully. No actual rebuilt image test has run locally.

## Initial actual CI result and packaging correction

Commit b613a5c static remediation run 49833945737 succeeded: its new image has 46 packages and three Medium matches, with the three former High Kerberos findings absent. This workflow records static findings; its success does not authorize database use. Skeleton run 49833945766 separately passed the native/image pre-use gate and entered actual PostgreSQL smoke testing. Final outcomes are pending.

The initial static workflow archive upload omitted the exact-release notices despite their presence in the same source checkout. The artifact packaging is corrected to bundle the preserved notice folder alongside the OCI archive in the same upload. Triggers, permissions, retention, checks and image contents remain unchanged. The initial artifact omission is recorded rather than claiming the notices accompanied it.

The actual old/new Syft APK inventory comparison has 45 APK packages on both sides, no additions/removals, and exactly one version change: krb5-libs 1.22.3-r0 → 1.22.4-r0. The full catalog total is 46 because it includes another component type. Raw static Grype has exactly three Medium CVE-2025-60876 matches on busybox, busybox-binsh and ssl_client, and no Kerberos or High matches. An independent read-only review accepted this conclusion and the notice-packaging delta; actual bundled artifact contents remain to verify.

## Complete checks on repair source

All seven runs on b613a5c succeeded: push/PR foundation (49833945687/49833966676), dependencies (49833945721/49833966530), skeleton (49833945766/49833966777), and static remediation (49833945737). Skeleton completed actual native/image pre-use, PostgreSQL migration/readiness/teardown, browser and final regressions. The final notice-upload-only delta will receive its own CI; no runtime source changes follow b613a5c. No phase or real-data clearance is inferred.

## Final verification — 17 December 2026

Final packaging head d54d4b768a3b776bba4543231522a7f0c0068392 passed all seven runs: foundation 49835153079/49835170801, dependencies 49835153106/49835171013, skeleton 49835153122/49835170637, static remediation 49835153042. Both committed notice files were read directly from the final uploaded ZIP and byte-compared; the same artifact contains work/f2-security/postgres-derived.oci.tar. ZIP identity, paths and notice hashes are in final-artifact-verification.json. The archived image was not extracted or executed locally.

The final independent source/ELF/packaging reviews accepted preparation. A follow-up independent log review was unavailable because the reviewer hit its usage limit; the root verified actual GitHub results, earlier PostgreSQL/browser/teardown log and final archive contents. This is synthetic diagnostic acceptance, not a new phase or real-data approval.
