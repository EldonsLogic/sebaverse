# Isolated comparison and database repair — next scoped choices

## Actual status

Source fe5c969 in draft PR66 passed full backend1,948/15 skipped,20 candidate tests,199 foundation fixtures and independent source review. HostedCI is4passed/2failed. Runs49803339409 and49803452323 refused the database-image native pre-use policy before PostgreSQL/browser steps. V4 has not dispatched any candidate request.

The image scan reports three new High findings on krb5-libs1.22.3-r0: CVE-2026-137717, CVE-2026-144714 and CVE-2026-144713. All report fixed1.22.4-r0. [Official Alpine package metadata](https://pkgs.alpinelinux.org/package/v3.24/main/x86_64/krb5-libs) confirms1.22.4-r0 for v3.24/main/x86_64 and MIT metadata. Direct Alpine CVE pages were inaccessible to the browsing tool; signed artifact/dependency/notice verification remains required before adoption. No finding is waived or reclassified.

## Choice A: isolated synthetic operator comparison

Proposed founder exception: permit the already approved one-shot V4 operator comparison after its relevant checks/source review, while the full database-image CI remains failed. This does not call any phase passed or authorize merge, database/image execution, uploads, production or deployment.

The fixed provider CLI import graph is application-owned pure-Python adapters plus standard-library modules (including HTTPS/TLS and local file locking); no Django, psycopg, Docker, subprocess, parser or scanner import. See the statically generated standalone-imports.json in the comparison evidence. This is supporting code inspection, not a sandbox or whole-process proof. The CLI only reads frozen original synthetic cases, obtains a hidden key, uses the fixed HTTPS provider endpoint, reserves the existing local budget and writes private receipts. It neither starts nor reads the blocked database image.

Exact tested source: `fe5c9696779bfc7b342f7eb3a4083785be24f998`; grant SHA `b93dee5720c90c4932ade65ff16946943a9662421cf0e07067a9ab87f6ff2aa2`. Host Python only; the held image is not used. Hard grant expiry is17December00:00UTC (02:00Cairo); a missed expiry leaves this grant closed.

Unchanged bounds: exact V4 grant/requests/cases/policy/rubric, eight requests,384 total output, USD0.25 within existingUSD30, all old holds/results, no retry. No date, code, price, image or severity override. API/configuration compatibility and teaching quality remain to be measured; after the cohort, fresh blinded semantic review is still mandatory. FullCI remains blocked until a separately accepted repair.

Alternative: wait for the database-image repair and all six fullCI checks before the candidate request. Existing preparation instructions require all closingCI; this narrower exception therefore needs the founder's explicit choice.

## Choice B: exact maintained-package repair assessment

Proposed authority: one engineering-day assessment of the exact krb5-libs1.22.4-r0 Alpine package as replacement for the already-installed1.22.3-r0. Reuse the current official parent, signing trust and owned offline builder; add the one exact verified APK to its six-package repair context (seven total). No new installed dependency, source build, distro/image/tool alternative or paid service.

Before any build/execution: data-only package/provenance/signature/hash inspection, .PKGINFO dependency/architecture check, license/notices, ABI/library closure and independent preparation review. Update only the necessary manifest/builder/tests/lineage for that one replacement. Stop for a new choice if additional packages or obligations are required. This assessment includes reviewed adoption on a feature branch only if every acceptance check passes; it excludes merge/deployment. Adoption requires the unchanged complete native/image scan, no unresolved High/Critical/Unknown/KEV, exact artifact-bound review and actual PostgreSQL/teardown/browser checks. Preserve all other pins, thresholds and six current scoped-review conditions; re-assess affected bindings only if justified. No reviewed date-only extension or new vulnerability exception.

Alternative: keep the database image held. The previous current-evidence authorization excluded new runtime/package repair, so this is a separate scope. Neither choice has been executed or inferred from this document.

## Independent scope review

The available read-only advisor accepted the two-choice scope as bounded, without operational approval: exact source/grant/expiry stated, host-only/held-image boundary and static limitations explicit, database CI remains failed, and package assessment/adoption has its own conditional tests and independent review. The root import inventory includes the CLI and package initializers as well as provider modules; all listed external imports are standard-library modules.
