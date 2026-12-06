# Parser P2-2 single activation: result (AUTH-039, 6 December 2026)

Run: https://github.com/EldonsLogic/sebaverse/actions/runs/47640820899 (workflow `parser-p2-2-run.yml`, exact commit d91c105903bb13945ee0c2a0429c68de4e583a87, ref `codex/parser-p2-2-authorized-20261206`). The attempt is consumed. No retry. Independent review: **ACCEPT WITH CORRECTIONS** ([independent-review.md](independent-review.md), corrections applied below).

## Outcome: STOPPED at the security gate. Not qualified, not cleared.
Passed: unit tests (87 + 54), fetch and hash verification (15 debs + wheel match the manifest), builds A and B, reproducibility (same runner only: rootfs/diff_id 7d4fc0c7…, image digest 38646592…), static inspection (1,320 entries), negative controls N1/N2/N3 (each rejected by inspection and by syft-check), Syft package set (15 debs + pypdfium2 5.15.2), component inventory, Grype scan completed.
Failed: **scan gate** (exit 3). Grype 0.121.3, DB v6.1.10: 128 matches; **3 Critical, 28 High**, 56 Medium, 16 Low, 25 Negligible, 0 Unknown, 0 KEV, 0 ignored. 1 distinct Critical and 18 distinct High CVE ids across CPython 3.13.5 (one Critical: CVE-2026-19445), libexpat1, glibc (gettext), gcc-14 runtime and libuuid1 (util-linux source). No fixed version exists for any of them (95 wont-fix, 33 not-fixed). Thresholds are unchanged (critical=0, high=0, unknown=0, kev=0).
Not run (skipped by the gate): docker load identity check, version command, loader probe, imports and PDF extraction (P1-P4). The candidate image was never loaded or executed. Teardown: `docker ps -aq` empty (log line only).

## Required review corrections (apply when citing this run)
- `authority: AUTH-038` in every evidence file and the workflow name is a builder constant from the preparation commit; the run was authorized by AUTH-039. Evidence files are frozen as produced.
- `scan-summary.json` `pipeline_verdict: VERIFIED_PASS` only means the scan inputs were bound and complete. The security verdict is `NOT_CLEARED_BLOCKED_CRITICAL_HIGH`. Never cite it as a pass. `scan-inspection-adapter.json` flags (`apk_layer_verified`, `merged_permissions_verified`) are compatibility keys, not checks of this image.
- `manifest.json` status `PREPARATION_ONLY_NOT_ACTIVATED` is stale; it is frozen at d91c105.
- The no-containers proof is log-only (the upload ran before it). Reproducibility is same-runner. The KEV catalog was fetched at runtime and not pinned or recorded. The step-12 docker daemon restart is not in the evidence files.
- Likely non-applicable (attribution via source package, never a pass): util-linux CVEs (mount/nsenter, not shipped by libuuid1), gcc-14 CVEs (libstdc++ not installed). Even excluding them, 1 Critical and 13 High on shipped CPython, libexpat1 and glibc code remain.

## Implications and options (founder decision; nothing authorized)
The Debian trixie B1b route cannot clear the unchanged thresholds today because the findings have no Debian fix. Options: (a) stop and keep the parser held; (b) a new, separately authorized candidate route with fixed packages (a different supplier or a source build, with fresh rights review); (c) a founder decision on a documented non-applicability analysis, which is evidence only and not a pass, waiver or threshold change. Nothing here changes pins, thresholds, approved-assets.json or any hold.
