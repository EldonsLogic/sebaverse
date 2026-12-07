# Official ClamAV definitions: rights and provenance assessment (AUTH-053, 7 December 2026)

**Records only. Not legal advice and not legal clearance.** Nothing was downloaded from, or requested of, the definitions
distribution hosts, and no enquiry was sent to Cisco or ClamAV. No scanner ran and no keys, registry entries or approved
assets changed. This note supersedes the research note `../scanner-a3-definitions-terms-2026-12-05.md`, which is kept
unchanged. That note's quotes came through a summarising fetch tool; every citation below was re-read from raw text.

Labels:
- **[D] documented:** stated in the cited primary source.
- **[S] secondary:** a distributor record, not the rights holder.
- **[I] interpretation:** our reading, not a grant.
- **[U] unresolved:** not found, or not settleable under this authorization.

## 1. Sources (all accessed 2026-12-07)
Raw files were fetched into a scratch directory and are not committed; their hashes are below so they can be re-fetched and
compared.

| Ref | Source and pin | Locator | sha256 of raw file |
|---|---|---|---|
| C1 | `Cisco-Talos/clamav` tag `clamav-1.4.7` (tag object `c50a071a…`, commit `664452aed0a0e53f1c5cd9cdda0f4f4b5714c292`) `README.md` | Licensing section | `95067268…04c6` |
| C2 | same commit, `COPYING.txt` | whole file (GPLv2 text) | `0c4fd2fa…f584` |
| C3 | same commit, `COPYING/` directory listing (GitHub contents API) | 12 files: LGPL, YARA, bzip2, curl, file, getopt, llvm, lzma, pcre, regex, unrar, zlib | `53bcd4cf…8ad1` |
| C4 | same commit, `libclamav/cvd.c` | `cli_cvdverify` l.530–580; `cli_cvdload` l.615–712 | `440536f5…7f7e` |
| C5 | same commit, `libclamav/dsig.c` | `CLI_NSTR`/`CLI_ESTR` l.57–59; `cli_versig` l.277–318; `cli_versig2` l.332+ | `69a80677…744c` |
| C6 | same commit, `libclamav/readdb.c` | `INFO_NSTR`/`INFO_ESTR` l.2560–2561; `cli_loadinfo` DSIG l.2584–2590, l.2668–2671; container dispatch l.4735–4746 | `510b44cc…03f1` |
| D1 | `Cisco-Talos/clamav-documentation` commit `cf1523c08bfc85e9e5b1d06d3ad67bb649df1c89` (2026-11-18), `src/Introduction.md` | "License" l.84–86 | `e92196b9…4bd3` |
| D2 | same, `src/faq/faq-freshclam.md` | "HTTP Error Codes" l.118–126; outdated-engine rule l.100–104 | `f8e32626…1f52` |
| D3 | same, `src/faq/faq-eol.md` | LTS policy l.9–23; definitions l.41–47; Version Support Matrix l.81–96 | `ddf678b7…53aa` |
| D4 | same, `src/faq/faq-cvd.md` | update cadence l.15; load/FP testing l.19–23 | `70fbc44a…e419` |
| D5 | same, `src/appendix/CvdPrivateMirror.md` | purpose l.3–5; cvdupdate l.14–49; client config l.51–73 | `d00dda45…f7e3` |
| D6 | same, `src/manual/Installing/Packages.md` | RAR/UnRAR licence note l.56–58 | `72238696…26e9` |
| D7 | whole documentation tree at that commit (codeload tarball), searched for licence/terms/copyright/redistribution/commercial | n/a | `5f9ad310…8742` |
| U1 | `Cisco-Talos/cvdupdate` commit `f195a44d8298b19c6469ec10ed14e21ffbce1bba`, `LICENSE` and `README.md` | Apache-2.0; DNS check l.132 | `58d1e17f…d8bd` / `36df2871…0b52` |
| W1 | `https://www.clamav.net/downloads` and `/about`, read in a browser (scripted fetch gets HTTP 403) | footer; "Virus Database" section | page text, not hashed |
| A1 | Alpine `aports` branch `3.24-stable`, `community/clamav/APKBUILD` (raw GitLab) | `pkgver=1.4.7`, `license=` l.14, subpackages l.42–46, cmake options l.178–187, `libunrar()` l.199–204 | `01aa36a3…0fb2` |
| A2 | `infra/local/scanner-alpine/manifest.json` (committed recipe; licence fields copied from the signed Alpine index) | `packages[].license` | in repo |

