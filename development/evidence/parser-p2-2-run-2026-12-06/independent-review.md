# Independent review: parser P2-2 run 47640820899 (AUTH-039 single attempt)

Reviewer: read-only. Evidence used: downloaded artifact `work/p2-2-run/parser-p2-2-evidence/` (treated as untrusted, parsed with `python3 -I`), `gh run view 47640820899 --json jobs` and `--log` (1938 lines), and git objects at d91c105. Nothing edited, rerun, pushed or run with docker.

## 1. Execution ordering
- Run: headSha d91c105903bb..., branch codex/parser-p2-2-authorized-20261206, event push, conclusion failure; one job `build-scan-run`.
- Steps 1-18 success; 19 "Scan gate" failure (`##[error]Process completed with exit code 3.`, log 10:54:38.896); 20 "Load the exact scanned archive..." SKIPPED; 21 "Gated bounded candidate run P1-P4" SKIPPED; 22 upload (`if: always()`) success; 23 "Assert no containers remain" (`if: always()`) success.
- Whole-log grep for `docker (run|load|exec|create|start|image)`, podman, skopeo, nerdctl: no hits. Only docker use: `test -z "$(docker ps -aq)"` + daemon.json `containerd-snapshotter` edit + `systemctl restart docker` (step 12, runner config only), and `docker ps -aq` in step 23.
- Syft read `oci-archive:$P22/build-a/image.oci.tar` (and n1-n3 archives); Grype read `sbom:$P22/evidence/image-sbom.json`. Neither used the docker daemon. `build-receipt.json` and all four inspection files record `image_executed: false`; negative-receipt `never_run: true`.
- Teardown recorded `remaining containers: []` (log 10:54:40.898). Caveat: this record exists only in the log/step summary; the artifact upload (step 22) ran before step 23, so the downloaded evidence does not contain it.

## 2. Artifacts
- fetch-receipt vs `workers/parser/image/manifest.json` (sha256 2203b0bf..., identical to d91c105 blob and to `fetch-receipt.manifest_sha256`): all 15 debs equal by name, sha256, size and URL; wheel filename and sha256 dc31aea5... equal. Build-receipt input deb hashes equal the manifest; builder sha fe1bb2db... equals `tools/proofs/parser_debian.py` at d91c105.
- Reproducibility (`evidence/reproducibility.json`, all checks true): rootfs/diff_id 7d4fc0c7..., image digest 38646592..., OCI archive 8fa8a9d0..., plan 58de6b27... (= manifest plan_digest). build-a and build-b receipts also equal on config/index digests. Limitation: A and B ran in the same job on the same runner, so this is same-host determinism, not independent-host reproducibility. Archives were not uploaded, so archive hashes cannot be re-derived here.
- `inspection.json`: verdict pass, error_codes [], 1320 layer entries, user 65532:65532, pruned_accounted_absent = the 5 pruned stdlib extensions (matches manifest).
- Negative controls, each rejected twice with different image digests that match negative-receipt:
  - N1 (omit libuuid1): `inspection-n1.json` E_STATUS_OMITTED_PACKAGE, E_STATUS_OWNER_WITHOUT_STANZA, E_AUTHORED_HASH_MISMATCH; `syft-check-n1.json` E_SYFT_DEB_MISSING + E_SYFT_DEB_EXTRA (util-linux).
  - N2 (extra fake pkg): `inspection-n2.json` E_STATUS_EXTRA_PACKAGE, E_AUTHORED_HASH_MISMATCH; `syft-check-n2.json` E_SYFT_DEB_EXTRA.
  - N3 (libssl3t64 wrong version): `inspection-n3.json` E_STATUS_VERSION_MISMATCH, E_AUTHORED_HASH_MISMATCH; `syft-check-n3.json` E_SYFT_DEB_VERSION.
- `syft-check.json`: pass, 15 debs + pypdfium2 5.15.2, sbom_sha256 98ffa7d2... = my hash of `image-sbom.json`; SBOM `source.metadata.manifestDigest` = image digest, `imageID` = config digest 583bd02c.... SBOM lists exactly 16 artifacts with manifest versions.
- `components.json`: verdict pass, incomplete [].
- Unit tests in step 4: 87 + 54 tests, both OK.

