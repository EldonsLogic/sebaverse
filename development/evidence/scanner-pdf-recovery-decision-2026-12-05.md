# DEV-010 — Scanner/PDF qualification recovery decision (proposal, not authorization)

5 December 2026 · R039/R040/R041/R046 · U38/U39 · Status: **PROPOSED, awaiting founder choice. Independent review: ACCEPT WITH CORRECTIONS (all applied below).** No budget renewed, nothing installed or executed, no candidate searched, no consumed trigger reused. Sources read: `fedora-source-rights-disposition-2026-12-01.md`, `fedora-scanner-assessment-2026-12-01.md`, `workers/parser/component-independent-review.md`, `workers/parser/direct-candidate.json`, `scanner-alternatives-2026-11-30.md`, ADR-014, `infra/scanner/approved-assets.json` (empty), APPROVALS AUTH-008/009/010/013/029–033.

## Where ingestion actually stands

Functional ingestion needs two native things that do not exist yet: a **qualified malware scanner with definitions** and a **qualified PDF parser in an isolated worker image**. Everything around them (broker, fences, manifests, cleanup, adapter code) is built and synthetic-tested. Nothing else on the DEV-010 critical path is blocked by software we can write now.

## Separation of what is blocking

| Class | Item | Status |
|---|---|---|
| Technical defect | None open in the scanner or PDF candidates. Fedora ClamAV 1.4.7 carries `openssl3-libs 3.5.9-1.fc45`, which sits under the four OpenSSL findings; Fedora lacked a fixed package on 1 Dec. | Real, but supplier-side |
| Incomplete evidence | Fedora route: exact source tarball not retrieved (4.1 of 30.3 MB, checksum unverified); library/updater/base RPM signatures unchecked; libxml2 row absent; definitions provenance/freshness; isolation config. PDFium: commit and linker manifest inferred, not proven; Little CMS advisories carried forward unchecked; commit-only OSV is limited coverage. | Open |
| Licensing obligations | ClamAV is GPLv2 (blank `clamav_rust` label is a metadata gap, notice seen upstream). AOM patent terms carry reciprocity/termination duties; Apache-only crates need GPLv2 compatibility review; libc++/libc++abi legacy notices must ship with wheel notices. None is a bar; each is a recorded task. | Open, tractable |
| Unavailable artifact | Fedora source RPM download timed out. No fixed Fedora OpenSSL package observed. Official docs list signed 1.4.7 LTS installers, but they bundle their own libraries (embedded-library evidence missing). | Unavailable |
| Founder decision | (1) Which single scanner route to spend the next bounded budget on. (2) Whether the PDF worker base may be glibc (see below). PDF engine choice is **already decided**: AUTH-013 selected direct PyPDFium2. The "founder choice is pending" wording is in `workers/parser/component-independent-review.md` line 20 (dated 19 Nov, same day as AUTH-013), not in the Dec 1 files; it is stale and is superseded by AUTH-013. | Needs one answer |

## Key observation: a proven route already exists in this repo

