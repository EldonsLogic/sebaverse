# DEV-010 — Native boundary and open-source-only review

1 December 2026. R040/R041/R046, U38/U39. Threat: unsafe uploaded data reaching native scanner code; current exposure remains synthetic fixtures only, no scanner enabled. This is the next bounded static unit inside the existing one-day/two-correction candidate assessment, not a renewed investigation budget. No package scripts or inspected binaries executed.

## Actual artifact observations

Root authenticated library RPM `clamav-lib-1.4.7-1.fc45.x86_64.rpm`, 4,041,356 bytes, SHA-256 `c79669d5026944d6f58207cc55d48c46c2d5407c87b28ec02329992b0493e510`, using the existing bounded extraction helper plus gpgv exact Fedora45 fingerprint `4F50A6114CD5C6976A7F1179655A4B02F577861E`. Authenticated header contains the matching compressed-payload digest. This is the same limited static approach as the preceding receipt, not native rpmkeys.

Root read only three exact regular archive members using existing bsdtar output-to-stdout, stored them nonexecutable (0600), and inspected ELF dynamic tables/symbols with existing Apple LLVM llvm-objdump. No library loaded. [Retained observations and raw tables](fedora-applicability-2026-12-01/sha256.json):

- clamscan imports libclamav and libc. No direct OpenSSL/CMS/cipher/QUIC functions observed.
- libclamav imports libcrypto.so.3 but not libssl; its 16 EVP imports concern digests/signing/verification/key-size handling, not cipher initialization. No direct CMS_, PKCS7_encrypt, SSL_ or OSSL_QUIC imports observed. Its other imports include libxml2, compression/regex/JSON libraries and libc.
- libclammspack imports libc.
- libclamav DOES import dlopen/dlsym. Therefore direct-import absence does not close dynamically loaded paths. The first scratch substring tally mistakenly counted OPENSSL version labels as SSL functions; final retained report matches symbol names, raw tables preserved.

The evidence includes exact source-file/ELF hashes. Full base-plus-updates dependency closure is not captured; no independent binary reproducibility or artifact-to-source attestation is claimed.

## Source and build mapping

Official Fedora git ls-remote returned f45 branch commit `ec6cdfebcae0e1f45dd446669490402fb9e08644`. Root fetched [pinned spec](https://src.fedoraproject.org/rpms/clamav/raw/ec6cdfebcae0e1f45dd446669490402fb9e08644/f/clamav.spec) and [source manifest](https://src.fedoraproject.org/rpms/clamav/raw/ec6cdfebcae0e1f45dd446669490402fb9e08644/f/sources), preserved verbatim. Spec declares 1.4.7 release1, default no UnRAR, default no LLVM JIT, six applied patches and a modified `clamav-1.4.7-norar.tar.xz` Source0. Its source manifest records SHA512 `15cdbb3038d34bab7c0a86e161e9873c4c9e2f4f800a3537d37ec867ea82a83c8142a93e208b925691be3d384158b7497ef55f86e4cd731f12a5634164ee068c`. The modified tarball and patches have NOT been fully reviewed; branch commit observation is not attestation that this exact binary build used that revision.

Root separately read the [upstream commit archive](https://api.github.com/repos/Cisco-Talos/clamav/tarball/664452aed0a0e53f1c5cd9cdda0f4f4b5714c292) as tar data, 13,507,451 bytes, SHA256 `1daee5e4fb0dbf234b56a51db9d3b4f5ce39ef7c2b7118073d39d0d51fd07ead`. This differs from the earlier agent-reported archive identity; do not treat them as identical bytes. Root's targeted scan of regular text members <=2 MiB found no CMS_, EVP_Encrypt/Decrypt, EVP_CIPHER or GCM-SIV references; dlopen/dlsym occur in libclamav/others.c. Uppercase QUIC substring matched unrelated QuickBits identifiers, not evidence of a QUIC API. Source search is supporting evidence only; it does not cover Fedora modifications or indirect/provider dispatch. No source install/build scripts run.

## Per-finding status

The [official OpenSSL advisory](https://openssl-library.org/news/secadv/20261110.txt) contains five CVEs, even though four were the prior recorded hold set. Keep all five visible:

| Finding | Required operation | Current disposition |
|---|---|---|
| CVE-2026-107496 | CMS encryption with attacker-controlled EC recipient | Direct path not observed; indirect/build mapping incomplete, unresolved. |
| CVE-2026-88823 | AES-GCM-SIV affected incremental AAD/context sequence | No direct cipher API observed; provider/indirect paths incomplete, unresolved. |
| CVE-2026-95692 | AES-GCM-SIV initialization with nonstandard IV | Same limited evidence, unresolved. |
| CVE-2026-95691 | QUIC client processing retransmitted CRYPTO | No libssl/direct QUIC path; offline restrictions not runtime-proven, unresolved. |
| CVE-2026-88822 | QUIC automated peer detection | Additional advisory finding, same runtime qualification gap; unresolved. |

No finding removed, severity reduced, exception added or gate passed. The evidence makes scoped nonapplicability review plausible, not complete. Independent read-only fedora_scope_review supplied the bounded checklist: exact build mapping, explicit offline workload, relevant indirect/dynamic paths, separate dispositions and independent acceptance. No unbounded whole-code proof requested.

## U39 rights correction and decision boundary

Founder requires open-source tools/components, commercially compatible reviewed rights and no spend. All paid/proprietary fallbacks in earlier research are excluded from the active shortlist; historical records remain unchanged. Separate unmodified ClamAV executable with ordinary file/verdict exchange is the proposed boundary; owned backend must not link libclamav. [ClamAV library guidance](https://docs.clamav.net/manual/Development/libclamav.html) and [GPL FAQ](https://www.gnu.org/licenses/gpl-faq.html#MereAggregation) require reviewing actual combination/distribution. No blanket legal clearance follows from GPL or Fedora packaging.

Specific positive evidence: pinned Fedora spec explicitly strips GPL-incompatible UnRAR and default packages inspected contain no libclamunrar member. Final full runtime must also exclude that optional library and interface. Unsupported or partially scanned embedded RAR must quarantine, not count as clean. This behavior has NOT been run.

Specific outstanding rights: exact LICENSES.dependencies contains broad mixed licenses, a blank license label for clamav_rust and LicenseRef-BSD-2-Clause-WITH-AdditionRef-AOMPL-1.0. Their source/exception/notice and actual inclusion obligations require resolution. Neither a package SPDX expression nor free downloads establish clearance. Definition/bytecode terms, base runtime and any distribution/source-offer obligations remain open. Independent read-only licensing review supports only a conditional separate-process SaaS proposal; it did not clear exact packages. Hosting/bandwidth costs remain real, with no spending authorized.

## Checkpoint

fedora_source_mapping attempted source research but its turn failed with a cybersecurity-content flag; no completed mapping review attributed to it. Root performed the benign passive reads above. fedora_scope_review completed independent policy/prerequisite and conditional licensing review. No fabricated third reviewer, benchmark or scanner result.

Next bounded step: exact Fedora modified source/patch provenance and rights closure, then relevant dynamic/dependency paths and independent disposition. If remaining budget cannot establish this, mark candidate HOLD with specific gaps rather than repeat packaging hunts. Approved assets stay empty. No learner-visible capability was added by this security checkpoint.

Closing verification: make foundation-check passed, including 184 foundation positive/negative tests; document/link/arithmetic checks passed and git diff --check clean. Mocked npm timeout output is the existing passing negative fixture. These checks validate records/rules, not scanner security or actual runtime behavior. Exact native-boundary findings have no independent acceptance yet and are not a nonaffected disposition.