## 2. Scanner code licensing (the engine and bundled libraries)
- **[D]** ClamAV is licensed under GPLv2 (C1; D1 l.86). `COPYING.txt` is the GPLv2 text (C2).
- **[D]** Third-party components have their own licences in `COPYING/` (C3). Upstream says UnRAR "is open-source but not
  entirely free" and is packaged separately (D6 l.58).
- **[S]** Alpine 1.4.7 is `GPL-2.0-only` (A1 l.14). Alpine builds unrar as a separate `clamav-libunrar` subpackage (A1 l.46,
  l.199–204) and uses the system `libmspack` (`ENABLE_EXTERNAL_MSPACK=ON`, l.183). Our 24 APKs (A2) do not include
  `clamav-libunrar`, and no `unrar` string appears in the S2 inspection or embedded-component records.
  - **[I]** So the executed image carries no UnRAR code, and it cannot scan inside RAR archives. Archives are rejected
    before scanning anyway (`docs/04-curriculum-and-rag.md` l.16).
- **[S]** The other packages, by their Alpine licence fields (A2):
  - GPL-2.0-only: `busybox`, `busybox-binsh`, `ssl_client`;
  - LGPL-2.1-only: `libmspack`;
  - GPL or LGPL dual or alternative licences: `libgcc`, `libidn2`, `libunistring`, `xz-libs`, `zstd-libs`;
  - MIT, BSD, Apache-2.0, zlib, curl or bzip2: the rest.
- **[I]** Running the engine inside our own backend is not distribution, so GPL source-offer duties would not be
  triggered.
  - They would be triggered if the image were shared outside the organization, for example published to a public registry
    or handed to a customer.
  - Notice assembly for the 24 packages is **not done**. It remains an open qualification row (§7, row 4).

## 3. Signature-database licensing and notices
- **[D] What exists.** The GPLv2 statements cover "ClamAV", the engine (C1, D1). A search of the whole documentation tree
  (D7) found licence text only for the engine and for the FAQ document itself, which is stated to be distributed under GPLv2 (`src/faq/faq.md` l.27).
- **[D] Website licence.** `clamav.net` licenses "all content on this website, unless otherwise noted" under CC BY-ND (W1
  footer). **[I]** That covers website content. It does not evidently cover database files served from a separate CDN,
  and it would not permit modified copies in any case.
- **[U] Not found anywhere read:** a licence, notice, attribution requirement or commercial-use statement for the official
  `main`, `daily` or `bytecode` databases. The 5 December note reached the same result.
  - Any licence text carried **inside** the CVD containers cannot be inspected under this authorization, because no
    database may be downloaded.
  - What would settle it: either (a) a written statement from the ClamAV/Cisco Talos team, which needs a founder-approved
    enquiry, or (b) inspecting the container contents (for example `COPYING` or notice members) after an authorized
    download.
- **[I]** Absence of terms is not a grant. The GPLv2 licence of the engine does **not** by itself grant rights in the
  signature data. Free availability and the documented private-mirror support (§5) show the vendor expects wide use, but
  they are not an express licence.

## 4. Download service: terms, authentication and rate limits
- **[D] Supported methods.** Only FreshClam and cvdupdate are supported for downloading database updates. All other
  methods "may be rate limited, or blocked at our discretion". Scripted command-line downloads with tools such as Wget or
  Curl are explicitly denied (D2 l.124).
- **[D] Rate limits.** HTTP 429 means rate limited (D2 l.126). Users on shared hosting providers such as AWS, Google Cloud,
  Oracle or Azure "will most likely be rate limited" (D2 l.126). HTTP 403, 503 or 1020 means an explicit block, an
  end-of-life version, or an incorrect download method (D2 l.120).
- **[D] Outdated engines.** If an engine's functionality level is more than 3 behind what the databases require, FreshClam
  refuses to check for updates more than 6 times a day (D2 l.102–104).
