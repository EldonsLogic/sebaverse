# U45 — Option C offline apk bootstrap implementation and one synthetic-CI build-and-scan attempt

3 December 2026, current project chat. Founder selected Option C from `development/evidence/db-hold-prep-policy-block-2026-12-03.md` and explicitly authorized:

> Choose Option C. I authorize its implementation and one disposable synthetic-CI build-and-scan attempt, conditional on independent preparation review passing first.
>
> Record this as a new scoped authorization. The bootstrap exception permits executing the existing apk tool only to install the five exact reviewed local packages. It does not clear the parent image for general use or weaken the final security gate.
>
> Requirements:
> - Download packages on the host and verify their exact hashes, official signatures and dependency closure before building.
> - Use an exec-form RUN invoking `/sbin/apk` directly, avoiding the vulnerable shell. Enforce `--network none`, offline package installation and disabled scripts/triggers; independently verify those controls.
> - No secrets, real data, host socket mounts or privileged containers. Bound runtime and resources.
> - Before execution, record the exact reviewed source commit, parent digest, package hashes, commands and affected files. Independent review must accept that concrete snapshot.
> - Verify resulting files, package database consistency, ownership, permissions and necessary BusyBox symlinks. Scan the actual resulting image, not merely its declared package versions.
> - Keep standard-scope security thresholds unchanged. Do not automatically carry over, renew or rebind old exceptions. Retire AUTH-007 only after fresh evidence supports doing so.
> - Do not start PostgreSQL or downstream tests unless the resulting image passes all applicable pre-use checks. Any additional review-binding change outside this authorization requires a specific proposal.
>
> This authorizes one build-and-scan attempt after review—not retries, alternative candidates, production use or held-PR merges. If preparation or execution reveals another blocker, preserve evidence and present bounded options.

Recorded as `AUTH-029`. Conditional on passing independent preparation review first; authorizes one single-attempt build-and-scan run only (no retries, no PostgreSQL startup, no review-binding changes to `infra/local/postgres/*`, `infra/synthetic-openssl-review.json`, or `tools/security/*.py`).
