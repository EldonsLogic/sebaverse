# Current checkpoint — 5 December 2026 (scanner A2)

Branch `codex/scanner-a2-alpine-clamav-prep-2026-12-05`, stacked on `codex/scanner-pdf-recovery-decision-2026-12-05` (draft PR 33) on the PR 32 branch (head 2e1027d, tested source acb14fc, six checks green). Founder authorized A1 and A2 in chat (AUTH-034). A2 ran once on reserved ref `codex/scanner-a2-authorized-20261205` (consumed): run 47560170696 success at 3fa7d5e.

Result: ClamAV 1.4.7-r0 candidate image built offline from 24 signature-verified Alpine packages; Syft/Grype critical/high/unknown/KEV all 0, 3 Medium BusyBox CVE-2025-60876 matches; crate inventory inconclusive. Accepted only as a vulnerability-match candidate build; **scanner not qualified**. `approved-assets.json` still empty. See evidence/scanner-a2-run-47560170696.md.

Not done and held: detection tests, definitions (official database rights unread), runtime isolation, parser worker (glibc base needed for the reviewed PyPDFium2 wheel), real uploads, F3. Open audit findings (legacy process caller-supplied assets, dict clean-scan verdict) not implemented. No product tests run this session; document/foundation checks and 54+43 helper tests passed locally. Next: founder choice A3 vs PDF worker base.

A3 terms read (founder: 'A3, read terms first'): official ClamAV signature database commercial-use terms UNCLEAR from primary sources (evidence/scanner-a3-definitions-terms-2026-12-05.md; fetched via summarising reader, quotes need live re-check). Engine GPLv2; authored test signatures loadable via clamscan -d. Official definitions stay held. A3 not started; awaiting decision to run test-signature-only A3.
