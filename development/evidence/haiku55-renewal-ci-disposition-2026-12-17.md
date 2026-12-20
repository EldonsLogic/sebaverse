# Renewal CI disposition — 17 December 2026

Renewal source 842cdba56dead527834c05f1a22198c45fd4e8b0 passed both foundation and dependency workflows. Skeleton runs 50023376432 and 50023385904 stopped before image build/scan/database execution when the official Alpine URL for busybox-1.37.0-r32.apk returned HTTP 404. Direct HEAD checks confirm the other six exact APK URLs return 200. The same BusyBox version is also 404 on dl-3.alpinelinux.org and a cache-bypassed canonical URL. No alternative package was downloaded or installed, and no pin/threshold was changed.

The preceding unchanged image recipe and runtime code passed all seven checks on d54d4b7, including exact archive notice verification. That is evidence for that snapshot/time; current full CI is failed, not accepted.

Recommended scoped disposition: permit the already approved renewed operator comparison after its relevant 21 tests, frozen request/hash validation and independent renewal review, while the unrelated image supply failure remains held. The operator runner uses application-owned Python/standard-library HTTPS, private ledger and frozen original synthetic cases. It does not invoke Docker, PostgreSQL, scanner or parser. Static import limitations remain as recorded in the 16 December scope decision; this is not whole-host isolation proof.

Exact renewed grant SHA 76d8e52be746eaedbd57919f95eeca0aef0d98e061d44cabdb15c583a4e8e9cf; eight requests, USD 0.25 inside existing USD 30, expiry 18 December 00:00 UTC, no retry. No merge, phase pass, database execution, image/package/policy change or extra cohort. Current image CI stays failed. Founder choice is required because the former full-CI prerequisite is stricter than the relevant provider-runner checks. Alternative: pause evaluation until a separately reviewed BusyBox supply repair clears complete CI.

Independent read-only scope review accepted the proposed boundary: current full CI stays failed, prior pass is historical, provider-only execution has no database/image use, and all grant/hold/budget/phase limits remain. This review is not founder authorization.

## 17 December — isolated provider comparison authorized
Founder instructed “can you continue working please” in response to the explicit recommended isolated-comparison choice. Proceed with the existing renewed eight-case Haiku 5.5 comparison despite the unrelated BusyBox download failure. This is an exception only to the former full-CI prerequisite: provider tests/review, frozen grant, eight calls/USD 0.25 within USD 30, 18 December 00:00 UTC expiry and no retry remain. Database CI stays failed; no image repair, merge, learner activation or qualification is authorized. Operator hidden-key entry remains required.
