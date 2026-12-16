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
