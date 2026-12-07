# Scan-result key custody proposal (AUTH-047, 7 December 2026)

**Status:** proposal for a founder decision; documentation and inspection only.
- **Not done:** no key was generated or provisioned, no dependency installed, nothing executed, no registry or `approved-assets.json` change, no KEV refresh.
- **Scope:** RISK-F3-004 (key provisioning), R040, DEV-010.
- **Unchanged:** all execution and qualification holds. PR 40 stays unmerged.
- **Review:** an independent AI review is in section 10. No human review is claimed.

## 1. What exists today (inspected at `64223ad4`)
| Key / control | Where | Fact |
|---|---|---|
| Result key map | `backend/modules/ingestion/service.py:193` | `SCAN_RESULT_KEYS = MappingProxyType({})`. Empty module state, keyed by `scanner_id` with no key ID. Only tests populate it (`backend/tests/ingestion/test_runtime_assets.py:84-104`, `scan_result_fixture.RESULT_KEY`). |
| Result verification | `service.py:196-215` (`verified_scan_result`) | It refuses unless the map is an exact `MappingProxyType` and the key is bytes of 32–4096 bytes. It takes `scanner_id`, dispatch, source and byte count from broker state, and image and digests from `RUNTIME_ASSETS`. |
| Result envelope | `workers/parser/scan_result_envelope.py` | Schema `sebaverse.scan-result.v2`, HMAC-SHA256 over `contracts.canonical`, constant-time compare, `expires_at` within `now+1..now+120` s (`MAX_TTL_SECONDS`), fixed `status: clean`, 128-bit `invocation_id`. Its docstring already says the key is in-process and is not a boundary against hostile same-process code. |
| Controller signing | `workers/parser/scanner_controller.py:424-708` (`attest_scan_run`) | `scan_key` and `result_key` are plain parameters; equal keys are refused (`hmac.compare_digest`, L568). `invocation_id = secrets.token_hex(16)` (L632). **No caller outside tests**, so the controller's key source is undefined. |
| Broker acceptance | `service.py:316-318` (`_process`) | Calls `verified_scan_result` with broker-owned binding. One use per dispatch comes from the durable scanner claim and `dispatch_id` binding, not from tracking the invocation. |
| Bridge acceptance | `backend/modules/ingestion/authority_bridge.py:378-421` (`record_clean_scan`) | Same verifier. Replay: `invocation_id` is added to an **in-memory** set (`_used_invocations`, L180, L412-415) before the gate is called. **It does not survive a restart.** |
| Launcher job/scan envelopes | `contracts.py:55-62`, `launcher_preflight.py:26-50`, `digital_pdf.py:176-195` | Separate HMAC envelopes with different field sets and keys. |
| Per-dispatch keys | `workers/parser/dispatch_provisioner.py:337-341` | `job_key` and `scan_key` drawn with `secrets.token_bytes(32)`, redrawn if equal, zeroed after use. No result-key role. |
| Environment | `backend/config/environment.py:17-19` | Only `SEBAVERSE_ENV` (`local`/`production`, default production). No ingestion key reads from a file, an environment variable or settings anywhere. |

ADR-014 (`architecture/adr/ADR-014-minimal-digital-pdf-poc.md:34`) already fixes the roles:
- the trusted launcher verifies job envelopes;
- the broker verifies scan envelopes;
- the controller issues the source-bound attestation;
- "Scanner and parser receive neither signing keys nor learner database credentials."

This proposal fills in the custody of the **result** key inside those roles. It does not change them.

## 2. The actual trust boundary
**HMAC (today).**
- Signing and verifying use the same secret. Every holder of the result key can forge a clean result for any dispatch whose broker-side facts it knows or can guess.
- Today no key is provisioned anywhere; only tests hold keys. Under the design as built, the holders would be the controller and every verifier: the broker and the bridge, and any process, backup, crash dump or log that sees the key.
- Each new verifier therefore widens the forging surface.

**Public-key signatures (Ed25519).**
- The controller holds the private key; verifiers hold only the public key. Leaking a verifier's key material (settings dump, backup, replica, CI log) does not let anyone sign.

