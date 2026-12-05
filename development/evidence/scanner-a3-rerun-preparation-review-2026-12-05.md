# AUTH-036 — Scanner A3 re-run preparation review (5 December 2026)

Independent read-only review (opus agent) of commit f18c25c vs 9544bfd. Verdict: **ACCEPT WITH CORRECTIONS**; the single correction (finding 4) is applied.

- The replayed failing `over_limit_file` output now maps to `incomplete` (reasons `limit_exceeded_alert`, `infected_files_counts_limit_alert`, `input_over_max_filesize`; no `infected_files_nonzero`). The three real-signature cases stay `infected`; no other case's reasons change.
- Fail-closed unchanged: the change only adds reasons or swaps an infected reason for incomplete after `limit_exceeded_alert` is already recorded; `clean` still needs an empty reason list. Limit alert with exit 0 is now an error. Mixed lines and `Infected files` != 1 stay `infected`.
- Low, accepted: a real detection could in theory be relabelled `incomplete` (cannot occur with one result line per file and no `--allmatch`); either way it is non-clean and releases zero parser calls. Ingestion must treat `incomplete` as quarantine.
- Correction applied: the replay test's Start/End Date strings now equal the failed run's stdout.
- Workflow triggers only on `codex/scanner-a3-authorized-20261205-r2`, `permissions: contents: read`, no secrets, `--network none`. Diff touches only workflow, `scanner_a3.py`, tests and APPROVALS.md. Thresholds, pins, A2 hashes and `approved-assets.json` untouched.
- Not verified by the reviewer: live definitions identity in CI, remote ref absence (checked separately: absent at preparation), no Docker or clamscan run.
