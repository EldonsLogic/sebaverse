"""Manual, source-free cgroup-v2 mechanics experiment; NOT hostile containment.

Import is inert. Kernel execution requires the separately authorized transient unit.
DEV-010 R040/R046: receipts prove only authored fixture teardown mechanics.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import select
import signal
import subprocess
import time


CONTROLS = frozenset(("cgroup.type", "cgroup.kill", "cgroup.events", "cgroup.procs",
                      "cgroup.controllers", "cgroup.subtree_control", "pids.max"))
LIMIT = 4096
OUTPUT = Path("work/cgroup-teardown-proof")


class _FixtureTrigger(Exception):
    """A deliberate test transition, never an operating-system error."""


def validate_unit(unit):
    if not isinstance(unit, str) or not re.fullmatch(
            r"sebaverse-cgroup-proof-[0-9]{1,20}-[0-9]{1,6}\.service", unit):
        raise ValueError("invalid unit")
    return unit


def parse_membership(text, unit):
    validate_unit(unit)
    if not isinstance(text, str) or len(text) > LIMIT:
        raise ValueError("invalid membership")
    lines = text.splitlines()
    if len(lines) != 1 or not lines[0].startswith("0::/"):
        raise ValueError("unified membership required")
    parts = tuple(lines[0][4:].split("/"))
    if (len(parts) < 2 or parts[-2:] != (unit, "supervisor") or
            any(not re.fullmatch(r"[A-Za-z0-9_.:@\\-]+", p) or p in (".", "..")
                for p in parts) or parts.count(unit) != 1):
        raise ValueError("wrong delegation")
    return parts


def parse_events(text):
    if not isinstance(text, str) or not text or len(text) > LIMIT:
        raise ValueError("invalid events")
    result = {}
    for line in text.splitlines():
        fields = line.split(" ")
        if (len(fields) != 2 or not re.fullmatch(r"[a-z_]+", fields[0]) or
                not re.fullmatch(r"[0-9]{1,20}", fields[1]) or fields[0] in result):
            raise ValueError("malformed events")
        result[fields[0]] = int(fields[1])
    if result.get("populated") not in (0, 1):
        raise ValueError("missing or invalid populated")
    return result


def parse_mountinfo(text):
    if not isinstance(text, str) or len(text) > 1024 * 1024:
        raise ValueError("invalid mountinfo")
    found = []
    for line in text.splitlines():
        fields = line.split()
        if "-" not in fields:
            raise ValueError("malformed mountinfo")
        sep = fields.index("-")
        if sep < 6 or len(fields) != sep + 4:
            raise ValueError("malformed mountinfo")
        if fields[sep + 1] == "cgroup2":
            if fields[3] != "/" or fields[4] != "/sys/fs/cgroup":
                raise ValueError("unexpected cgroup2 mount")
            found.append(fields[4])
        elif fields[4] == "/sys/fs/cgroup":
            raise ValueError("wrong cgroup filesystem")
    if found != ["/sys/fs/cgroup"]:
        raise ValueError("single cgroup2 mount required")
    return ("sys", "fs", "cgroup")


def read_control(fd, name):
    if name not in CONTROLS:
        raise ValueError("unknown control")
    opened = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
    try:
        data = os.read(opened, LIMIT + 1)
        if len(data) > LIMIT:
            raise RuntimeError("control too large")
        return data.decode("ascii", "strict")
    finally:
        os.close(opened)


def write_control(fd, name, value):
    if name not in CONTROLS or not isinstance(value, str) or len(value) > 128:
        raise ValueError("invalid control write")
    opened = os.open(name, os.O_WRONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
    try:
        data = value.encode("ascii", "strict")
        if os.write(opened, data) != len(data):
            raise RuntimeError("partial control write")
    finally:
        os.close(opened)


def _directory(name, parent=None):
    return os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW |
                   os.O_CLOEXEC, dir_fd=parent)


def preflight(unit):
    """Read-only checks; returned directory descriptors belong to the caller."""
    validate_unit(unit)
    if platform.system() != "Linux" or os.geteuid() == 0:
        raise RuntimeError("non-root Linux required")
    parse_mountinfo(Path("/proc/self/mountinfo").read_text())
    parts = parse_membership(Path("/proc/self/cgroup").read_text(), unit)
    fd = _directory("/")
    parent = None
    try:
        route = ("sys", "fs", "cgroup") + parts
        for index, part in enumerate(route):
            next_fd = _directory(part, fd)
            if index == len(route) - 1:
                parent = fd
            else:
                os.close(fd)
            fd = next_fd
        if any(os.fstat(item).st_uid != os.geteuid() for item in (parent, fd)):
            raise RuntimeError("delegation owner mismatch")
        if any(read_control(item, "cgroup.type").strip() != "domain"
               for item in (parent, fd)):
            raise RuntimeError("domain required")
        if "pids" not in read_control(parent, "cgroup.controllers").split():
            raise RuntimeError("pids unavailable")
        for name in ("cgroup.procs", "cgroup.events"):
            read_control(parent, name)
        # Unit root is never a kill target. Its kill interface need not be
        # delegated; each exclusively created job probes its own interface.
        version = subprocess.run(["systemctl", "--version"], check=True,
                                 capture_output=True, timeout=2).stdout
        match = re.match(rb"systemd ([0-9]{1,5})\b", version)
        if not match:
            raise RuntimeError("systemd version unavailable")
        return parent, fd, {"kernel": platform.release()[:128],
                            "systemd": int(match[1]), "membership": list(parts)}
    except BaseException:
        os.close(fd)
        if parent is not None:
            os.close(parent)
        raise


def _until(predicate, seconds=5):
    deadline = time.monotonic() + seconds
    while not predicate():
        if time.monotonic() >= deadline:
            raise RuntimeError("deadline exceeded")
        time.sleep(0.01)


def _members(fd):
    text = read_control(fd, "cgroup.procs")
    if any(not re.fullmatch(r"[1-9][0-9]{0,9}", p) for p in text.splitlines()):
        raise RuntimeError("invalid process membership")
    return set(map(int, text.splitlines()))


class Job:
    def __init__(self, root):
        self.root, self.name = root, "job-" + os.urandom(16).hex()
        self.fd = self.pid = self.start = self.ready = None
        self.started = False
        os.mkdir(self.name, mode=0o700, dir_fd=root)
        try:
            self.fd = _directory(self.name, root)
            if os.fstat(self.fd).st_uid != os.geteuid():
                raise RuntimeError("job owner mismatch")
            if read_control(self.fd, "cgroup.type").strip() != "domain":
                raise RuntimeError("job domain required")
            write_control(self.fd, "pids.max", "8")
            if read_control(self.fd, "pids.max").strip() != "8":
                raise RuntimeError("pids limit mismatch")
            parse_events(read_control(self.fd, "cgroup.events"))
            _members(self.fd)
            probe = os.open("cgroup.kill", os.O_WRONLY | os.O_NOFOLLOW, dir_fd=self.fd)
            os.close(probe)
        except BaseException:
            self.cleanup()
            raise

    def spawn(self, mode):
        start_r, self.start = os.pipe()
        try:
            self.ready, ready_w = os.pipe()
        except BaseException:
            start_w, self.start = self.start, None
            for opened in (start_r, start_w):
                try:
                    os.close(opened)
                except BaseException:
                    pass  # Setup already failed; never retry an ambiguous FD.
            raise
        try:
            self.pid = os.fork()
        except BaseException:
            start_w, ready_r = self.start, self.ready
            self.start = self.ready = None
            for opened in (start_r, start_w, ready_r, ready_w):
                try:
                    os.close(opened)
                except BaseException:
                    pass
            raise
        if self.pid == 0:
            try:
                # Fixtures inherit only their two protocol descriptors.
                keep = sorted((start_r, ready_w))
                for lo, hi in zip([0] + [p + 1 for p in keep], keep + [1048576]):
                    os.closerange(lo, hi)
                signal.signal(signal.SIGALRM, signal.SIG_DFL)
                signal.alarm(15)
                if os.read(start_r, 1) != b"S":
                    os._exit(2)
                os.close(start_r)
                if mode == "sibling":
                    os.write(ready_w, b"R\n")
                else:
                    grandchild = os.fork()
                    if grandchild == 0:
                        signal.alarm(15)
                        os.setsid()
                        signal.signal(signal.SIGTERM, signal.SIG_IGN)
                        os.write(ready_w, b"G\n")
                    else:
                        os.write(ready_w, ("P %d\n" % grandchild).encode("ascii"))
                        if mode == "direct_exit":
                            os._exit(0)
                while True:
                    signal.pause()
            except BaseException:
                os._exit(3)
        os.close(start_r)
        os.close(ready_w)
        write_control(self.fd, "cgroup.procs", str(self.pid))
        if _members(self.fd) != {self.pid}:
            raise RuntimeError("bootstrap membership mismatch")
        # Mark first: an uncertain/partial start must use recursive teardown.
        self.started = True
        if os.write(self.start, b"S") != 1:
            raise RuntimeError("start failed")
        os.close(self.start)
        self.start = None
        data = b""
        deadline = time.monotonic() + 3
        while (b"R\n" not in data if mode == "sibling" else
               not (b"G\n" in data and re.search(rb"P ([0-9]+)\n", data))):
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not select.select([self.ready], [], [], remaining)[0]:
                raise RuntimeError("fixture readiness timeout")
            chunk = os.read(self.ready, 128)
            if not chunk or len(data) + len(chunk) > 128:
                raise RuntimeError("fixture readiness invalid")
            data += chunk
        if mode != "sibling":
            descendant = int(re.search(rb"P ([0-9]+)\n", data)[1])
            expected = {descendant} if mode == "direct_exit" else {self.pid, descendant}
            _until(lambda: _members(self.fd) == expected)
        elif _members(self.fd) != {self.pid}:
            raise RuntimeError("sibling membership mismatch")

    def cleanup(self):
        for name in ("start", "ready"):
            opened = getattr(self, name)
            if opened is not None:
                os.close(opened)
                setattr(self, name, None)
        if self.fd is not None:
            if self.started:
                write_control(self.fd, "cgroup.kill", "1")
            elif self.pid is not None:
                os.kill(self.pid, signal.SIGKILL)
            _until(lambda: parse_events(read_control(self.fd, "cgroup.events"))["populated"] == 0)
        if self.pid is not None:
            reaped = []
            def reap():
                pid, status = os.waitpid(self.pid, os.WNOHANG)
                if pid:
                    reaped.append(status)
                return bool(reaped)
            _until(reap)
            self.pid = None
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
        os.rmdir(self.name, dir_fd=self.root)


def run(unit):
    root, supervisor, metadata = preflight(unit)
    enabled = False
    sibling = None
    results = []
    try:
        if "pids" not in read_control(root, "cgroup.subtree_control").split():
            write_control(root, "cgroup.subtree_control", "+pids")
            enabled = True
        if "pids" not in read_control(root, "cgroup.subtree_control").split():
            raise RuntimeError("pids delegation failed")
        sibling = Job(root)
        sibling.spawn("sibling")
        for case in ("normal", "direct_exit", "cancellation", "timeout"):
            job = Job(root)
            try:
                job.spawn(case)
                if case == "direct_exit":
                    # Prove direct reaping precedes killing the surviving descendant.
                    _until(lambda: os.waitpid(job.pid, os.WNOHANG)[0] == job.pid)
                    job.pid = None
                    if parse_events(read_control(job.fd, "cgroup.events"))["populated"] != 1:
                        raise RuntimeError("descendant did not survive")
                if case == "cancellation":
                    raise _FixtureTrigger("cancellation")
                if case == "timeout":
                    deadline = time.monotonic() + 0.1
                    while time.monotonic() < deadline:
                        time.sleep(0.01)
                    raise _FixtureTrigger("timeout")
            except _FixtureTrigger as trigger:
                if trigger.args != (case,):
                    raise
            finally:
                job.cleanup()
            if _members(sibling.fd) != {sibling.pid}:
                raise RuntimeError("sibling affected")
            os.kill(sibling.pid, 0)
            results.append({"case": case, "membership": True, "populated_zero": True,
                            "direct_reaped": True, "removed": True, "sibling_alive": True})
        sibling.cleanup()
        sibling = None
        return {"status": "passed", "metadata": metadata, "cases": results,
                "sibling_cleanup": True}
    finally:
        try:
            if sibling is not None:
                sibling.cleanup()
            if enabled:
                write_control(root, "cgroup.subtree_control", "-pids")
        finally:
            os.close(supervisor)
            os.close(root)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--unit", required=True, type=validate_unit)
    parser.add_argument("--receipt", required=True)
    args = parser.parse_args(argv)
    output = OUTPUT.resolve(strict=True)
    receipt = Path(args.receipt)
    if receipt.parent.resolve(strict=True) != output or receipt.name != "receipt.json":
        parser.error("receipt must be work/cgroup-teardown-proof/receipt.json")
    descriptor = os.open(receipt, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    result = {"status": "failed", "cases": [], "sibling_cleanup": False}
    try:
        result = run(args.unit)
    except (Exception, KeyboardInterrupt):
        pass  # Deliberately exclude arbitrary OS errors/environment from receipts.
    finally:
        result["source_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
        with os.fdopen(descriptor, "w") as stream:
            json.dump(result, stream, sort_keys=True)
            stream.write("\n")
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
