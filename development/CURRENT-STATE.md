# Current checkpoint — 5 December 2026 (recovery decision)

Branch `codex/scanner-pdf-recovery-decision-2026-12-05`, stacked on `codex/registration-authority-fence-2026-12-05` (draft PR #32, head 2e1027d, six checks green). Records-only: adds `evidence/scanner-pdf-recovery-decision-2026-12-05.md` (proposal, independent review ACCEPT WITH CORRECTIONS, corrections applied, not re-reviewed) and `evidence/runtime-bypass-audit-2026-12-05.md` (two read-only agent audits; no code changed, no tests run beyond document checks). No source touched; exact tested source remains acb14fc.

Recommendation awaiting founder: authorize **Unit A1 only**, a read-only go/no-go on one Alpine v3.24 ClamAV package set from signed APKINDEX, before any download or CI. Alpine route is an unverified lead, a new candidate that knowingly overrides the earlier no-third-hunt guidance. PDF engine already chosen (AUTH-013); open PDF item is a glibc worker base because the reviewed wheel is manylinux. Native budgets stay exhausted; nothing renewed, installed or run; consumed refs untouched.

Held: native scanner/PDF, definitions, real uploads, F3. Open software findings (legacy `process` caller-supplied assets, dict clean-scan verdict) not implemented.

A1 done (founder-authorized in chat): signed Alpine v3.24 indexes verified; ClamAV 1.4.7-r0, 32-package closure, libcrypto3/libssl3 3.5.10-r0 and libxml2 2.13.9-r5 in index. Verdict GO to A2, not qualification. See evidence/scanner-a1-alpine-clamav-gonogo-2026-12-05.md. A2 not started; needs founder authorization.
