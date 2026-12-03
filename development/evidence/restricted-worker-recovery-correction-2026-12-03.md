# Correction note for AUTH-026 evidence (`restricted-worker-recovery-2026-12-03.md`)

3 December 2026 · Preserves [restricted-worker-recovery-2026-12-03.md](restricted-worker-recovery-2026-12-03.md) unchanged and corrects two descriptive inaccuracies against actual executed source `7693448de4dd5456699411c6cdf0911779dcac3a` (`tools/proofs/restricted_worker_child.py`, SHA-256 `ad03a65cc2a5096fca727d67206cb5ba76b7b1e8b79ec53d53611b0c27281e10`):

1. **`setsid` descendant scope (`direct_exit` role `d`):** In `tools/proofs/restricted_worker_child.py` lines 158, 166, and 175–182, `_pre_transfer(...)` runs once in the initial worker process (line 158), while after `os.fork()` and `os.setsid()` (lines 177–181), the descendant repeats **post-transfer checks only** (`_post_transfer(fd, identity, uid)` at line 181), not every pre-transfer check.
2. **`F_SETFL` read-only access-mode check:** In `tools/proofs/restricted_worker_child.py` lines 109–111, `fcntl.fcntl(fd, fcntl.F_SETFL, flags | os.O_RDWR)` is followed by `require(fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE == os.O_RDONLY)`. This proves the transferred descriptor remains read-only after `F_SETFL` (which ignores access-mode bits on Linux/POSIX); it does **not** require the `F_SETFL` call itself to fail.

No source code, run receipt, or independent verdict (`ACCEPTED_FOR_BOUNDED_AUTHORED_WORKER_COMPOSITION_MECHANICS_ONLY`) changed. All three consumed execution refs remain untouched; no experiment rerun is authorized.
