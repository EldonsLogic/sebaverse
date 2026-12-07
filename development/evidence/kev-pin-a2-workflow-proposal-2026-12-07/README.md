# A2 / A2b workflow patches and their execution consequences (for founder decision, 7 December 2026)

Status: **applied under AUTH-045 (section 5).** The next sentence is the original proposal-time wording, kept
as written and now superseded: The patches are stored as text (`*.patch.txt`) and have **not** been applied. No file under
`.github/` was changed, no workflow was run on purpose, and nothing is scheduled.

The patches assume A1 (branch `codex/kev-pin-a1-no-fetch-2026-12-07`), whose `summarize-scan` takes `--kev-json` and
never downloads. Both patches pass `git apply --check` against that branch's tree.

## 1. What triggers each workflow (from the `on:` blocks on this branch)

| Workflow | Trigger | Runs when |
|---|---|---|
| `foundation.yml`, `dependencies.yml`, `skeleton.yml` | `push` (any branch), `pull_request` (any base) | Every push to any branch. Every PR open/update, and every update of a PR's head branch (for example a merge into the PR 40 branch also fires PR 40's `pull_request` runs). The workflow file used is the one in the pushed commit (push) or in the PR merge ref (pull_request). |
| `postgres-candidate.yml` | `push` with `paths:` `infra/local/postgres/**`, `tools/security/**`, two test files and itself; `workflow_dispatch` | A push whose changes touch those paths. Observed: it ran for pushes changing `tools/security/check_reports.py` (09:48 and 10:01 on 7 Dec), and did not run for PR 41 or the A1 pushes, which do not touch those paths. |
| `scanner-a2-scan.yml`, `postgres-option-c-scan.yml`, `parser-p2-2-run.yml`, `scanner-a3-run.yml`, `restricted-worker-proof.yml`, `cgroup-teardown-proof.yml` | `push` with `branches:` set to one reserved ref each | Only a push to that exact ref. All of these refs are **consumed** and must never be reused. These workflows have no `pull_request` or `workflow_dispatch` trigger. |
| `runtime-assessment.yml` | `workflow_dispatch` only | Only a manual dispatch. |

Observed today (`gh run list`):
- each push to `codex/kev-pin-initial-2026-12-07` and `codex/kev-pin-a1-no-fetch-2026-12-07` ran `foundation`,
  `dependencies` and `skeleton` (push and, with a PR open, pull_request);
- the PR 41 merge (`5fbdb657`) ran the same three on the PR 40 branch, for both push and pull_request;
- no proof workflow ran.

**Every one of those `skeleton` runs downloaded the KEV catalog live** (existing step, see section 3). This is
pre-existing CI behaviour, not a fetch authorized under AUTH-043. It will keep happening on every push until A2b,
or an equivalent change, removes it.

## 2. A2 — proof workflows (`a2-proof-workflows.patch.txt`)

Adds `--kev-pin infra/security/kev-pin.json --kev-json development/evidence/kev-pin-initial-2026-12-07/raw/source-1.bytes`
to `summarize-scan` in `scanner-a2-scan`, `postgres-option-c-scan` and `parser-p2-2-run`, and `--kev-pin` to
`parser-p2-2-run`'s `scan-gate`. (`scan-gate` re-reads the bytes saved beside the summary, so it needs no
`--kev-json`.) `source-1.bytes` is the raw.githubusercontent.com copy, matching the URL the tools record.

**Execution consequence of committing and pushing A2 to a feature branch, or merging it:**
- The three edited workflows do **not** run: their only trigger is a push to a consumed reserved ref, and none of
  them has a PR or dispatch trigger.
- The push itself does run `foundation`, `dependencies` and the **unchanged** `skeleton`, including its existing live
  KEV download, and the pull_request versions when a PR is open or updated.
- `postgres-candidate` does not run, because the patch touches no path in its filter.

So "edit only, the edited workflows do not run" holds for A2. "The push runs nothing" does **not** hold.

**Limits:**
- A2 is dormant. Using it needs a new reserved ref, and therefore an edit to the `branches:` filter. That edit plus
  its push is itself an activation and needs its own authorization.
- The evidence path is per pin, so each refresh must update these lines. The alternative is a stable copy at a fixed
  path, which duplicates about 1.9 MB per pin.

## 3. A2b — skeleton (`a2b-skeleton.patch.txt`)

Replaces the live download with `cp development/evidence/kev-pin-initial-2026-12-07/raw/source-1.bytes
work/f2-security/kev.json`, and sets `SEBAVERSE_KEV_PIN: infra/security/kev-pin.json` on the policy step only. The
setting is per step, so it does not reach the PostgreSQL smoke step, which calls `check_reports.evaluate()` without
arguments.

**Execution consequence: A2b cannot be "edit only".**
- `skeleton.yml` runs on every push and pull_request, using the workflow file from that commit. The push that adds
  A2b therefore immediately runs the patched `skeleton` on that branch, and on the PR when one is open.
- Every later push or PR update on any branch that contains the commit does the same, including the PR 40 branch
  after a merge.
