# Exact supplier assessment proposal

Root rechecked the pinned busybox-1.37.0-r32.apk with HTTP HEAD on 19 December:404. A read-only researcher found the official v3.24/main/x86_64 directory listing busybox, busybox-binsh and ssl_client at1.37.0-r35, dated17December. This supports package-group supersession; deletion cause and exact signed provenance remain unverified. No candidate APK was downloaded, installed or executed.

Primary sources: [official directory](https://dl-cdn.alpinelinux.org/alpine/v3.24/main/x86_64/), [busybox-binsh metadata](https://pkgs.alpinelinux.org/package/v3.24/main/x86_64/busybox-binsh), [upstream licensing guidance](https://busybox.net/license.html), accessed19December. Other package detail pages returned stale cached data and cannot establish current pins. GPLv2 permits commercial use subject to its conditions; complete corresponding source, build/config/patch and notice duties require exact-artifact review. No legal clearance is claimed.

Recommended bounded founder choice: one data-only assessment of exactly these three1.37.0-r35 APKs, from the official directory, using the existing pinned signing key `infra/local/postgres/alpine-6165ee59.rsa.pub`, SHA-256 `207e4696d3c05f7cb05966aee557307151f1f00217af4143c1bcaf33b8df733f` from `infra/local/postgres/manifest.json`. Verification uses the already approved signature-inspection tooling; archive reads must never execute package scripts or candidate binaries. Download and verify signatures/hashes/metadata as data; inspect scripts, dependencies, payload/source/notice differences; independent review. No new key, source build, installation, Docker/image use, CI activation, pin update, threshold change or real database execution. Stop if an exact asset/signature/provenance requirement fails; no substitute candidate/retry. Effort cap: one engineering day and one assessment of these three exact assets, with no candidate substitution or additional native attempt. Unavailable artifacts, missing exact source or unverifiable signatures stop the assessment as incomplete. Preserve existing other pins and all consumed attempts/holds. Assessment does not authorize adoption.

Exact candidate URLs:
- https://dl-cdn.alpinelinux.org/alpine/v3.24/main/x86_64/busybox-1.37.0-r35.apk
- https://dl-cdn.alpinelinux.org/alpine/v3.24/main/x86_64/busybox-binsh-1.37.0-r35.apk
- https://dl-cdn.alpinelinux.org/alpine/v3.24/main/x86_64/ssl_client-1.37.0-r35.apk

This fresh choice is needed because the preceding exact repair authority preserved these pins and the old native-candidate attempt budgets are consumed. Alternative: keep database runtime held and finish only non-runtime preparation. No approval inferred from this proposal.

Independent read-only scope review accepted this boundary with two clarifications; the exact key/tooling and precise stop budget above incorporate both. No founder assessment authorization has yet been recorded.
