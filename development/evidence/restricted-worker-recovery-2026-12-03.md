# Restricted worker Linux experiment — bounded mechanics accepted (`47100323047`)

3 December 2026 · DEV-010 R040/R046 · Authority: `U42` / `AUTH-026` (consumed; one attempt only).

- **Run:** https://github.com/EldonsLogic/sebaverse/actions/runs/47100323047 (job `144232059155`, `ubuntu-24.04`, attempt `1`, conclusion: **`success`**, 28 s)
- **Exact source:** `7693448de4dd5456699411c6cdf0911779dcac3a` on `codex/worker-proof-authorized-20261203-r2` (pushed once after recording `U42`/`AUTH-026` in `43775a1194bdf07ae34d0eb82f9f6eabf071fec5`)
- **Independent verdict:** **`ACCEPTED_FOR_BOUNDED_AUTHORED_WORKER_COMPOSITION_MECHANICS_ONLY`** ([restricted-worker-recovery-kernel-review-2026-12-03.json](restricted-worker-recovery-kernel-review-2026-12-03.json))
- **Artifact:** ID `15715722379` (`restricted-worker-composition-proof`, 1333 bytes, zip SHA-256 `7aec9363637dd54290830f9eaa999f91f6eeefed44687d7247b376c641340c8f`), containing `receipt.json` (SHA-256 `73047912de2cab757cbdded651b0521fcda4a7f39ff81dfa0a0a8e689ed00549`), preserved under [restricted-worker-recovery-2026-12-03/](restricted-worker-recovery-2026-12-03/).

## Attempt 1 failure vs. Attempt 2 resolution

- **What failed in `AUTH-025` run `47097980350`:** Although the non-root controller completed internally, `.github/workflows/restricted-worker-proof.yml` `cleanup()` called `systemctl show` directly on `.slice` units without a `busctl GetUnit` absence guard. In `systemd 255`, querying an already-removed `.slice` via `systemctl show` implicitly loaded it (`LoadState=loaded`, `Description=Slice /<stem>`), failing the ownership marker check and exiting with code 1 silently.
- **How `7693448de4dd5456699411c6cdf0911779dcac3a` resolved it:** Guarded `systemctl show` in `cleanup()` with `/usr/bin/busctl --system --timeout=3s call org.freedesktop.systemd1 /org/freedesktop/systemd1 org.freedesktop.systemd1.Manager GetUnit s "$unit"` (matching `Manager.absent()`), added concise non-secret stderr reason codes on failure paths, and added 4 portable regression tests (`36/36` pass). In run `47100323047`, Step 3 completed cleanly with exit code `0` and zero `cleanup:` stderr errors.

## Isolation and composition checks that actually passed

Observed on Ubuntu 24.04 (`kernel 7.0.0-1020-azure`, `systemd 255 (255.4-1ubuntu8.19)`, `/usr/bin/python3.12` `3.12.3`), with all 4 reviewed hashes and all 11 staged hashes verified against `7693448de4dd5456699411c6cdf0911779dcac3a`:

- **Distinct non-root `DynamicUser` identities:** sibling (`62473`), `normal` (`64607`), `direct_exit` (`61505`), `cancellation` (`63812`), and `timeout` (`63427`), all with `uid != supervisor_uid` and `gid != supervisor_gid`, launched with Python `-I -S -B` and stdlib-only `sys.path`.
- **Authenticated `fd 0` source handoff:** `AF_UNIX` `SOCK_DGRAM` with `SO_PASSCRED=1`, peer credentials verified against supervisor `(pid, uid, gid)`, `SCM_RIGHTS` sealed source FD verified read-only (`mode 0o400`, `supervisor_uid`, non-inheritable) and matching expected SHA-256 via `os.pread`.
- **Pre-transfer and post-transfer denials (re-checked in `setsid` descendant for `direct_exit`):**
  - Only standard FDs `{0, 1, 2}` inherited (no leaked source FD).
  - Denied `O_RDONLY` on `$stage/canary`, `O_WRONLY` on `$stage/restricted_worker_child.py`, and `O_RDONLY` on `/proc/<supervisor_pid>/fd/<source_fd>`.
  - Denied `O_WRONLY` on `cgroup.procs`, `cgroup.kill`, and `cgroup.subtree_control` for own service cgroup, own parent slice, and sibling service cgroup.
  - Denied `unshare(CLONE_NEWUSER | CLONE_NEWNS)`, `setns`, and `mount("tmpfs", ...)`.
  - Denied non-blocking `AF_UNIX` `connect()` to `/run/systemd/private` and `/run/dbus/system_bus_socket`, and denied new `AF_INET`/`AF_INET6` sockets.
  - Denied `os.pwrite`, `os.fchmod`, `/proc/self/fd/<fd>` reopen (`O_RDONLY`/`O_RDWR`), and `fcntl(F_SETFL)` write elevation on the transferred source FD.
- **Lifecycle and teardown:** All 4 cases (`normal`, `direct_exit` with forked `setsid` descendant, `cancellation` with `SIGTERM` ignored, `timeout` with `SIGTERM` ignored) and final `sibling_cleanup` verified `launcher_reaped: true`, `recursive_populated_zero: true`, `slice_removed: true`, and `unaffected_sibling: true`.

## Explicit limits

This is bounded authored-fixture mechanics evidence only. It does **not** establish hostile native parser confinement, live authorization/revocation/readability cutoffs, controller-loss recovery, scanner (`R040`) or native Arabic/bilingual PDF/OCR (`R039`) qualification, database pre-use hold clearance, held-PR merge readiness, or F3 phase exit. All three consumed execution refs (`codex/cgroup-proof-authorized-20261202`, `codex/worker-proof-authorized-20261203`, `codex/worker-proof-authorized-20261203-r2`) remain frozen; no rerun is authorized.
