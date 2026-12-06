# P2-3 independent review (read-only, public metadata, access date 2026-12-06)
Fetches were summarised by a fetch-side model, so version strings are second-hand. Nothing downloaded or run.

## Checks
1. Alpine tracker (https://security.alpinelinux.org/vuln/<CVE>)
   - CONFIRMED python3 rows: 3.24-main fixed 3.14.8-r0 for 19445, 19553, 82049; 3.14.7-r0 for 15308 and 7210 (7210 match rules: libexpat < 2.8.0, python 3.14.0 to < 3.14.6).
   - CONFIRMED expat 3.24-main fixed 2.10.0-r0 for 117610, 118370, 115506, 113351.
   - CONFIRMED util-linux 3.24-main fixed for 76642, 78409, 78410 (2.42.3-r0). 78408 shows both 2.42.3-r0 and 2.42.3-r1 rows. Candidate-alpine says r1 and cve-map says r0 and r1. Both are fixed at the proposed r1.
   - CONFIRMED nothing for expat 141596, 137992 (empty table) and gcc 95619, 102010 (empty table). 141595 returned HTTP 404, not an empty table.
2. Alpine v3.24 main versions (pkgs.alpinelinux.org)
   - CONFIRMED python3 3.14.10-r2, expat 2.11.0-r0, musl 1.2.6-r3, libstdc++ 15.2.0-r5, libgcc 15.2.0-r5.
3. PyPI (https://pypi.org/pypi/pypdfium2/json and /5.15.2/json)
   - CONFIRMED latest is 5.15.2, none yanked.
   - CONFIRMED musllinux_1_2_x86_64.whl exists at 5,193,509 bytes. The manylinux x86_64 file is 4,020,833 bytes, so it is a different file.
   - CONFIRMED requires_dist is null.
4. Wolfi
   - CONFIRMED retention policy (package-model index.md). Non-latest versions are kept 12 months, may shrink to 3 months, removed on the second Wednesday monthly with a month's notice, with exceptions for packages needed by Wolfi packages or Chainguard images. I saw no archive on that page. Absence of an archive is not proven.
   - CONFIRMED python-3.14 recipe is 3.14.10_git20261202. It is a git-checkout of branch 3.14 at commit d2847d68..., with the stated reason "security fixes are not tagged".
   - CONFIRMED expat recipe is 2.11.0.
5. Upstream libexpat (https://github.com/libexpat/libexpat/releases)
   - CONFIRMED no release after 2.11.0 (23 Nov); the previous one is 2.10.0 (02 Nov). So the three "through 2.11.0" ids have no released fix. The page gives titles only, with no CVE ids.
6. Alpine python3 depends (https://pkgs.alpinelinux.org/package/v3.24/main/x86_64/python3)
   - CONFIRMED python3 hard-depends on libexpat and so:libexpat.so.1, so it cannot be installed without expat. That makes the 3 open expat ids unavoidable on Alpine.
   - CONFIRMED libstdc++ is not in python3's Depends (15 entries, as listed in candidate-alpine).
   - Whether the musllinux wheel needs libstdc++ or libgcc_s: UNKNOWN. The metadata does not say, so this is COULD NOT VERIFY.

## Overstatements and contradictions
- cve-map line 21 says the 141595 Alpine page "has no package rows". It is a 404. candidate-alpine states this correctly.
- cve-map "Summary counts" says "14 of 19" and then corrects itself to 13 in the next bullet. Use 13 fixed, 3 expat and 2 gcc unresolved, and glibc not applicable (musl).
- cve-map says the "-minimal" vs "stdlib" and libuuid claims are inference. Fine. Only the Alpine side of "fixed" is tracker-confirmed. Debian-side statuses were not re-fetched by me.
- candidate-b says "10 CVE ids are Python/libexpat/etc." for a 19-id file. This is a stray, inconsistent number.
- candidate-b marks Wolfi libstdc++ 16.2.0-r5 and glibc 2.44-r32 from an SBOM page. I did not re-fetch those and they are UNVERIFIED here.
- candidate-b treats "avoid installing expat" as an option. That depends on the Wolfi python apk not requiring libexpat, which is unread. On Alpine it is impossible.
- candidate-alpine "13 clear" counts util-linux ids (libuuid is not needed by python3 plus the wheel) and 4 expat ids as wins. In practice, if util-linux is absent they are not-applicable rather than fixed, which inflates the fixed-vs-open contrast.
- Comparison asymmetry: Alpine has per-CVE tracker evidence, Wolfi has none (security.json and OSV unread). "Alpine better" rests partly on absent Wolfi data, not on Wolfi being worse.

## Ranking
Alpine first is justified on process grounds. It reuses the existing signed-apk method. Alpine has tagged python (3.14.10-r2) against Wolfi's untagged git snapshot of the 3.14 branch. It has a documented per-CVE fixed record. Wolfi has a rolling repo with 12-month retention and needs its own mirror. It is not justified on CVE count. Both end with the 3 expat ids (Wolfi possibly avoidable) and gcc ids unresolved, and Alpine adds a new binary (the musllinux wheel) needing fresh review plus about 12 more apks. Recommend wording: "Alpine preferred for provenance and method fit; CVE advantage is 13 tracker-confirmed vs Wolfi undetermined; residual risk 3 expat plus 2 gcc, both unfixable by choice of base."