- **[D] End of life.** After EOL, all patch versions of a release "may be blocked from downloading official signature
  content" (D3 l.43). For **1.4 LTS** (our candidate, 1.4.7), the matrix (D3 l.86) gives:
  - database downloads allowed until 2028-08-15;
  - signature load testing until 2027-08-15;
  - false-positive testing only until 2025-10-07, when 1.5 was published.

  Upstream tests new databases for false positives only on the latest stable release (D4 l.23).
  - **[I]** On 1.4.7, false-positive behaviour of new signatures is not vendor-tested. This bears on accuracy
    qualification, not on rights.
- **[D] No authentication.** No account, API key or token is documented for database downloads. Access is anonymous and
  controlled by method, version and rate.
- **[I] Project fit.** GitHub-hosted runners use shared cloud IPs and are likely to be rate limited (D2 l.126). Any future
  acquisition step should use FreshClam or cvdupdate exactly once per authorized run, and never curl or wget.

## 5. Internal commercial SaaS use versus redistribution or mirroring
- **[D] Mirroring.** Private local mirrors are documented and supported, so that many clients on your network do not each
  download from upstream (D5 l.3–5). Upstream says to run cvdupdate at least once a day (D5 l.38), and not to use
  cvdupdate unless you need a mirror (D5 l.26).
- **[D] cvdupdate licence.** cvdupdate is Apache-2.0 (U1 LICENSE).
- **[U] Not documented:**
  - commercial SaaS use of the databases;
  - redistribution to third parties;
  - public mirrors;
  - embedding databases in container images distributed to others.
- **[I] Interpretation:**
  - Scanning our own customers' uploads inside our own backend, with databases fetched by FreshClam and kept on private
    storage, is the use most consistent with the documented private-mirror model. It is still **not** an express
    commercial-use grant.
  - **The repository is public.** Committing a CVD, CLD or CDIFF, uploading one as a CI artifact, or pushing an image that
    contains one to a public registry would be **redistribution**, which no source permits. Any future run must keep
    definitions out of commits, artifacts and public images. Store only hashes, versions and verification results.

## 6. Update provenance, integrity verification and freshness (1.4.7 source, read but not executed)
- **[D] `.cvd` containers** (C4 l.530–580, C5 l.277–318):
  - The header carries an MD5 of the `.tar.gz` body and an RSA signature over that MD5.
  - The RSA public key (`CLI_NSTR`/`CLI_ESTR`) is compiled into libclamav (C5 l.57–59).
  - **[I]** The integrity chain therefore rests on MD5 plus a built-in key. We cannot rotate or pin that trust root
    ourselves.
- **[D] `.cld` containers** (updated by CDIFF):
  - `cli_cvdload` passes `dbtype` as the `skipsig` argument, so the header RSA check is **skipped** for `.cld`
    (C4 l.631; C6 l.4742).
  - The embedded `.info` member must carry a `DSIG:` line, verified by `cli_versig2` over SHA-256 with a separate built-in
    key (`INFO_NSTR`/`INFO_ESTR`). A missing signature fails as malformed (C6 l.2584–2590, l.2668–2671).
  - **[I]** For `.cld`, integrity therefore rests on the signed `.info` member and its per-file hashes. This was read, not
    tested.
- **[D] `.cud` containers** load with `CL_DB_UNSIGNED` (C4 l.689, l.708). **[I]** A qualified bundle must refuse `.cud`.
- **[D] Freshness.** For `daily.*`:
  - the engine only **warns** when the database is older than 7 days;
  - it only warns when the timestamp is more than 1 hour in the future;
  - it warns when the engine's functionality level is below the database's (C4 l.660–683).

  The engine does not refuse. **[I]** Freshness must be enforced by us. The controller already does this: the mapper
  refuses definitions older than `MAX_DEFINITIONS_AGE_SECONDS = 24*3600`
  (`workers/parser/scan_result_mapper.py` l.65).
- **[D] Upstream cadence.** Databases are usually updated "once or twice per day" (D4 l.15). Each update is load-tested on
  the last two stable series (D4 l.19). FreshClam and cvdupdate check for updates over DNS before downloading (D5 l.69;
  U1 l.132).
  - **[I]** A 24-hour limit against a twice-daily upstream leaves little margin, so an outage fails closed quickly.
  - The limit, the refresh owner and the alerting are founder or operations decisions. They are recorded as unresolved.
