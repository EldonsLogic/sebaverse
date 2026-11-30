# AUTH-014 supplier check — 29 November 2026

One read-only manual recheck of the existing official supplier tag; no image pull or execution, package installation, pin update, renewed exception or new image/tool search.

`docker buildx imagetools inspect docker.io/library/postgres:17-alpine` returned index `sha256:f9cf3e1f0066f0eb0c48707d864f0ac5941e9ff454a072077d97a4d278d07d73`, matching the last recorded supplier check. Its supplier SBOM, retrieved with `--format '{{json .SBOM}}'`, still lists both `libssl3` and `libcrypto3` as `3.5.9-r0` for `linux/amd64`. The expected `3.5.9-r1` update has not appeared for that platform in this metadata. Only riscv64 lists r1; it is not our CI target.

Metadata is supplier evidence, not an executed package measurement or fresh full advisory scan. Exact downloaded SBOM SHA-256: `5e1ac99711d949f1e74719f18484d30c1521a09d927309d3a81c198077f56654`. Local ignored copies: `work/supplier-sbom-2026-11-29.json` and `work/supplier-index-2026-11-29.txt`. Commands exited 0. No scanner-supplier update checked or implied.

AUTH-014 standard runtime hold remains. AUTH-022 synthetic-only allowance and its previous hosted database test evidence remain separate; no fresh PostgreSQL execution claimed. Continue authorized dependency-free work; qualification of a future updated image still requires exact identity, advisory/rights checks and independent review.
