# Ed25519 library rights and maintenance check (read-only research)

All sources accessed 2026-12-07. Nothing was installed, downloaded or run. These are research findings, not legal advice. U39 review is still needed before adoption.

## 1. `cryptography` (pyca)

- **Latest version:** 51.0.1, uploaded 2026-12-04. `License-Expression: Apache-2.0 OR BSD-3-Clause`. `license_files: LICENSE, LICENSE.APACHE, LICENSE.BSD`. Requires-Python `>=3.9` (excluding 3.9.0 and 3.9.1). Runtime dependency is `cffi>=2.0.0` on CPython (`typing-extensions` only below 3.11; `bcrypt` only with the `ssh` extra). Source: https://pypi.org/pypi/cryptography/51.0.1/json
- **Licence wording:** the repository LICENSE says the code is available under "either" LICENSE.APACHE or LICENSE.BSD, and contributions are made under "both". Source: https://github.com/pyca/cryptography/blob/main/LICENSE
- **What the wheels bundle:**
  - The wheels statically link OpenSSL. Source: https://cryptography.io/en/latest/installation/
  - The 51.0.0 changelog says wheels use OpenSSL 4.1.1, 50.0.2 used 4.0.3, and 50.0.1 used 4.0.2. Source: https://cryptography.io/en/latest/changelog/
  - OpenSSL is licensed Apache-2.0 (LICENSE.txt on master). That 4.1.1 uses this same file is inferred from master. Source: https://raw.githubusercontent.com/openssl/openssl/master/LICENSE.txt
  - The Rust crates compiled in are asn1 0.25, base64 0.23, cfg-if, foreign-types, openssl 0.10.80, openssl-sys 0.9.116, pem 4, pyo3 0.30 (abi3/abi3t) and self_cell 1. Source: https://github.com/pyca/cryptography/blob/main/Cargo.toml
  - Crate licences: asn1 is BSD-3-Clause (https://github.com/alex/rust-asn1). self_cell is Apache-2.0 OR GPL-2.0, so we would elect Apache-2.0 (https://github.com/Voultapher/self_cell). Licences for pyo3, openssl, base64, pem, cfg-if and foreign-types are **UNVERIFIED** here.
- **Notice duties (inference):** the wheel metadata declares only pyca's own licence files. It does **not** list an OpenSSL licence or any Rust crate licences. Whether the wheel ships those texts anyway is **UNVERIFIED**. If we put the wheel in a container image, we redistribute OpenSSL (Apache-2.0 §4: include the licence text and any NOTICE) and the crate licences ourselves. So the image needs a third-party notices file that we assemble: cryptography (whichever licence we elect), OpenSSL Apache-2.0, each Rust crate's licence, and cffi plus pycparser. cffi 2.1.1 metadata says `MIT-0`, which needs no attribution (https://pypi.org/pypi/cffi/json). The pycparser licence is **UNVERIFIED**.
- **Building from source:** needs Rust 1.85.0 or newer, a C compiler, Python headers, and OpenSSL and libffi headers. Source: https://cryptography.io/en/latest/installation/ and Cargo.toml `rust-version`.
- **Wheels for 51.0.1** (source: https://pypi.org/project/cryptography/):
  - Tags: abi3 for cp39 and cp311, abi3t for cp315, plus cp314t (free-threaded).
  - Linux: manylinux glibc 2.17, 2.28 and 2.34 on x86-64 and aarch64, plus musllinux_1_2 on x86-64 and aarch64.
  - There is no plain cp314 wheel. Standard CPython 3.14 uses the cp311-abi3 wheel, because Stable ABI extensions are "ABI-compatible with all Python 3 releases from the specified one onward" (https://docs.python.org/3.14/c-api/stable.html).
  - So pip should give an Alpine (musl 1.2) image a binary wheel. Pip 21.2.4 or newer is needed for musllinux (installation page).
- **Ed25519 API:** available since 2.6.
  - `Ed25519PrivateKey.sign(data)` returns a 64-byte signature.
  - `Ed25519PublicKey.verify(signature, data)` returns None or raises `InvalidSignature`.
  - Raw keys load with `from_private_bytes` and `from_public_bytes` (32 bytes; `ValueError` otherwise). `private_bytes_raw` and `public_bytes_raw` exist since version 40.
  - Source: https://cryptography.io/en/latest/hazmat/primitives/asymmetric/ed25519/
- **Release cadence:** majors 46.0.0 (2025-09-16), 47.0.0 (2026-04-24), 48.0.0 (2026-05-04), 49.0.0 (2026-06-12), 50.0.0 (2026-07-31) and 51.0.0 (2026-12-01), plus frequent point releases. Source: changelog above.
- **Advisories** (from page 1 of https://github.com/pyca/cryptography/security/advisories; page 2 not read):
  - "Vulnerable OpenSSL included in cryptography wheels": GHSA-537c-gmf6-5ccf (2026-06-09), GHSA-79v4-65xg-pq4g (2025-02-11) and GHSA-h4gh-qq45-vh27 (2024-09-03).
  - Library bugs: GHSA-r6ph-v2qm-q3c2 (High, SECT-curve subgroup validation, 2026-02-10), GHSA-p423-j2cm-9vmq (buffer overflow with non-contiguous buffers, 2026-04-08), GHSA-g6cj-pr64-35w5 (PKCS#7 Bleichenbacher oracle, CVE-2026-69247, 2026-07-31), and several Low X.509 issues.
  - None of these is listed as an Ed25519 issue. That observation is limited to the visible summaries.

## 2. PyNaCl

- **Latest version:** 1.6.2, released 2026-01-01. License `Apache-2.0`. `license_files: LICENSE, licenses/LICENSE.libsodium.txt`, so the libsodium licence does ship in the metadata. Requires-Python `>=3.8`. Depends on `cffi>=2.0.0`. Source: https://pypi.org/pypi/PyNaCl/1.6.2/json
- **libsodium:** ISC licence, © 2013-2026 Frank Denis. The condition is that the copyright and permission notice "appear in all copies". Source: https://raw.githubusercontent.com/jedisct1/libsodium/master/LICENSE
- **Bundled libsodium version:** 1.6.2 bundles 1.0.20-stable (2025-12-31) and fixes CVE-2025-69277. 1.6.0 (2025-09-11) added free-threaded 3.14 support and dropped Python 3.6 and 3.7. Source: https://pynacl.readthedocs.io/en/latest/changelog/
- **Maintenance:**
  - Releases: 1.5.0 (2022-01-07), then 1.6.0, 1.6.1 (2025-11-10) and 1.6.2. That is slow, with a 3.5-year gap before 1.6.0. Source: https://pypi.org/project/PyNaCl/
  - The repo shows 55 open issues and 11 open PRs. The latest commit date was not visible, so it is **UNVERIFIED**. Source: https://github.com/pyca/pynacl
- **Wheels:** cp38-abi3 and cp314t, each for manylinux 2014/2.17, 2.26/2.28 and 2.34 (x86-64 and aarch64), musllinux_1_2 (x86-64 and aarch64), Windows and macOS universal2. Source: https://pypi.org/project/PyNaCl/
- **Ed25519 API:**
  - `SigningKey(seed32)` / `.generate()` / `.sign()` returns a `SignedMessage`.
  - `VerifyKey(pub32).verify(msg, sig)` raises `BadSignatureError`.
  - Source: https://pynacl.readthedocs.io/en/latest/signing/

## 3. Python standard library

- `hashlib` has hashes, keyed BLAKE2 (a symmetric MAC), PBKDF2 and scrypt. It has no sign or verify API. Source: https://docs.python.org/3.14/library/hashlib.html
- `hmac` is symmetric only (same page, "See also").
- `ssl` covers TLS sockets, contexts and certificate helpers. Private keys are used only for handshakes (`load_cert_chain`), and it has no API for signing arbitrary data. Source: https://docs.python.org/3.14/library/ssl.html. The last ~28% of that page was not read, but nothing suggests such an API.
- **Conclusion:** the stdlib has no public-key signature API.

## 4. Other option (one line)

- **`openssl pkeyutl` via subprocess (inference, not sourced):** it depends on the image's OpenSSL build and version. It also brings in argv and temp-file key handling risks, error parsing, process overhead, and a less testable failure surface. Not recommended.

## Commercial-use conclusion and maintenance implications

- **Rights:** both candidates use permissive licences. cryptography is Apache-2.0 OR BSD-3; its bundled OpenSSL is Apache-2.0; its crates are BSD, Apache or dual-licensed with an Apache option. PyNaCl is Apache-2.0 with ISC libsodium. cffi is MIT-0. There are no copyleft-only or paid terms among the verified items. Commercial use looks permitted, subject to notice duties. Licences of the remaining crates are **UNVERIFIED**.
- **cryptography:** fast patch cadence. OpenSSL CVEs arrive through the wheel (three such advisories since 2024), so we must rebuild images promptly on each cryptography release. Notice and SBOM work is heavier because of the OpenSSL plus Rust-crate set, which the wheel metadata does not declare.
- **PyNaCl:** a smaller attack surface (libsodium) and simpler notices, since the libsodium licence is declared. But releases are infrequent and it adds a separate dependency. cryptography is already a common transitive dependency (UNVERIFIED for this repo).
- **Both:** pin hashes, track GHSA feeds, and generate an SBOM from the installed wheel, not just the lock file.
