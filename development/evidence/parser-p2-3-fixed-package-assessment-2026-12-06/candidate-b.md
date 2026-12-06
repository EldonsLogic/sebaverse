# P2-3 Candidate B: Wolfi (apk) glibc base

Access date for every URL below: 2026-12-06. Read-only metadata fetches; nothing downloaded or run.
Status labels: CONFIRMED (primary page read) / UNVERIFIED / INFERENCE.

## Pick and justification
1. Pick Wolfi (rolling apk repo): it rebuilds python, glibc and gcc runtime from upstream within days. Current versions are far newer than Debian trixie.
2. Rights are clean (Apache-2.0 recipes, per-package FOSS licenses, no auth or fee). Weakness: public retention is 12 months for non-latest versions, with no permanent archive. A pin therefore needs our own mirror of the exact .apk files plus APKINDEX.
3. Ubuntu 26.04/24.04 was not assessed in depth (UNVERIFIED). It is the fallback if mirroring is rejected under the U39 no-spend and reproducibility rules.

## (1) Proposed versions (snapshot of repo recipes/SBOM on 2026-12-06; revisions move daily)
| Component | Version | Source |
|---|---|---|
| python-3.13 | 3.13.18_git20261130 (epoch 0), PSF-2.0 | https://github.com/wolfi-dev/os/blob/main/python-3.13.yaml |
| python-3.14 | 3.14.10_git20261202 (epoch 0), PSF-2.0 | https://github.com/wolfi-dev/os/blob/main/python-3.14.yaml |
| glibc | 2.44-r32, LGPL-2.1-or-later | https://images.chainguard.dev/directory/image/glibc-dynamic/sbom |
| libgcc, libstdc++ | 16.2.0-r5, GPL-3.0-or-later WITH GCC-exception-3.1 | same SBOM page |
| gcc-15 recipe (older runtime) | 15.3.0 epoch 2; libgcc_s is inside gcc-15, libstdc++-15 separate | https://github.com/wolfi-dev/os/blob/main/gcc-15.yaml |
| expat | 2.11.0 epoch 0, MIT (no secfixes block) | https://github.com/wolfi-dev/os/blob/main/expat.yaml |
| pypdfium2 | 5.15.2 is still the latest (PyPI info.version), BSD-3-Clause/Apache-2.0 plus bundled dependency licenses | https://pypi.org/pypi/pypdfium2/json |

