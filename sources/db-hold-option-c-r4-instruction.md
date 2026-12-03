# U48 — AUTH-032 `libxml2=2.13.9-r5` addition and one Option C `r4` build-and-scan attempt

3 December 2026, current project chat. Founder explicitly authorized:

> Approve AUTH-032: add the exact signed `libxml2=2.13.9-r5` package to the reviewed offline remediation and perform one additional build-and-scan attempt.
>
> Before execution:
> - Verify official provenance, signature, SHA-256, dependency closure, package scripts/triggers and changed-file inventory.
> - Add meaningful regression tests and obtain independent preparation review.
> - Record the exact reviewed commit, package hashes and execution scope.
>
> Run that snapshot once on previously absent `codex/postgres-option-c-authorized-20261203-r4`. Preserve all consumed refs unchanged.
>
> Maintain the existing offline build restrictions, disabled scripts/triggers, artifact inspection and unchanged security thresholds. No PostgreSQL startup, exception rebinding, held-PR merges or deployment.
>
> Independently review the complete resulting SBOM and vulnerability/KEV reports. The target is zero Critical, High, Unknown and known-exploited findings; report remaining Medium/Low findings honestly too.
>
> If the candidate clears those checks, prepare the concrete skeleton integration and obsolete-exception retirement proposal. Do not activate either automatically. If it fails, preserve evidence and present the root cause before another attempt.

Recorded as `AUTH-032`. One build-and-scan attempt on `codex/postgres-option-c-authorized-20261203-r4` after independent preparation review; no PostgreSQL startup, no automatic `skeleton.yml` integration or `AUTH-007` retirement, no held-PR merges, no retries.
