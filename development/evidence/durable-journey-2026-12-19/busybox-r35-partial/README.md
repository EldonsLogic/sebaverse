# Partial data-only assessment — stopped incomplete

All three exact r35 packages were fetched once. Existing pinned-key signature checks and signed compressed-payload SHA-256 checks passed. Their signed origin/build commit agrees: 6886ccb041fe43c9cf0f1a76ad3d9a1f2a24785c. No package content was executed or installed.

The first inspection incorrectly assumed x86_64 for the link-only busybox-binsh subpackage; its signed metadata is noarch and its payload is bin/sh pointing to /bin/busybox. The local inspection expectation was corrected and the same cached bytes rechecked, without another fetch or production pin change.

Exact corresponding-source assessment stopped when the immutable APKBUILD URL failed hostname resolution. STOP.json in ignored scratch records the failure; source-stop.json preserves it here. No retry or alternate source was attempted. Source/config/patch/notice closure and independent final assessment remain incomplete. No CVE clearance, compatibility, image build or runtime acceptance follows from package signatures. Existing pins and database hold remain unchanged.

Scratch: work/busybox-r35-20261219/ contains the cached assets, script texts and inspection tool. Public inspection omits script text and retains hashes. Next requires a new bounded decision on source-evidence recovery; do not repeat downloads or resume the stopped assessment automatically. Saved-progress database integration remains held.
