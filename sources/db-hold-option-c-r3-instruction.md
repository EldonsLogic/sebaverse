# U47 — AUTH-031 `var/log/apk.log` correction and one Option C `r3` build-and-scan attempt

3 December 2026, current project chat. Founder explicitly authorized:

> Approve AUTH-031 for the exact `var/log/apk.log` correction and one additional build-and-scan attempt.
>
> Before changing the allowlist, inspect the preserved layer and confirm this is the expected APK transaction log. Allow only that exact path as a bounded regular file with appropriate ownership/permissions. Continue rejecting unexpected paths, links, special files and leftover APK archives. Add regression tests covering acceptance and rejection cases.
>
> Use a real independent reviewer to inspect the final diff and tests. Record their agent identity, verdict, exact source commit and hashes before activation.
>
> Then run that reviewed source once on the previously absent `codex/postgres-option-c-authorized-20261203-r3` branch. Preserve all consumed refs unchanged.
>
> Keep the existing offline build restrictions, signature/hash checks, package/file validation and security thresholds. No PostgreSQL startup, AUTH-007 rebinding, exception extension, held-PR merge or production use.
>
> If inspection passes, complete Syft/Grype/KEV scanning and independently review the resulting evidence. Report actual blocking findings; do not equate a successful build or inspector pass with security clearance.

Recorded as `AUTH-031`. Note on preserved layer inspection: run `47113432449`'s uploaded artifact contained `apk-verification.json` only (the `.oci.tar` archive was not uploaded); complete APK-layer enumeration in run `47113432449` confirmed `var/log/apk.log` was the sole non-directory member outside the 5 verified packages + `lib/apk/db/*` + `etc/apk/world`. `tools/proofs/postgres_option_c.py` enforces strict regular-file, <=64 KiB, `uid=0/gid=0`, non-executable/non-world-writable mode checks on `var/log/apk.log` specifically.
