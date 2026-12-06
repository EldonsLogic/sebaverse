# DEV-010 — Parser P1 result and P2 proposal (6 December 2026)

P1 was authorized by the founder (chat, 6 December 2026) for four things only, capped at one engineering hour: one Debian stable `main` amd64 suite with its codename and signed-metadata provenance; the Python/glibc/libgcc closure from verified metadata; the held PyPDFium2 wheel's metadata and ELF/GLIBC requirements strictly as data; then stop and report against the [proposal](pdf-worker-glibc-base-proposal-2026-12-06.md). Two disjoint agents did the reads, a separate independent reviewer recomputed everything offline from the saved receipts (**ACCEPT WITH CORRECTIONS**, all applied). Reports: [Debian closure](parser-p1-debian-closure-2026-12-06.md) (+json) and [wheel](parser-p1-wheel-glibc-2026-12-06.md) (+json). Nothing was installed, loaded or executed; no `.deb` or image downloaded; no pin, threshold or approved-assets change; no CI.

## P1 go/no-go against the proposal's criteria
| Criterion | Result | Basis |
|---|---|---|
| Signed index, verifiable signature | **Pass** | Debian 13.8 "trixie" Release dated 21 Nov 2026; gpgv GOODSIG/VALIDSIG for three archive/release keys; Packages.xz hashes match the signed Release. Reviewer reproduced with a fresh keyring. Trust root is Debian hosts over TLS only (no out-of-band check; the second source is the same family). |
| Closure ≤ 40 packages, all `main` | **Pass** | V1 10 packages (9.37 MB); **V2 25 packages (14.5 MB)**; all `main`, none Essential, 0 unsatisfied. V2 is the honest minimum (wheel Python layer imports `ctypes` and others; plain-text scan, not run). Reviewer recomputed both. |
| OpenSSL present with a fixed version | **OPEN** | `libssl3t64` and `openssl-provider-legacy` 3.5.9-1~deb13u1 in both variants; `trixie-security` has 3.5.10-1~deb13u1. CVE-level fixed status unverified (tracker JSON is 97.6 MB, over the 50 MB cap, not read). Also `libzstd1` has a security-suite update. |
| Needs network at install | Undetermined | Not in the index; P2 installs from host-verified files only. |
| Maintainer scripts | **Unknown** | Not in the index; read only from the `.deb` control members (needs a download). |
| Wheel glibc not above base | **Pass (numeric)** | Max `GLIBC_2.16` (`aligned_alloc`) ≤ 2.17 tag floor ≤ base `libc6` 2.41; `GCC_3.0` only; no libstdc++/GLIBCXX; needed libs match the recorded list. Runtime loadability untested. `syscall@GLIBC_2.2.5` is imported, so isolation must rely on seccomp/namespaces, not import-table reasoning. |
| Wheel metadata vs "CPython 3.12" | Needs founder notice | Requires-Python `>=3.6`, `py3-none`: allows 3.11, 3.12, 3.13 equally. Debian trixie's Python is **3.13** (3.13.5-2+deb13u5). Nothing was changed in `direct-candidate.json`. |

**Verdict: COUNT/SIGNATURE GO; the OpenSSL-fixed criterion and maintainer scripts remain open. No stop condition is hit. This is not a qualification of any component.**

## Unresolved evidence (carried forward)
1. No `.deb` payload checked: maintainer scripts, file lists, setuid bits, embedded ELF files and licenses unread.
2. CVE status of OpenSSL 3.5.x, glibc 2.41, Python 3.13.5, expat 2.9.0, zlib 1.3.1, zstd (P2 scan plus advisory dispositions).
3. Which package provides `_ctypes`/`_hashlib`/`uuid` is inferred from `Depends` only.
4. The `debian:trixie-slim` parent digest (B1a) is unresolved: registry metadata was not authorized. The parent already contains its own libc6, libgcc-s1, zlib1g and libzstd1.
5. "stable" moves at the next point release; this record is bound to the Release dated 21 Nov 2026 and security metadata dated 6 Dec 2026.
6. Python 3.13 compatibility of repo worker code (`modules.ingestion.contracts`, `digital_pdf.py`) and of the wheel's Python layer is untested.

