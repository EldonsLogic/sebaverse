# DEV-010 — Fedora scanner static checkpoint, 1 December 2026

R040/R041/R046, U38 continuation. Threat and budget remain the one-day/two-correction static candidate assessment recorded in scanner-alternatives-2026-11-30.md. Current exposure is synthetic-only; no scanner enabled. Root owns acquisition, independent helper inspection, cryptographic invocation and records. Real parallel agents fedora_trust owns the scratch extraction helper only, fedora_advisories owns read-only advisory research. Both gpt-6.1-sol medium per spawn receipts.

## Actual results

The exact ClamAV main RPM `1.4.7-1.fc45.x86_64`, 6,739,485 bytes, matches the metadata SHA-256 `c67bb70145ade405f50b32f72f1e6d4319348637dcc914701456b0d9b11f6e88`. Downloaded as data from the previously identified Fedora-listed Stuttgart mirror; no installation, payload extraction, scripts, candidate binaries or signatures database executed.

[Official Fedora security page](https://fedoraproject.org/security/) publishes Fedora45 fingerprint `4F50A6114CD5C6976A7F1179655A4B02F577861E`. The [official certificate bundle](https://fedoraproject.org/fedora.gpg) matched. Existing gpg/gpgv verified the extracted RPM immutable-header RSA signature with an isolated keyring containing only that fingerprint. Exit zero and exact VALIDSIG observed; compressed payload SHA-256 matches the value inside the authenticated header. Header mutation causes gpgv exit 1/no VALIDSIG; payload mutation causes helper refusal. These are limited static checks, not native rpmkeys validation or a reusable approved package-verification tool. Only the main RPM signature was checked; library/updater/base runtime signatures remain outstanding.

The scratch helper was authored by fedora_trust from [RPM v4/header specifications](https://rpm.org/docs/6.0.x/manual/format_header.html), inspected by root before execution. It bounds sizes/layouts, rejects unsupported signature forms, never extracts payloads or performs signature cryptography. Existing GnuPG performs cryptography. Its source, extraction receipt, exact gpgv status and mutation receipt are preserved in [the evidence directory](fedora-scanner-2026-12-01/sha256.json). It is evidence code, not a product dependency. GnuPG import emitted local agent IPC warnings; public keys imported and independent gpgv verification exited zero. No user keyring modified.

## Security hold remains

Today the official Fedora45 updates metalink changed. A fresh HTTPS retrieval and declared checksum chain verified repomd `b6dbb5c50755de45b4739b50fd4f5ab72fed4321bd0deaf605f21a2df28f82a8`, compressed primary `ade0b4158e83253f809f40bf844fc25aa4ddda7696bf635437c81bf75ec70a8f` and decompressed primary `88edf3b889e96f4245d0dc18a5a2b25cd5a9fdec69ec5b623de432285efe16a7` (56,933,111 bytes). This is metadata integrity linkage, not signed RPM verification of the dependency set. Small originals and parsed rows retained; large primary remains ignored in work/.

Fresh metadata still lists `openssl3-libs` epoch1 `3.5.9-1.fc45` (SHA-256 `60fdefdada231053ca4da86e69ecd2706fd09bab7690cf978c7f0b24d41c17fc`). Existing package metadata identifies libclamav's OpenSSL3 dependency. [OpenSSL's official advisory](https://openssl-library.org/news/secadv/20261110.txt) identifies 3.5.10 as remediation, with releases scheduled for 1 December; a scheduled release is not a verified available Fedora package. No corresponding exact-package backport established. CVE-2026-107496 requires CMS encryption to attacker-controlled EC recipients; TLS/QUIC do not use that path. That condition does not establish scanner non-applicability. The other three prior OpenSSL findings also require assessment. No severity, exception, approval date or binding changed.

The updates-only index lacks libxml2 rows. Complete dependencies require authenticated release/base plus updates resolution; published package-page versions are not substitutes. Full source/patch/notice closure, advisory inventory, definitions, isolation and extraction fidelity remain NOT RUN. Candidate unqualified; approved-assets registry unchanged. Do not interpret authenticity as safety.

## Next action and limits

Finish the bounded source/applicability check or establish an exact fixed signed runtime. If neither is demonstrable, stop this candidate with the unresolved finding and a concrete secondary route; do not repeatedly refresh repositories or begin a third supplier hunt. No new paid service, external file submission, real data, deployment or scanner exception authorized. The earlier official static installer fallback still needs embedded-library evidence and may share the same hold.

Separately, PR17 manifest settlement was merged normally after independent acceptance and six final hosted successful checks. GitHub reports merge `bc5ab700aa9fa56832e177c1fc589a28ed2e1ee1`. This changes no F3 gate.

## Bounded source applicability lead — agent-reported evidence

The independent read-only advisory agent reports inspecting official ClamAV tag `clamav-1.4.7`, annotated tag `c50a071afef9b37a3f5ff910e1ccc8e384664ccb` resolving to [commit 664452aed0a0e53f1c5cd9cdda0f4f4b5714c292](https://github.com/Cisco-Talos/clamav/tree/664452aed0a0e53f1c5cd9cdda0f4f4b5714c292). It reports archive SHA-256 `372625989c1d1caf2b40fb9f06b675985eee36119b8df95838eaee26df3ba4dc`, 13,509,635 bytes and no CMS_ references in text source. Root has not independently fetched/reproduced that source search; the archive was examined in agent memory and is not a retained artifact. This is an applicability lead, not a closure receipt.

Inference: exact-package applicability qualification may be more useful than another distribution hunt. Next bounded unit is map Fedora source/patches and actual artifact imports/relevant indirect paths to the CMS-encryption prerequisite, consider the other three OpenSSL findings separately, then independent review. No new tool installation or package execution implied. If reachability cannot be established within remaining budget, record unknown rather than waive.

Reporting review: fedora_trust inspected these receipts and found no material trust/scope overclaim; explicitly not independent acceptance of its own helper. Root reviewed helper layout/coverage and performed gpgv/tamper checks. Documentation/foundation closing check: make foundation-check passed, 184 tests; mocked npm-timeout JSON is a passing negative fixture. No product/runtime qualification test run and no phase advanced.