- Approving A2b means approving those CI runs.

**Effects:**
- (+) Removes the existing per-push live KEV download. CI then uses only the reviewed, pinned bytes.
- (−) `check_reports.py` verifies the supplied pin, so every `skeleton` run on those branches fails closed:
  - with `kev_pin_expired` from 2026-12-14T11:21:00Z;
  - or earlier if the 30-day `dateReleased` check fires (2027-01-03 for this catalog, which is later than expiry).

  CI is then red until an authorized refresh lands. A failed or missed refresh blocks unrelated work.
- The proof gates' 7-day `dateReleased` limit does not apply in `check_reports`. Its stricter date (2026-12-11)
  affects only the proof tools.

## 4. Decision requested (one at a time)

1. **A2:** commit the proof-workflow patch (dormant; the push runs the standard CI with its existing KEV download)?
2. **A2b:** commit the skeleton patch? This is an activation: it runs immediately and on every later push. It also
   ties all CI on affected branches to the 7-day refresh cadence.
3. Whether to stop the existing `skeleton` live KEV download by a different route if A2b is declined. Options: drop
   the KEV download and the KEV check from synthetic-ci, or keep it as the documented status quo.

## 5. Applied under AUTH-045 (7 December 2026) and effective expiry per consumer

The founder authorized implementing A2 and A2b together, with A1 as their prerequisite, and authorized the ordinary
`foundation`, `dependencies` and `skeleton` runs this push and its PR updates cause. Applied changes:
- A2 is applied exactly as `a2-proof-workflows.patch.txt`.
- A2b is applied as **`a2b-skeleton-v2.patch.txt`**, which differs from the first `a2b-skeleton.patch.txt` (kept as
  reviewed). The independent pre-push review found a **blocking defect** in the first version.
  - The policy step binds the pin file into `preuse-result.json` `input_hashes`.
  - The PostgreSQL smoke step's `verify_preuse` re-runs `evaluate()` and requires identical `input_hashes`.
  - With the pin only on the policy step, the smoke step would have failed on the first push.
  - v2 sets the same step-level `SEBAVERSE_KEV_PIN` on the smoke step. This is guarded by `WorkflowGuards` (pin on
    exactly those two steps, never job-wide) and by the replay regression test
    `test_smoke_replay_needs_the_same_kev_pin_env_as_the_policy_step` in `test_security_reports.py`.
  - Section 3's statement that the pin "does not reach the PostgreSQL smoke step" is superseded by v2.
- `on:` blocks are unchanged.
- No consumed trigger ref was touched.

Guard tests: `tools/tests/test_kev_consumers.py`.
- They require that no workflow names a KEV URL and that `skeleton.yml` has no `urlopen`, cisagov, curl or wget KEV
  download.
- Every `summarize-scan` and the parser `scan-gate` must pass `--kev-pin infra/security/kev-pin.json`, and every
  `--kev-json` or `cp` source must hash to the pin.
- `SEBAVERSE_KEV_PIN` must be set on exactly the policy and smoke steps (step-level, not job-wide).
- The reserved triggers must be exactly as listed.
- Mutation checks: reverting A2b, or dropping `--kev-json`, fails these tests.

**Effective acceptance end (resolves the 11 versus 14 December records).** Both dates are correct; they belong to
different consumers. No check was weakened.

| Consumer | Checks applied | Accepts the committed pin until | Then refuses with |
|---|---|---|---|
| Proof `summarize-scan` (scanner_alpine, postgres_option_c, parser_debian) | pin digest; `fetched_at` ≤ 7 d; `dateReleased` ≤ 7 d; pin expiry | **2026-12-11T18:49:17.5459Z** (dateReleased + 7 d) | `dateReleased is stale` |
| Parser `scan-gate` (re-verifies the saved record and bytes) | same as above | **2026-12-11T18:49:17.5459Z** | `dateReleased is stale` |
| F2 `check_reports.py` in `skeleton` (A2b; policy step and the smoke step's replay) | pin digest and parse; pin expiry; `dateReleased` ≤ 30 d | **2026-12-14T11:21:00Z** (`pin_expires_at`; the 30-day limit would be 2027-01-03) | `kev_pin_expired` |
| Refresh review (`load_kev_pin`, `review_pin_change`) | no clock | not time-limited | — |

Probed with the real pin and bytes at ±1 µs around each boundary, offline. This is locked in by
`EffectiveExpiry` in `test_kev_consumers.py`, which derives the boundaries from the pin. **Consequence:** from
2026-12-14T11:21:00Z, every `skeleton` run on any branch containing A2b fails until an authorized refresh lands. The
proof consumers already refuse from 2026-12-11T18:49Z.

**The CI is not network-free.** `skeleton` no longer downloads KEV, but it still uses the network for:
- checkout and the setup actions (Python, Node, uv);
- `npm install` and `uv sync` from their registries;
- `apt-get update`;
- `tools/security/download_ci_native.py`;
- Grype's vulnerability database;
- `playwright install` (Chromium);
- the artifact upload.

`foundation` and `dependencies` also install packages. Only the KEV download was removed.