## Shortest path to the first functional ingestion milestone
Milestone **M1 = a synthetic end-to-end run in CI**: authored PDF → quarantine → the real ClamAV image (A2) with authored signatures yields a typed clean verdict → the broker gate → the real parser image runs pypdfium2 on the authored PDF under restricted flags → validated `needs_review` manifest. It uses no official definitions and no real upload, and F3 stays held. Already built: broker, fences, bridge, typed verdict and registry (PRs 36–39), the scanner image and fail-closed mapper (A2/A3), the parser core and transport. Missing, in order:
| # | Step | Needs |
|---|---|---|
| 1 | P2-1: fetch the 25 exact `.deb` files as data and statically inspect scripts/file lists | **Authorization requested below** |
| 2 | P2-2: build the parser image from the chosen route, static OCI inspection, Syft/Grype/KEV scan, one CI attempt | Separate authorization after step 1 data is reviewed (B1a or B1b, Python 3.13 notice, parent digest read for B1a) |
| 3 | Software: production scan-verdict controller built from the A3 mapper and `ScanVerdict.from_run`, with tests | No authorization (software only); I did not start it because the instruction was no speculative APIs |
| 4 | P3: run pypdfium2 on authored synthetic PDFs in the P2 image under A3-style flags with output and egress bounds | Authorization |
| 5 | Composed E2E synthetic CI run (steps 2–4 together, gate in the loop) | Authorization |
Realistically 2 authorizations (P2-2, then P3+E2E combined if the founder allows one bounded run) after step 1.

## Concrete P2 proposal
**P2-1 (ask now, about 1 hour, data only):** download exactly 25 `.deb` files: the V2 closure at release versions except `libssl3t64`, `openssl-provider-legacy` (3.5.10-1~deb13u1) and `libzstd1` (1.5.7+dfsg-1+deb13u1), taken from the `trixie-security` index. Names, versions, Filenames, sizes and SHA-256 are in `parser-p1-debian-closure-2026-12-06.json` (`closures.V2` and `security_overlay`). Verify each SHA-256 against the signed indexes on the host; parse each archive with Python's `-I` data parsers (no `dpkg`, no `ar`-then-run, nothing executed); record control files, `preinst`/`postinst`/`prerm`/`postrm` text and the commands they invoke (in particular whether any script runs the installed Python), triggers, `md5sums`, setuid/setgid bits, all ELF files and copyright files. Stop and report scripts, notices and whether B1a is feasible without running candidate code. Not authorized: install, dpkg, image build, registry access, CI, spending.
**P2-2 (separate approval after P2-1):** a single CI attempt on a new, previously absent reserved ref (name chosen then): route **B1a** (digest-pinned `debian:trixie-slim` parent, host-verified `.deb` files installed offline with `--network none`) if P2-1 shows scripts are benign, or **B1b** (data extraction into `FROM scratch` with builder-authored status file and the three negative-fixture checks from the proposal) if not. Independent preparation review before the push; independent post-run review; acceptance criteria and stop conditions as in the proposal; claim limited to "zero High/Critical/Unknown/KEV vulnerability-match candidate image". Founder decisions bundled there: B1a vs B1b with the script facts in hand, and notice that the target Python wording becomes 3.13.

## Remaining scanner-definition decision
Real uploads need real definitions. Rights to the official ClamAV signature databases are still UNCLEAR from primary sources (no licence text found; see `scanner-a3-definitions-terms-2026-12-05.md`) and they were never downloaded. M1 does not need them. Founder decision needed before any real scan: who obtains written terms from the ClamAV/Cisco side (or chooses an alternative definitions source), and whether real uploads wait for that. I cannot resolve this by inference.

## Held, unchanged
Scanner qualification, official definitions, real uploads, F3, isolation qualification, R039 real Arabic/bilingual fidelity, OCR/layout/math/table/diagram. All consumed refs and held PRs preserved.