## 3. Scan (independent recount of `evidence/image-cves.json`, sha256 24a7b792... = summary cves_sha256)
- 128 matches; Critical 3, High 28, Medium 56, Low 16, Negligible 25, Unknown 0. ignoredMatches absent (0). Grype `knownExploited` set on 0 matches; summary kev_matches 0. Equals `scan-summary.json` by_severity; remaining_actionable has 31 entries = 3 + 28.
- Grype 0.121.3, DB v6.1.10 built 2026-12-06T06:20Z, distro debian 13.8. All 128 matches are type deb, `dpkg-matcher`, `exact-indirect-match` (matched via the Debian source package); none on pypdfium2. Fix state: 95 wont-fix, 33 not-fixed; no fixed version offered for any Critical/High.
- Critical/High by installed package (distinct CVE ids, fix state):
  - python3.13 source (libpython3.13-minimal, libpython3.13-stdlib, python3.13-minimal, each 3.13.5-2+deb13u5): CVE-2026-19445 Critical; High CVE-2026-15308, -19553, -7210, -82049; all wont-fix (15 matches).
  - libexpat1 2.9.0-1~deb13u1: 7 High; CVE-2026-117610, -118370, -137992, -141595, -141596 not-fixed; -113351, -115506 wont-fix.
  - gcc-14 source (gcc-14-base, libgcc-s1 14.2.0-19): High CVE-2026-95619, -102010, wont-fix (4 matches).
  - libc6 2.41-12+deb13u5: High CVE-2026-84243 (gettext LANGUAGE), wont-fix.
  - libuuid1 2.41.5-0+deb13u1 (util-linux source): High CVE-2026-76642, -78408, -78409, -78410, wont-fix.
  - Total: 1 distinct Critical + 18 distinct High CVE ids.
- Gate correctness: `gate.json` problems ["scan_pass is false"]; inspection/syft/components pass, digests_match true. The summarizer sha ca1db83e... equals scanner_alpine.py at d91c105 and at AUTH-034 commit c1b0c8d (unchanged); `scan_gate` requires critical=0, high=0, unknown=0, kev=0, ignored=0. With 3 Critical + 28 High, refusal is required. Not a tooling artifact: SBOM bound to archive (manifestDigest + imageID), Grype source target bound to the same digest, syft-check and summary share the same SBOM hash, all matches are on dpkg-status packages the inspection verified as installed. Pruning only removed `_curses`, `_curses_panel`, `_dbm`, `_sqlite3`, `readline` modules; no Critical/High CVE concerns those modules.
- Probable non-applicable matches (source-package attribution, NOT a pass): util-linux CVEs target mount/nsenter binaries not shipped by libuuid1; gcc-14 CVEs target libstdc++, which is not installed. Real code present: CPython ssl/html.parser/tarfile/expat-binding CVEs (incl. the Critical SSL sni_callback use-after-free), libexpat1 parser bugs, glibc gettext. Even excluding the probable non-applicable ones, 1 Critical and 13 High distinct CVEs on shipped code remain, so the outcome would not change.
- KEV gap: KEV ids are fetched at runtime (`_fetch_kev_ids`), and scan-summary records no KEV catalog hash, date or count; kev_matches 0 cannot be independently verified offline. Grype's own KEV field agrees (0).

## 4. Honesty of claims (corrections needed in any record of this run)
- `scan-summary.json` `pipeline_verdict: "VERIFIED_PASS"` sits next to `security_clearance_verdict: "NOT_CLEARED_BLOCKED_CRITICAL_HIGH"`. VERIFIED_PASS only means the scan inputs were bound and complete. Records must not cite it as a pass.
- `authority: "AUTH-038"` in every evidence file (fetch-receipt, build receipts, negative-receipt, inspection*, syft-check*, components, scan-summary, gate, reproducibility), plus the workflow name "Approved-branch AUTH-038 ...". The run was authorized by AUTH-039 (APPROVALS.md, 5416a35). This is the builder constant from the d91c105 preparation commit. Records should say so and not change the frozen files.
- `scan-inspection-adapter.json` sets `apk_layer_verified: true` and `merged_permissions_verified: true` for an image with no APK layer (compatibility keys mirroring the parser inspection). Do not quote these as APK or permission checks.
- `scan-summary.scanner_qualified: false` and the "Not a qualification" note are correct; `manifest.json status: PREPARATION_ONLY_NOT_ACTIVATED` is stale after activation (frozen at d91c105).
- Paths in evidence (`work/p2-2/...`) are runner paths, not this repo's `work/p2-2-run/`.
- The no-containers result is not inside the uploaded artifact (see 1). Reproducibility is same-runner only (see 2). Neither the step 12 daemon restart nor the runtime KEV fetch is recorded in the evidence files.
- No repository record of the run outcome exists yet (grep for 47640820899 outside work/ finds nothing), so there is no overstated outcome record to correct yet. Any new record must not claim P1-P4, load-verify, qualification, a security clearance or runtime behaviour.

## 5. Verdict: ACCEPT WITH CORRECTIONS
The claim "the single attempt stopped correctly at the security gate, nothing native ran, and no qualification results" holds: the gate refused under unchanged thresholds on bound, recountable evidence (3 Critical, 28 High), steps 20-21 were skipped, no step loaded or ran the image, and teardown logged zero containers. Required corrections: label the AUTH-038 authority fields and workflow name as preparation constants under AUTH-039; never cite pipeline_verdict VERIFIED_PASS or the adapter flags as a pass; note that the teardown proof is log-only, reproducibility is same-runner, and the KEV catalog is unpinned.