Notes:
- Python recipes build from the upstream release branch ("security fixes are not tagged"), so the version string is a git snapshot, not a tagged release. This hurts reproducibility and provenance against upstream tags.
- Exact -rN revisions for python and expat are not shown on the recipe pages. I could not read them (UNVERIFIED). Take them from APKINDEX at pin time.
- glibc has moved 2.42 to 2.43 to 2.44. Chainguard warns that mixing packages built against different glibc versions fails with "cannot load GLIBC_2.4x" (https://support.chainguard.dev/hc/en-us/articles/46374554648859-Glibc-2-43-Release-Impact-on-apk-add-and-Chainguard-Images). The 2.44 article returned 403. We must pin one consistent snapshot.

pypdfium2 5.15.2 wheels (https://pypi.org/pypi/pypdfium2/5.15.2/json, uploaded 2026-11-09, not yanked, requires_dist null):
- manylinux_2_17_x86_64.manylinux2014_x86_64.whl, sha256 dc31aea5b0fb9fefc9b537a65f4113980b2c40798445736a7e6565bc85161e37
- manylinux_2_17_aarch64.manylinux2014_aarch64.whl, sha256 dd46e93c0c3a73f6cea8489baff6d77a5d0759dd53fbbce0aeb49c91830176fc
- The wheel's own max GLIBC_2.16 (from the earlier review) is satisfied by glibc 2.44.

Native closure (INFERENCE from the earlier wheel review plus apk packaging; the apk dependency tree was not resolved):
- python minimal needs glibc, libgcc/libstdc++ only if the interpreter links them, and libexpat only if pyexpat is installed (pyexpat is not needed for pdfium).
- The wheel bundles pdfium and needs only libc/libm/libdl/libpthread from glibc, plus libgcc_s/libstdc++ if the earlier review showed them (the brief names them).
- Smallest image: glibc + libgcc + libstdc++ + python + wolfi-baselayout. Do not install expat unless the image includes pyexpat (avoids three open CVEs, see section 2).

Pin-ability:
- Retention: non-latest versions kept 12 months, "may shrink to 3 months", removal on the second Wednesday monthly, announced a month ahead. Latest versions can be removed if the recipe is deleted. Exceptions: versions required by other packages or by Chainguard images. Source: https://www.chainguard.dev/docs/chainguard/containers/building-and-modifying/packages/package-model/index.md. Policy announcement (403 to fetch, seen only via search snippet): https://support.chainguard.dev/hc/en-us/articles/40115247885211-Chainguard-will-introduce-a-policy-to-remove-older-versions-of-Wolfi-packages
- There is no stable snapshot or archive URL (rolling only). The URL https://packages.wolfi.dev/os/x86_64/APKINDEX.tar.gz is reachable (9.6 MB gz, content not parsed). The directory listing returned 404. Free repo address: https://apk.cgr.dev/chainguard (same package-model page).
- Signing: repo key at https://packages.wolfi.dev/os/wolfi-signing.rsa.pub (per https://github.com/wolfi-dev/os). APKINDEX carries per-package checksums, so hashes can be recorded. Key rotation/custody policy was not found (UNVERIFIED).
- Required practice: copy the exact .apk files and the signed APKINDEX into our own store, record sha256 plus signature verification, and build from that store. Without it a pin lasts at most 12 months.

## (2) Blocking CVEs (19 in /Users/eldon/Documents/Sebaverse/work/p2-3/blocking-cves.json, 10 CVE ids are Python/libexpat/etc.)
I could not read the Wolfi security.json entries for these packages. The file is 7.7 M chars and the python/glibc/expat sections lie beyond the first 100k, and OSV Wolfi search returned nothing. Wolfi recipes carry no secfixes blocks. Status below is therefore from upstream fix data compared with the proposed versions. Treat it as INFERENCE unless marked CONFIRMED. A full per-CVE Wolfi advisory mapping (CGA ids) is not done.

| CVE | Package | Status vs Wolfi proposal |
|---|---|---|
| CVE-2026-19445 | python | Upstream fixed in 3.13.16 and 3.14.8 (CONFIRMED, https://api.osv.dev/v1/vulns/CVE-2026-19445). Wolfi 3.13.18 / 3.14.10 are above those, so likely fixed (INFERENCE, git snapshots). |
| CVE-2026-15308, CVE-2026-7210, CVE-2026-19553, CVE-2026-82049 | python | Fixed version not looked up (UNVERIFIED). 3.13.18 / 3.14.10 are the newest branch builds, so likely fixed. Note CVE-2026-7210 says full mitigation also needs libexpat 2.8.0 or later. Wolfi expat 2.11.0 satisfies that. CVE-2026-82049 says "CPython 3.13 and earlier": 3.14 branch is likely the safer pick. |
| CVE-2026-141595, CVE-2026-141596, CVE-2026-137992 | libexpat | NOT fixed: OSV lists affected as "through 2.11.0" and Wolfi ships 2.11.0 (CONFIRMED affected range, https://api.osv.dev/v1/vulns/CVE-2026-141595; no fixed release named, fix PR https://github.com/libexpat/libexpat/pull/1535). Residual unless Wolfi bumps expat or avoids installing it. |
| CVE-2026-117610, CVE-2026-118370, CVE-2026-115506, CVE-2026-113351 | libexpat | Described as "through 2.9.0" (blocking-cves.json text), so 2.11.0 is outside the range (INFERENCE, not checked against OSV). |
| CVE-2026-84243 | glibc | Upstream advisory GLIBC-SA-2026-0025 (fixed version not found). Ubuntu 24.04 fixed in 2.39-0ubuntu8.12 (via Snyk). Whether Wolfi 2.44-r32 includes the fix is UNVERIFIED. Source: https://security-tracker.debian.org/tracker/CVE-2026-84243 |
| CVE-2026-95619, CVE-2026-102010 | libstdc++ / gcc | Upstream fix for 95619 committed 2026-09-23 (trunk r17-4611, gcc-14 r14-12888); whether gcc-15/16 branches have it is UNVERIFIED (https://gcc.gnu.org/pipermail/libstdc++-cvs/2026q3/045376.html). 102010 not checked. Wolfi libstdc++ 16.2.0-r5 is the newest, but this is not confirmed. |
| CVE-2026-78408, -76642, -78409, -78410 | util-linux (libuuid1) | Not in the Wolfi minimal closure unless util-linux/libuuid is pulled in. Likely not applicable (INFERENCE). |

Note: the 19 Debian ids with numbers like 141595 look unusual. They are taken as given from the JSON, and OSV did resolve CVE-2026-141595 and CVE-2026-19445.

## (3) Licensing and terms
- Repo recipes: Apache-2.0. Underlying packages carry their own FOSS licenses. Images are under the combined terms of their packages (https://github.com/wolfi-dev/os/blob/main/LICENSE). Copyright holder is not named in the LICENSE template.
- Wolfi policy: packages must be open source, "ideally FSF or OSI approved". Restrictive-license packages live in a separate "Extra Packages" repository, which we must not use (https://github.com/wolfi-dev/os; package-model page above).
- No authentication or fee for the public Wolfi repo or apk.cgr.dev/chainguard (package-model page). SLAs apply to images, not packages. Wolfi has no stated support guarantee.
- Not supported: mixing Wolfi packages with other distros (https://github.com/wolfi-dev/os). The repo is a read-only mirror synced from internal Chainguard repos, so we cannot get fixes by PR.
- Per-package obligations (standard terms, not Wolfi-specific): glibc LGPL-2.1+ needs notice, license text and a relinking path (dynamic linking satisfies this; source offer for the glibc version shipped). libgcc/libstdc++ GPL-3.0+ with GCC Runtime Library Exception 3.1 lets us ship them in a proprietary image, and a source offer is still prudent. Python PSF-2.0 needs copyright and license notice. expat MIT notice. pypdfium2 BSD-3/Apache-2.0 plus the bundled PDFium and its third-party licenses (see the earlier wheel review). Ship a NOTICE listing via apko SBOM or Syft.
- Chainguard container images (cgr.dev paid tiers, Chainguard Libraries/Containers subscriptions) are out of scope. We would use only the public apk repo and build the image ourselves. Terms of the Chainguard free image catalog (versions limited to latest/:latest tag) were not reviewed (UNVERIFIED); we do not need them.
- Under U39, zero spend appears to be satisfied, provided we do not rely on paid tiers for old versions.

## (4) Scanner coverage
- Grype supports Wolfi as a rolling distro with a Wolfi Security data source (https://oss.anchore.com/docs/capabilities/apk/ and https://oss.anchore.com/docs/guides/vulnerability/ecosystems/, via search results).
- Syft reads the apk database (/lib/apk/db/installed) (INFERENCE: standard apk cataloger; not re-verified for Wolfi).
- Caveat: secdb lists only CVEs that have a Wolfi fix. Unfixed CVEs depend on NVD/CPE matching, and Grype uses secdb to suppress fixed ones. Unfixed findings (such as the expat three) may appear or not depending on NVD CPEs.
- Feed risk: Chainguard says SecDB feeds work through the end of 2026 and are migrating to OSV (https://www.chainguard.dev/de-DE/unchained/secdb-is-the-past-osv-is-the-future). The wolfi-secdb generator is retired (https://github.com/wolfi-dev/secdb). Our scan config must be re-checked in January 2027 (OSV-based Grype provider status UNVERIFIED).
- Wolfi records exist in OSV as CGA-xxxx ids (e.g. https://osv.dev/vulnerability/CGA-wjx3-hqwp-78pc). Their Wolfi ecosystem is large (354,873 entries).

## (5) Likely residual findings (INFERENCE)
- libexpat 2.11.0: the three open CVEs (141595/141596/137992) if the image installs expat. Avoid installing it, or check for a newer Wolfi expat.
- libstdc++: 95619/102010 if the gcc 15/16 branches lack the backport.
- glibc 2.44: 84243 if the fix is not in 2.44-r32. Plus new glibc CVEs discovered later.
- Python: git-branch builds can show up in scanners as odd versions (3.13.18_git...), causing false positives or negatives in CPE matching. Python CVEs with "3.13 and earlier" wording flag even correct builds.
- Wolfi has no per-CVE "wont-fix" label, unlike Debian, but unfixed CVEs persist until upstream fixes them.
- Drift: any new advisory after 2026-12-06 may appear. Findings change daily on a rolling repo.

## Unresolved blockers
1. No permanent archive: we need a mirrored, hash-recorded snapshot (APKINDEX plus .apk files plus signature check). Decision needed on the mirror and who verifies the key.
2. Exact -rN versions for python-3.13/3.14 and expat and the apk dependency closure are not resolved (APKINDEX is binary; I did not unpack it).
3. Wolfi security.json and OSV per-CVE results for the 19 ids are not read. Need a per-CVE table with CGA ids and fixed versions.
4. glibc 84243, libstdc++ 95619/102010 status in Wolfi unconfirmed.
5. Key rotation policy and free-tier terms for Chainguard artifacts not found.
6. Ubuntu alternative not assessed; a fallback if the retention policy is rejected.
7. Python builds from git snapshots, not tagged releases: provenance review needed (U-series rights checks).