**What neither scheme protects against:**
1. **A compromised signer.** Whoever controls the controller, or its private key, can sign anything. A signature proves *which key* signed, not that a scan was correct.
2. **A compromised verifier that owns the decision.** The broker decides whether to accept. Hostile code running inside the broker can skip verification entirely. Public keys protect the *key material*, not the decision path.
3. **The runner's raw facts.** The controller maps raw run facts that it still trusts from the runner (stated in the envelope docstring). Neither scheme makes a scan a malware clearance.
4. **Same-process code.** While the controller and the broker share a process (today's tests and any synthetic composition), key separation of either kind is not a security boundary.

So the asymmetric benefit is real but narrow. It matters once the signer and the verifiers run under **different OS identities**, and when verify-only material is more widely distributed than signing material. Before that separation exists the benefit is **reduced, not zero**. Copies on the verifier side (backups, settings dumps, replicas) would hold only public keys, so leaking them would be harmless. But in-process hostile code and the decision path stay exposed, and the dependency cost is paid in full.

## 3. Options compared
| | A. Per-scanner HMAC, restricted custody | B. Ed25519 signatures |
|---|---|---|
| Who can forge | Controller and every verifier holding the key | Only the private-key holder (controller) |
| Verifier key leak | Equals signing compromise | Not a signing compromise |
| Compromised signer | Not protected | Not protected |
| Dependency | Standard library only (`hmac`, `hashlib`) | Python's standard library has no public-key signature API, so a third-party library is needed (section 7) |
| Fits today's code | The envelope is already HMAC; the change is a keyring and key IDs | New sign/verify functions; envelope signature field semantics change |
| Rotation cost | New shared secret to the controller and all verifiers | New private key on the controller; public key to the verifiers |
| Right stage | Synthetic milestone while the signer and verifier share a trust host | Production, once the controller runs under its own OS identity or host |

## 4. Common design (applies to both options)
**4.1 Keyring, not a bare map.**
- `SCAN_RESULT_KEYS` becomes a read-only keyring of entries `{scanner_id, key_id, alg, status, environment, material}`.
- `alg` is one of `hmac-sha256` or `ed25519`. `status` is one of `active`, `verify_only` or `revoked`. Each entry also has a `not_after` (UTC); a key past `not_after` refuses for both signing and verifying.
- The verifier also checks that the entry's `scanner_id` equals the scanner ID the broker supplies from its own state, never the one in the envelope.
- The verifier looks up `(scanner_id, key_id)`. The **algorithm comes from the keyring entry, never from the envelope**, so there is no algorithm-confusion path.
- An empty keyring keeps today's behaviour: every upload stays quarantined.

**4.2 Envelope v3.**
- New fields: `key_id` and `environment`. Both sit **inside the signed payload**. `environment` is also a domain separator alongside `schema`.
- The verifier supplies the expected `environment` from server configuration. A v2 envelope is refused, as v1 is today.
- `key_id` has 128 bits:
  - It is `sha256("sebaverse.scan-result.key-id.v1:" ‖ alg ‖ ":" ‖ material)`, truncated. `material` is the HMAC key or the raw Ed25519 public key. The `alg` label keeps fingerprints of the two algorithms apart.
  - For HMAC the fingerprint is a public commitment to the secret. That is safe only because keys must come from a CSPRNG at 32 bytes or more; the loader cannot check entropy. R1 must generate keys with a CSPRNG and never derive them from passwords.

**4.3 Signer/verifier separation.**
- The controller receives a *signing* key object for one `(scanner_id, key_id)`.
- The broker and the bridge receive only the *verify* keyring.
- In option A both hold the same bytes, so the separation is custody only. It must be described exactly that way.
- `scan_key` (the launcher scan envelope) and the result key stay distinct roles: equal keys are already refused, and that refusal stays. The dispatch provisioner's per-dispatch `job_key`/`scan_key` are unchanged. The result key is long-lived and is **never** issued per dispatch or to scanner or parser processes (ADR-014).

**4.4 Loading and permissions.**
- Keys load once at process start from a file named by a setting. The proposed name is `SEBAVERSE_SCAN_RESULT_KEYRING`, holding a path only. Key bytes never go in an environment variable (visible in `/proc`, crash reports and CI logs), in `settings.py`, the database or the repository.
- The loader refuses, with a fixed reason code and no content, unless all of the following hold:
  - the path is absolute and outside the repository and the upload/storage roots;
  - it is opened with `O_NOFOLLOW`, and every following check uses `fstat` on the opened descriptor: it is a regular file, its owner equals the process euid, and its mode has no group or other bits (`0400`/`0600`);
  - `O_NOFOLLOW` covers only the last path component, so every parent directory up to the root must be owned by root or the service user and must not be group- or other-writable;
  - the size is bounded;
  - the JSON is strict: duplicate keys refused, exact fields, base64 material of exact length (HMAC 32–64 bytes; Ed25519 32 bytes);
  - each `key_id` is unique and equals the recomputed fingerprint;
  - `environment` equals the configured environment.
- On any refusal the keyring is empty, so the system fails closed, and the operational log carries only the reason code.
- No runtime reload: rotation needs a restart, or a later reviewed atomic reload.
- The loader keeps no references to key bytes outside the `MappingProxyType`. Python cannot guarantee erasure of transient copies (file buffer, JSON strings, base64 decode), and no such claim is made. No logging, repr or exception text includes material.

**4.5 Environment separation.**
- Each environment has its own keys: synthetic/test, any future staging, and production.
- `SEBAVERSE_ENV` accepts only `local` or `production` (`backend/config/environment.py:17-19`), so a staging deployment would currently run as `production`. The keyring therefore uses its own exact-match key-environment identifier, for example `synthetic`, `staging-<name>` or `production`, set separately from `SEBAVERSE_ENV`. Defining staging values belongs to R1. They are never shared or copied between environments.
- Tests create keys in-process per run and never persist them. No key is committed, matching today's fixtures.
- The verifier refuses any entry or envelope whose `environment` differs from the configured key-environment identifier. `production` key entries are accepted only when `SEBAVERSE_ENV=production`, and `local` refuses them.
- The envelope's `environment` field stops cross-environment replay even if keys were mistakenly shared.

**4.6 Rotation and revocation.**
- Envelopes live at most 120 s, so rotation needs only a short overlap. Order matters:
  1. load the new key on every verifier as `verify_only`;
  2. make it `active` on the signer. The controller signs only with an `active` entry and refuses any other;
  3. move the old key to `verify_only` and keep it for at least `MAX_TTL_SECONDS` plus clock skew **after the last signature made with it**;
  4. remove it.
- Reversing steps 1 and 2 fails closed, but it causes an outage.
- On suspected compromise the key is removed or marked `revoked` at once. In-flight results then fail, and the existing rule applies: retry needs a new dispatch and scan (ADR-014).
- Revocation never reactivates an old claim.

**4.7 Replay protection.**
- Keep the existing controls:
  - binding to broker-owned dispatch, source, byte count, scanner and registry digests;
  - the 120 s expiry window;
  - the per-dispatch durable scanner claim.
- Close one gap: the bridge's `_used_invocations` set is in memory only (`authority_bridge.py:180`).
- Make consumption of `invocation_id` durable, keeping today's ordering: the invocation is spent **before** the gate is called (`authority_bridge.py:411-415`).
  - The row (unique on `invocation_id`, carrying `expires_at`) commits in **its own transaction before** the gate call.
  - A duplicate, or an ambiguous commit, is a refusal.
  - A later gate rollback never makes the result reusable.
  - Rows may be pruned only after `expires_at` plus clock skew.
- The bridge's `_registrations` (L178, L346) is also in memory, so after a restart `record_clean_scan` refuses an unknown dispatch until it is registered again.
  - Whether the gate's one-use registration refuses re-registering the same dispatch after a restart was **not verified here**.
  - The durable row closes the replay path whatever that answer is.
- Before qualification the PostgreSQL concurrency behaviour of that row needs CI evidence. Until then it stays a synthetic-scope control.

**4.8 Fail-closed behaviour.**
- Each of the following leaves the upload `quarantined`, with existing codes, and never falls back to another key or algorithm:
  - missing file, bad permissions or malformed keyring;
  - unknown `key_id`, a `revoked` key, a key past `not_after`, or signing with a non-`active` key;
  - environment mismatch, algorithm mismatch, signature mismatch or binding mismatch;
  - expiry;
  - a reused invocation.

## 5. Mapping to the existing components
| Component | Change (software only) |
|---|---|
| `scan_result_envelope.py` | v3 schema with `key_id` and `environment`. `sign_scan_result(payload, signing_key)` and `verify_scan_result(envelope, keyring_entry, expected, now)`, with dispatch on `alg` from the entry. Only HMAC is implemented now; `ed25519` is refused as `invalid_key` until the dependency is approved. |
| `scanner_controller.attest_scan_run` | `result_key` becomes a signing-key object `(scanner_id, key_id, alg, bytes)`; the existing distinct-from-`scan_key` check stays. Still no production caller. |
| `service.verified_scan_result` / `_process` | Look up the keyring by `(scanner_id, envelope key_id)`, supply the expected `environment` and keep all broker-owned bindings. |
| `authority_bridge.record_clean_scan` | Same lookup, plus durable invocation consumption (4.7). |
| New `backend/modules/ingestion/keyring.py` | Strict loader (4.4). Default-disabled: with no setting, the keyring is empty. |
| New migration | Durable invocation table (4.7). It must be reversible. |
| `backend/config/environment.py` | An optional keyring path read, validated as a path only. |
| Tests | Keys created in-process per test. Refusal cases for every item in 4.4 and 4.8. Mutation checks that removing a refusal fails a test. |

## 6. Recommendation for the synthetic milestone
**Option A: per-scanner HMAC behind the keyring, envelope v3 and the strict loader, built with a pluggable `alg`.**
- **Why A now:**
  - The signer and the verifiers still share one trust host, and in tests one process (section 2.4). Ed25519 would add a native dependency, OpenSSL notices and patch duties without removing any forging path that exists today.
  - Option A closes the gaps that do exist: no key source, no key IDs, no rotation or revocation, no environment separation, and in-memory replay state.
- **Production migration path:**
  1. Move the controller to its own OS identity or host. This is runtime work and is held.
  2. Approve the crypto dependency through the U39 rights review (section 7) and the native pre-use process.
  3. Add `ed25519` entries to the keyring. The controller keeps the private key; the broker and bridge get public keys only.
  4. Run both algorithms in an overlap window, then revoke the HMAC entries. The envelope contract (`key_id`, `environment`, `alg` from the keyring) does not change again.

## 7. Crypto dependency review (no install)
This is read-only research by an AI research agent on 7 December 2026, from primary sources (PyPI JSON, project repositories and documentation, Python documentation). Nothing was installed or run. The cited notes are in [`scan-result-key-custody-crypto-rights-2026-12-07.md`](scan-result-key-custody-crypto-rights-2026-12-07.md). Version facts are as those sources reported them on that date; they are not independently re-verified here.

| | Python standard library | `cryptography` (pyca) | `PyNaCl` |
|---|---|---|---|
| Public-key signatures | None: `hashlib`/`hmac` are symmetric, and `ssl` uses keys only for TLS | Ed25519 sign/verify, raw 32-byte keys | Ed25519 via libsodium |
| Licence | PSF | `Apache-2.0 OR BSD-3-Clause` | Apache-2.0 |
| Bundled native code | — | Statically linked OpenSSL (Apache-2.0) and Rust crates (some licences UNVERIFIED) | libsodium 1.0.20 (ISC) |
| Notice duty when redistributed in an image | — | Wheel metadata lists only pyca's licence files. OpenSSL and crate notices must be assembled by us; whether the wheel ships them is UNVERIFIED | libsodium licence shipped in the wheel metadata |
| Wheels | — | cp311-abi3, which covers this project's runtimes: backend `>=3.12,<3.13` (`backend/pyproject.toml:5`) and the python3.13 worker images. manylinux and musllinux_1_2, x86-64/aarch64 | abi3, manylinux and musllinux_1_2 |
| Maintenance | — | Frequent releases; three "vulnerable OpenSSL in wheels" advisories (2024-09, 2025-02, 2026-06); none seen for Ed25519 | Slow cadence (a 3.5-year gap before 1.6.0) |
| Commercial use | yes | yes (permissive), with notice duties | yes (permissive), with notice duties |

**Assessment:**
- Both libraries are commercially usable under U39 (open source, no fees) once their notices are assembled.
- Before any adoption, three items stay open:
  - the remaining Rust crate licences;
  - the transitive `cffi`/`pycparser` terms;
  - whether `cryptography` wheels ship the OpenSSL licence text.
- **Maintenance cost:**
  - `cryptography` delivers OpenSSL fixes through its own releases, so it needs prompt rebuilds and SBOM generation from the installed wheel.
  - `PyNaCl` has a smaller surface but slower fixes.
- **Shell-out to the `openssl` command line is rejected:** it depends on whatever OpenSSL the image has, keys pass through files or arguments, and errors must be parsed from output.
- **Choice of library:**
  - No choice is needed for S1, which uses the standard library only.
  - For R1, `cryptography` is the default candidate: it is actively maintained. Inference, not sourced: the existing image/KEV pre-use process can carry its OpenSSL patch cadence.
  - This choice must still pass the existing native/dependency pre-use process, which includes notices, SBOM and pinned hashes.
  - It is a recommendation, not an adoption.

## 8. Retention blocker reconciliation (RISK-F3-005)
This section was checked against the founder's records. It preserves them and changes none.

**Decided by the founder (U25, AUTH-015, 21 November 2026):**
- "Use the narrow loss-of-consent scope (recommended)" (`sources/consent-cleanup-policy-instruction.md:5`), with the cohort at `:9`:
  - a qualifying withdrawal that leaves no qualifying tutoring consent selects that learner's older uploads for that purpose;
  - if another guardian still consents, only the withdrawing guardian's older uploads are selected;
  - duplicate, ineffective or unrelated-purpose withdrawals schedule nothing;
  - newer and post-regrant objects survive, and a regrant does not revive old objects.
- "Remove originals and derived files (recommended)" (`:7`). Quota charges are released only after verified deletion (`:11`).
- **Not selected:** derived-only retention, blanket cleanup and any retained-original purpose (`:11`).
- **Not approved:** a retention timetable or "minimum audit-field policy", real data, native execution, deployment and gate changes (`:13`; `development/APPROVALS.md:80`).

**Implemented and evidenced (synthetic only):**
- intent capture and the bounded consumer, with confirmed purge and settle-once quota (`dev-010-cleanup-consumer.md`);
- opt-in writer recovery, off by default (`dev-010-writer-recovery.md`);
- a manual cleanup command, disabled by default (`dev-010-cleanup-runner.md`);
- actual PostgreSQL runs in skeleton CI:
  - legacy store, 49 cases (run 47151390086, `cleanup-command-postgres-2026-12-03.md`);
  - protected store (`protected-cleanup-2026-12-03.md`).

None of this qualifies a scheduler, process supervision, production storage, backup or host erasure, or real data. This matches the founder's decisions: no contradiction was found.

**The exact remaining founder-policy gap:**
- *What survives a purge:* the fields, access and lifetime of the minimal records kept after a consent-driven purge. These are the cleanup intent, the upload tombstone and the deletion/consent receipt.
- *Backups:* the backup-expiry schedule and replay of deletions after a restore (`docs/06-safety-privacy-security.md:37`).
- *Where it is tracked:* U25 and AUTH-015 exclude both. The register tracks them as open decision **D015** (retention windows, G3/G5; "no legal time invented", `registers/decisions-risks-unknowns.md:21`). The "evidence and retention" acceptance case cannot pass without approved receipt fields.
- *Timing:* this gap blocks real-data release and F3 closure. It does not block further synthetic engineering under AUTH-015.

**Not policy gaps:**
- *Engineering under existing authority:* restart and crash discovery without a scheduler; derived stores added later (indexes, caches); the F3 phase-check runs recorded `not_run`.
- *Needs other authorization:* scheduler or daemon installation, production storage pairing, backup erasure certification, real data.

**Record corrections:**
- `CURRENT-STATE.md` (7 Dec, AUTH-046 assessment) said "RISK-F3-005 cleanup code waits on the founder's retained-record policy". That was imprecise: the cleanup code exists and passed synthetic PostgreSQL runs. Only the retained-record and backup policy, and runtime qualification, are pending. It is corrected in the same commit as this proposal.
- `consent-cleanup-acceptance.md:10` still lists the cohort and file choices as open questions. They were resolved by U25/AUTH-015, as `consent-cleanup-founder-choice.md:31` records. A dated correction note is appended there; the original text is kept.

## 9. Decision requested
**One decision: authorize software change S1.**
- **What S1 is:** keyring module, strict loader, envelope v3 (`key_id`, `environment`), signing-key objects in the controller, keyring lookup in the broker and bridge, and durable invocation consumption.
- **Keys:** test keys only, created in-process. HMAC only; `ed25519` reserved and refused.
- **Process:** independent review, local tests, and the ordinary foundation, dependency and skeleton CI the push triggers. S1 adds one reversible migration (the durable invocation table). That CI supplies PostgreSQL concurrency evidence only if the skeleton probe actually runs a concurrent duplicate-invocation case; otherwise S1 records it as not run.

**Separate, and not requested now, R1 (real-key authorization):**
- generating and provisioning any real staging or production result key;
- naming the host and OS identity that holds it;
- choosing the custody (file under 4.4 or a managed secret store);
- adopting a crypto dependency for Ed25519.

S1 does not depend on R1. R1 should wait until the controller has its own OS identity, which is a runtime question that is still held.

## 10. Independent review
**Reviewer:** an independent AI agent (Claude Opus 5.5), read-only, 7 December 2026, at `d1fa5c5c`. This is not a human review.

**Verdict:** ACCEPT WITH CORRECTIONS. The reviewer found:
- the citations accurate;
- the ADR-014 role split preserved;
- nothing beyond AUTH-047;
- the U25/AUTH-015 quotes correct;
- the section 8 reconciliation accurate.

**Findings and how they were applied:**
1. **BLOCKING:** the durable invocation row was written "in the same transaction as the gate", which would undo spend-before-gate. Fixed in 4.7: the row commits in its own transaction before the gate; duplicate or ambiguous commits refuse; pruning only after expiry plus skew; restart behaviour of `_registrations` stated.
2. **MINOR:** "expired" had no field to make it true, and the rotation order was unsafe. Added `not_after`; rotation now loads verifiers first and keeps the old key for TTL plus skew after its last signature; the signer uses only `active` keys.
3. **MINOR:** `SEBAVERSE_ENV` cannot separate staging from production. A separate exact-match key-environment identifier is added; staging values belong to R1.
4. **MINOR:** the envelope now states that `key_id` and `environment` are signed. The entry's `scanner_id` must match the broker's. `alg` is in the fingerprint label. The CSPRNG requirement is stated.
5. **MINOR:** checks use `fstat` on the descriptor and cover parent directories. The overclaim about erasing bytes is reworded.
6. **MINOR:** the benefit before OS separation is "reduced, not zero".
7. **MINOR:** "today's holders" corrected: no key is provisioned.
8. **MINOR:** the wheel row names this project's runtimes; the OpenSSL-cadence claim is marked as an inference.
9. **MINOR:** the ADR-014 citation is now `:34`.
10. **MINOR:** the consent-cleanup correction note now also names backup expiry and restore replay.
11. **NOTE:** no change needed.
12. **NOTE:** S1 states that its migration is reversible and when PostgreSQL concurrency evidence counts as not run.

**Re-check of the corrections (same AI reviewer, read-only, against the uncommitted diff):** VERIFIED WITH NOTES. Finding 1 is confirmed correct, and findings 2–10 and 12 introduced no errors. This is not a fresh independent review. Two minor notes, both applied:
1. The 4.5 production bullet contradicted the separate key-environment identifier. It now refuses on any mismatch with the configured identifier, and `production` entries need `SEBAVERSE_ENV=production`.
2. This header wording.