- **[U]** Whether FreshClam 1.4.7 verifies CDIFF patches independently, beyond the resulting `.cld`'s signed `.info`. This
  was not traced in this unit.

## 7. Scanner qualification checklist reconciled against S2
S2 = run 47855400655 (AUTH-052). A3 = run 47572788335. "Open" means not shown by any run.

| # | Requirement (source) | S2 / A3 status |
|---|---|---|
| 1 | Exact immutable image, provenance, engine build inputs (`infra/scanner/review-plan.md` "Observed image identity", "Provenance and inventory") | **Partly.** S2 bound the executed image to the inspected, scanned archive by digest. The image is rebuilt per run, not byte-identical to A2 and not pinned before the run. Alpine package signatures were verified. Upstream engine build inputs were not reproduced. |
| 2 | Zero Critical/High/Unknown/KEV advisory gate (review-plan "Concrete security hold"; AUTH-007) | **Passed at a point in time** (Grype DB 2026-12-07T06:29Z; 3 Medium). Re-scan policy for later database changes: open. |
| 3 | Embedded-component inventory (review-plan provenance; S2 preflight) | **Open.** `embedded_inventory_inconclusive: true`. |
| 4 | Engine and library licences, notices, distribution obligations (`architecture/deployment-and-delivery.md` l.9) | **Partly.** Licence fields recorded (§2, secondary). Notice assembly not done. Distribution posture decided only by interpretation. |
| 5 | Official definitions rights (R040 blocker; this note) | **Open** (§3, §5). |
| 6 | Official definitions acquisition and promotion: FreshClam only; record origin, time, version, sha256 and verification; trust material; atomic read-only promotion; freshness limit and update owner; hold when missing, expired, corrupt or incompatible (review-plan "Definitions pending") | **Open.** S2 and A3 used authored signatures only. The hold behaviour for missing, empty or corrupt definitions was shown by A3 (`db_dir_missing`, `db_dir_empty`, `db_corrupt` → error). |
| 7 | Engine and database compatibility, support window (D3, D4) | **Partly.** 1.4 LTS downloads until 2028-08-15. False-positive testing ended 2025-10-07 (§4). |
| 8 | Isolation verified at runtime, including a denied network probe (review-plan smoke 1) | **Partly.** S2 recorded the restricted argv for all 6 launches. Runtime inspection and a denied-network probe were **not** done. `--pull=never`/`--platform` absent (§8). |
| 9 | Resource envelope for standard definitions: 3 GiB minimum, 4 GiB preferred (review-plan, Cisco guidance) | **Open.** S2 ran 512 MiB with 2 authored signatures only. |
| 10 | Official EICAR file detected by the vendor signature (review-plan smoke 3) | **Open.** A3 `hdb_runtime_eicar` used an **authored** hash rule, not the vendor signature. |
| 11 | Negatives (review-plan smoke 3) | **Partly.** A3: timeout → incomplete; over-limit → incomplete; missing, empty or corrupt definitions → error; missing input → error. S2: tampered, replayed, malformed, wrong-key and non-clean results refused, and the parser stage refused. **Open:** unavailable scanner, resource or OOM kill. |
| 12 | Clean handoff bound to object hash, image and bundle, with zero parser invocations on a negative (review-plan smoke 3) | **Passed (S2)** for authored definitions. The signed envelope binds image ID, binaries, definitions and args digest. The parser stage was released only after a clean result, and no parser ran. |
| 13 | Measurements: cold start, latency, peak memory, CPU, timeout and OOM counts, bytes (review-plan) | **Open.** Only 5–6 ms per scan wall time with authored signatures (receipts). |
| 14 | One-use claims and durable spend (RISK-F3-004) | **Partly.** Shown on real PostgreSQL within one process (S2 replay cases). **Restart durability across a real process restart: open.** |
| 15 | Result-key provisioning and custody (RISK-F3-004, R1) | **Open.** Only in-process ephemeral test keys. |
| 16 | Live release and revocation fence, complete worker isolation and teardown (RISK-F3-004) | **Partly.** Container and network teardown shown. Live fence and production worker isolation: open. |
| 17 | R040 acceptance: streaming caps, magic/MIME, malware quarantine, bounded parser fixtures (`registers/requirements.json` R040) | **Open overall.** The parser is held (R039, E1a/E1b). |
| 18 | Registry entry and `approved-assets.json` (review-plan) | **Empty, held.** No change. |

