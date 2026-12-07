# Correction notes for S2 run 47855400655 (added 7 December 2026 under AUTH-053)

The JSON receipts in this folder are the uploaded artifact, copied unchanged, and they stay unchanged. These notes explain
fields that read differently after the run, and they record review notes that `README.md` stated incompletely.

## Stale authority labels
- **`scanner-s2/probe/receipts/binary-verification.json`** has `authority: "AUTH-036"` and an `expected_source` pointing at
  the A2 run path.
  - Both values are hard-coded in `verify_binaries` (`tools/proofs/scanner_a3.py`); the S2 `receipt_authority` parameter
    reaches only `bound-launch-*.json`. `verify_binaries` uses `docker create`, `docker cp` and `docker rm -f` (l.847).
  - The receipt was produced in this run under AUTH-051 (prepared) and AUTH-052 (activation). The digests it compares
    against are the A2 `EXPECTED_BINARY_SHA256`, which is why the old source is named.
- **`scanner-a2/*.json`:** 3 of the 7 files carry `authority: "AUTH-034"` and the A2 `founder_source`. They were produced by the reviewed A2
  builder (`tools/proofs/scanner_alpine.py`), which this run re-used unchanged under AUTH-052.

## Stage-specific execution fields
These fields describe the state at the moment each file was written:
- `scanner-a2/build-receipt.json` `image_executed: false` is a hard-coded constant of the builder (`tools/proofs/scanner_alpine.py` l.748), true for the build-and-inspect stage. The same image, by
  platform-manifest digest `sha256:1a81d949…`, was **executed later in this run** by the probe: 6 `docker run` launches
  under AUTH-052.
- `scanner-a2/scan-summary.json` `qualification_note` (a hard-coded constant, `scanner_alpine.py` l.898–901) says scanner behaviour "was not executed or tested". That was true when
  the summary was written (15:34:48Z), before the load (15:35:53Z) and the first scan (15:36:06Z). It remains true that the
  scanner is **not qualified**.
- `scanner-s2/probe/receipts/binary-verification.json` `container_executed: false` is accurate. It uses `docker create` and
  `docker cp`, then `docker rm -f`, and never starts the container.

## Review notes `README.md` stated incompletely
1. **`--platform`.** The launcher's `docker run` and `docker create` argv lack `--platform` as well as `--pull=never`. See
   `../clamav-definitions-rights-assessment-2026-12-07/README.md` §8.
2. **Container removal is shown by absence.** No `launcher_errors` entry is `container_leftover`, and the final
   `docker ps -aq` is empty. There is no logged `docker rm` output.
3. **The receipt-to-case mapping is inferred from timing.** Receipts carry no case label. Only the non-clean receipt
   (`bound-launch-d8b2718c…`) is identified directly, by its fixture hash and marker detection.
4. **Some evidence existed only in the run log:**
   - guard-step execution (`REF_CREATED=true`, `REF_FORCED=false`, and the final echo);
   - the "Enforce native/image pre-use policy" step result;
   - step ordering.

   The full log (2425 lines, sha256 `2666cdf35c61824c5e96949272256f7846e11d39048149a7403f66224bd9874b`, from
   `gh run view 47855400655 --log`) is not committed. A bounded excerpt is preserved in `run-log-excerpt.txt`: the guard,
   preflight, the first 6 and last 30 lines of the pre-use policy step, load-image, the last 40 probe lines, the teardown
   assertion and the receipt discard. Every long hex value in it is a labelled digest or a file-path → hash entry. GitHub
   keeps run logs for a limited time.
5. **Spend and gate values are self-reported by the probe.** No envelope, `key_id` or `ScanResultInvocation` row is
   preserved, by design: no key material leaves the run.
6. **Seven refusal cases pass by outcome only:** wrong key, wrong key environment, three replays, wrong schema, and an
   unsigned result. Every refusal surfaces as `invalid_argument`. The proposal for internal-only reason evidence is in the
   assessment README §9.
