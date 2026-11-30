# ADR-014 — Minimal digital-PDF PoC adapter

Status: **Founder-selected bounded PoC direction under AUTH-013**, 19 November 2026. The direct adapter is selected for the first authored text-only PDF PoC; dependency/runtime/phase clearance is not granted. Requirements: R039, R040, R041, R046. Related: ADR-006, ADR-007, AUTH-008 and DEV-010.

## Problem and observed evidence

The Docling Slim 2.150.1/PyPDFium2 candidate resolves 43 Python packages. Shared wheels include NumPy, pandas, lxml, Pillow and native Rust extensions; all eight shared wheel archives are now hash verified. In contrast, the exact PyPDFium2 5.15.2 wheel’s METADATA declares no Requires-Dist entries. The package itself includes native PDFium and bundled components. One Python package is not one native dependency or a security clearance. [Candidate](../../workers/parser/alternate-candidate.json), [shared inventory](../../workers/parser/shared-wheel-inventory.md), [native evidence](../../workers/parser/native-closure-review.md), [component findings and independent review](../../workers/parser/component-independent-review.md).

## Selected bounded change

For the initial authored digital-PDF PoC only, implement an owned adapter directly against the same exact reviewed PyPDFium2 backend instead of installing the full Docling wrapper. Keep the selected web/backend/database, private broker, job authority and untrusted-result contract. Docling remains the selected advanced extraction direction pending its separate qualification; it is not installed or removed by this proposal.

The adapter would accept a broker-issued local read-only PDF and bounded signed job manifest in an isolated worker, never a client URL or arbitrary filesystem path. No learner database credentials, broad egress or implicit assets. Preserve source hash, object/dispatch/generation, parser version, page identity and stable anchors; review any contract extension for geometry before implementing it. Enforce byte/page/text/output/time/process limits, cancellation and deletion. Parsing also requires a verified clean scan attestation bound to the exact object, source hash, dispatch and generation. Recheck live authorization, consent, edition and rights at broker publication/resolution. Results remain needs_review until the existing scoped rights/extraction approval path succeeds. Source text grants no tools or authority.

This scope covers embedded digital text only. Scanned/image-only, malformed, partial and over-limit documents stay held with actionable states. Arabic and bilingual order, critical notation, rotated pages, anchors and source fidelity must be measured on authored fixtures, not assumed. OCR, tables, formulas and diagrams remain visible R039 requirements. A text-only PoC does not complete DEV-010 or pass F3 by itself.

## Choices and tradeoffs

1. **Approve the direct adapter for the bounded PoC (recommended).** Removes 42 Python package versions from the proposed parser dependency set; the final image/runtime footprint remains unmeasured. Reduced review, startup, storage or runtime cost is an inference until measured. Adds a small owned extraction/provenance adapter and may offer less layout structure than Docling. Retains native PDFium, licensing/advisory, worker image, malware scanner, isolation and execution checks. No new package candidate, rights waiver or scanner exception.
2. **Keep the full Docling wrapper for the PoC.** Preserves the current SDK path and richer document representation. Complete applicable reviews of all 43 packages before installation, import or execution; imports occur only after dependency and execution permissions qualify. More dependency work; no claim that quality or performance will be better until tested.

The founder selected option 1 on 19 November. Implementation and synthetic unit tests are authorized under AUTH-013; actual native execution remains held until qualification. Either approach needs independent artifact review and actual tests before enablement. No paid services, source build, production, deployment or real-minor data is authorized.

## Reviewable next increment

Pin the one exact wheel in a separate worker boundary after its review qualifies; implement the minimal adapter with synthetic tests for limits, provenance, unavailable scanner and stale jobs. Obtain independent review. Run an authored-fixture process only after runtime/scanner/isolation gates clear, record actual fidelity and resource use, then compare whether Docling is needed for the next extraction capability. Do not advance to F4 while F3 remains held.

## Authority design disposition — 29 November 2026

**Disposition: adopted for architecture planning after independent review; runtime remains disabled.** This appendix resolves the next design question only. AUTH-013 selects the direct adapter; no new runtime or phase permission is inferred. Requirements R039/R040/R041/R046; DEV-010; RISK-F3-004 remains open.

This amendment condenses the [production authority proposal](../../workers/parser/production-authority-proposal.md) and its [independent revision review](../../development/evidence/worker-authority-revision-review.md); their runtime limitations remain binding.

Use a trusted same-host supervisor and source-release gate for the bounded PoC. The trusted launcher verifies bounded job envelopes; the broker verifies scan envelopes. The scan controller validates its authenticated grant and issues a source-bound scan attestation. Signed verification stays outside the native engines. Scanner and parser receive neither signing keys nor learner database credentials. The existing key-bearing `digital_pdf.run_job` and SDP1 fixture stay unchanged and disabled as fake-engine contracts; they are not the production native-process interface. Future production composition requires a separately reviewed keyless parser entry point receiving only the released read-only source handle and bounded metadata. Never supply a native factory to the existing key-bearing fixture path. Its interface split requires contract revision, implementation and qualification before activation. The native scanner and parser receive separate read-only views of the same verified immutable source. Only an independently bound complete clean scan may permit parser release; worker claims cannot authorize themselves.

The endpoint delivering a readable capability must hold the shared authority fence through first recipient reachability. Every authorization-invalidating writer, including administrative routes, must participate. A database preflight, committed ticket or lock released before descriptor delivery is insufficient. Durable one-use stage claims are consumed on ambiguous delivery or owner loss; retry requires a new dispatch and scan. Regrant cannot revive an old claim.

Both signed envelopes remain within the issuance-fixed deadline and earliest authority cutoff. Enforce expiry at actual readability and visible acceptance, not just before a potentially delayed handoff; a monotonic stage budget prevents clock rollback extending work. If the selected transport cannot enforce these edges, it remains disabled. Supervisor loss fences stale work and triggers bounded process-tree termination, descriptor closure and staging cleanup; unresolved cleanup stays held and accounted.

The broker rechecks live authority and provenance at final acceptance, and output stays `needs_review` until separate rights/extraction review. Do not treat accepted transport as accepted educational content. No HTTP/UI/native integration is enabled by this proposal.

Independent architecture review by `/root/authority_disposition` accepted this design-only disposition after clarifying the fixture/production split and role-specific key allocation. See [disposition evidence](../../development/evidence/worker-authority-disposition-2026-11-29.md). Runtime qualification still requires the existing [acceptance plan](../../development/evidence/worker-authority-acceptance-plan.md), including both revocation race orders, actual descriptor reads, stale/replayed claims, boundary expiry delays, lost acknowledgments, descendant teardown and retained-byte accounting. All those runtime cases remain NOT RUN for this amendment. Existing fixture tests and hosted PostgreSQL tests cannot substitute for them.