**Conclusion.** Definitions rights (rows 5–6) are **one** blocker among several. Rows 3, 8, 9, 10, 11, 13, 14, 15, 16 and 17
are also open on the evidence. Correction: the previous chat summary (7 December, after AUTH-052) and the vault decision
called definitions rights "the main remaining blocker". The evidence does not support ranking it above rows 3, 9, 14 and 15.
The correction is appended in the vault and in `WORK-LOG.md`.

## 8. `--pull=never` (and `--platform`) as a small follow-up: assessment only
- **Current behaviour.** Per the S2 receipts, the launcher's `docker run` argv has no `--pull=never` or `--platform`. The
  flags come from `DOCKER_RESTRICTIONS` (`tools/proofs/scanner_a3.py` l.77). `build_scan_command` (l.451) and the checker
  `bound_command_problems` (l.1057, canonical argv l.1069–1073) both use that one tuple, so adding flags there changes
  builder and checker together. `verify_binaries` builds its own `docker create` argv (l.832) and would need the same
  flags separately.
- **What does not move.** The registry row's `scan_args_sha256` is computed over the clamscan arguments only
  (`BOUND_CLAMSCAN_ARGV[:-1]`, probe `scan_args_digest`), so registry rows and signed-envelope bindings are unchanged.
  `tools/proofs/scanner_a3.py` is not bound in `infra/security-reviewed-findings.json`.
- **What would move.**
  - Receipts' `docker_argv`.
  - Exact-argv assertions in `tools/tests/test_scanner_a3.py` and the S2 tests.
  - The `SimulatedDocker` argv parsing in `backend/tests/ingestion/scanner_s2_probe.py`.
  - Unknown-flag handling in `derive_run_flags`, which must accept the new flags.
- **Risk today: low, defence in depth.** The image reference is a bare `sha256:` ID, which Docker cannot pull, and the
  launcher re-resolves `.Id` before every scan. This matches the S2 review.
- **Proof.** A code and unit-test change can be reviewed offline. Its effect on real Docker cannot be shown without a new
  authorized run. The consumed S2 ref must not be reused. Recommended only as part of the next authorized change to the
  launcher.

## 9. Refusal responses: keep them uniform; internal evidence proposal
- **Now.** `service.verified_scan_result` turns every `ScanResultEnvelopeError` into `None`, so callers see the same
  `invalid_argument` (`backend/modules/ingestion/service.py` l.228–233). The error already carries a content-free `code`
  from the fixed `REASON_CODES` set, which never echoes payload, key or signature (`workers/parser/scan_result_envelope.py`
  l.78–85). Keep callers on the single uniform code.
- **Proposal (not implemented; needs a decision).** Record the fixed reason code **internally only**:
  - for example as a bounded server-side audit event or counter keyed by dispatch ID, never returned to the caller;
  - with no key ID, fingerprint, payload, signature or envelope bytes;
  - with retention under the existing retention policy (D015).

  For diagnostics, the S2-style probe could call the verifier directly in its harness and store only the enum per case.
  That would isolate the 7 "outcome-only" S2 cases: wrong key, wrong environment, the three replays, wrong schema, and
  unsigned. Also add a **correctly signed** wrong-schema envelope, so the schema check is isolated. The current case reuses
  another job's payload.

## 10. Unresolved questions (for the founder)
1. Database licence and commercial SaaS use: seek written confirmation from the ClamAV/Cisco Talos team, accept the
   undocumented-terms risk, or stay on authored signatures only. Any enquiry is an external send and needs approval.
2. Whether any licence or notice is carried inside the CVDs. This can only be settled after an authorized download, with
   no redistribution.
3. A freshness limit (the controller is at 24 h now) and a refresh owner, against the "once or twice per day" upstream
   cadence and CI rate-limit exposure.
4. Engine choice: stay on 1.4 LTS (downloads until 2028, no false-positive testing since 2025-10-07) or move to 1.5.x
   (false-positive tested; a new image assessment).
5. Distribution posture: confirm the image and definitions are never published outside the organization.