AUTH-029 to AUTH-033 solved an analogous image problem for PostgreSQL (the method can be reused only under new scope, since AUTH-029's waiver covered five exact PostgreSQL packages): pinned official Alpine v3.24 signed `.apk` files installed offline with exec-form `/sbin/apk --network none --no-scripts`, strict static OCI inspection, Syft/Grype/KEV scan, and review. Result: `critical=0, high=0, unknown=0, kev=0`. The packages added on top of `postgres:17.12-alpine3.24` were the **fixed** `libcrypto3/libssl3 3.5.10-r0` and `libxml2 2.13.9-r5`, available in Alpine `v3.24/main`; these are the two libraries holding the Fedora ClamAV route. Reusing the method (not a new method) for ClamAV is the shortest path to a scanner that can clear the existing thresholds.

Honest caveats: (a) I have **not** verified that Alpine v3.24 `community` ships a ClamAV 1.4.x package, its exact version, its dependency closure, or that it links the same OpenSSL/libxml2. That is Step 1's job. (b) ClamAV adds libs the PostgreSQL work never saw (libclamav, libmspack, libcurl/json-c/pcre2 and so on) needing their own advisory disposition. (c) Alpine's package is distribution-patched, so it is a *different candidate* from the exhausted Fedora and `AUTH-009` image routes, and under the AUTH-009/010/013 wording needs a new founder authorization. This knowingly overrides the earlier guidance not to begin a third supplier hunt: the founder would be authorizing exactly one more candidate. Not hunted or fetched in this session.

## Recommended route: "Scanner-A" (bounded, 1 engineering day, 2 correction cycles)

**Unit A1 (go/no-go, authorize first, about 1 hour):** read only the signed Alpine v3.24 `APKINDEX` metadata and key; report the exact ClamAV version (any release currently supported under the official ClamAV end-of-life policy), full dependency closure and whether it uses libcrypto/libssl 3.5.10 and libxml2 2.13.9-r5 or newer. No download of packages, no CI. Stop and report; proceed to A2 only if the closure is viable. Cheap alternative to record: re-read Fedora's signed metadata once to see whether `openssl3-libs 3.5.10` shipped (would not by itself clear Fedora: source, libxml2 and signature gaps remain).

**Unit A2 (only after A1 go):**
1. Using the A1 result, record the exact package set: version, SHA-256, signature, dependency closure, scripts/triggers, source, patches, notices.
2. Download exact `.apk` files as data; verify RSA signature and checksum with the existing reviewed host verification used in AUTH-029+.
3. Assemble a **scanner image only** on a newly pinned and separately reviewed Alpine 3.24 base digest (not the PostgreSQL image). The base's own `/sbin/apk` does execute during the build (exec-form, `--network none`, `--no-network`, `--no-scripts`); the candidate scanner binaries never run. Static OCI inspection plus Syft/Grype/KEV scan under unchanged `standard` thresholds. Scan coverage caveat: Syft/Grype read the package database and may miss bundled code (`libclamav_rust` crates, vendored libmspack) and depend on Alpine security-database coverage, so an embedded-component inventory is required alongside the scan.
4. Record definitions provenance question (official `cvd` signing, freshness, offline read-only promotion) as a design note only.
5. Independent review of artifacts and scan; then write records.

**Acceptance criteria:** critical=0, high=0, unknown=0, kev=0 on the scanner image. A non-applicability analysis of a remaining High or unknown finding is only evidence for a separate founder decision, never a pass, waiver or date extension; all signatures and hashes verified; full license/notice inventory including GPLv2 obligations; definitions route named with source/rights/freshness rule; independent verdict recorded. Medium findings reported honestly as in AUTH-033.

**CI execution rule:** A2's one disposable CI scan is a single attempt on a new, previously absent reserved ref with a named workflow, independent preparation review recorded before the push, and no automatic retry. The two correction cycles apply to static preparation only; any re-run needs a fresh founder decision, as AUTH-029 to AUTH-032 did.

**Stop conditions:** no Alpine ClamAV release currently supported under the official ClamAV end-of-life policy; any unfixed High/Critical/KEV/unknown finding; unverifiable signature or provenance; dependency needing network or scripts at install; budget exhausted. On stop, record evidence and present options (official signed static installer route needs embedded-library inventory, or GuardDuty, which is paid and out of scope). Do not start a third hunt.

**Explicitly out of scope:** starting `clamd`/`clamscan`, downloading definitions, scanning any file, source builds, paid services, new exceptions, severity relaxation, edits to pins/bindings, merging held PRs, reusing any of the 7 consumed experiment refs.

**Next unit if Scanner-A passes (needs its own authorization):** one disposable synthetic-CI run of the scanner image against authored EICAR/clean-PDF/broker-test-rule fixtures with missing/stale definitions and unavailable-service negatives, asserting zero parser invocations on any non-clean result.

## PDF side (no decision needed now, one flag)

- Close, within the existing AUTH-008/013 scope and without installing: record preserved notices, correct the stale "pending" wording, and mark remaining PDFium provenance as inferred (per the independent review's own recommendation).
- **Flag:** the reviewed wheel is `manylinux_2_17_x86_64` (glibc). An Alpine (musl) worker cannot run it. Either the parser worker uses a separate glibc base image (needs its own pinned image review, same Option C method possible with Debian/Ubuntu archive packages) or a `musllinux` wheel is a different artifact needing fresh review. Scanner and parser run as separate isolated workers, so Scanner-A does not constrain this. This is the second founder question and should be asked only after Scanner-A returns.
- Real Arabic/bilingual corpus fidelity (R039) stays held; OCR/layout/math/table/diagram remain open requirements.

## Authorization genuinely required

One answer: **authorize Unit A1 only (go/no-go)** now, with A2 requested after A1 reports. Alternatives: wait for a Fedora fixed OpenSSL package; or choose the official static installer route. Everything else in this proposal is within existing scope.

## Status of review

Independent review (read-only opus agent, 5 Dec 2026): ACCEPT WITH CORRECTIONS; corrections applied, not re-reviewed. Effort: single pass, no external fetches.
