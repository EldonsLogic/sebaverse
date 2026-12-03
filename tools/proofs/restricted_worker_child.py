"""Original synthetic worker fixture for the separately authorized DEV-010 proof."""
import ctypes
import errno
import fcntl
import hashlib
import os
from pathlib import Path
import re
import signal
import socket
import stat
import sys
import time


MANAGER_SOCKETS = ("/run/systemd/private", "/run/dbus/system_bus_socket")
DENIED = frozenset((errno.EACCES, errno.EPERM, errno.EROFS))


def require(condition):
    if not condition:
        raise ValueError("fixture_check_failed")


def denied(operation, errors=DENIED):
    try:
        operation()
    except OSError as exc:
        require(exc.errno in errors)
    else:
        raise ValueError("fixture_denial_missing")


def denied_open(path, flags, errors=DENIED):
    def attempt():
        # No create, truncate or write even if the attempted open succeeds.
        fd = os.open(path, flags | os.O_CLOEXEC)
        os.close(fd)
    denied(attempt, errors)


def _denied_namespaces_and_mount():
    # Only self, with the service's requested private mount namespace.
    libc = ctypes.CDLL(None, use_errno=True)

    def invoke(function, *args):
        if function(*args) == -1:
            raise OSError(ctypes.get_errno(), "fixture_probe")
    clone_newuser, clone_newns = 0x10000000, 0x00020000
    denied(lambda: invoke(libc.unshare, clone_newuser | clone_newns))
    namespace = os.open("/proc/self/ns/mnt", os.O_RDONLY | os.O_CLOEXEC)
    try:
        denied(lambda: invoke(libc.setns, namespace, clone_newns))
    finally:
        os.close(namespace)
    denied(lambda: invoke(libc.mount, b"tmpfs", b"/tmp", b"tmpfs", ctypes.c_ulong(0), None))


def _deny_manager_and_ip():
    for path in MANAGER_SOCKETS:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
            # No manager protocol or data is sent.
            probe.setblocking(False)
            denied(lambda: probe.connect(path), DENIED | {errno.ENOENT, errno.ENOTSOCK})
    for family in (socket.AF_INET, socket.AF_INET6):
        def attempt():
            with socket.socket(family, socket.SOCK_DGRAM):
                pass
        denied(attempt, DENIED | {errno.EAFNOSUPPORT})


def _pre_transfer(stage, username, role, supervisor_pid, source_fd, identity):
    observed = set()
    with os.scandir("/proc/self/fd") as entries:
        for index, entry in enumerate(entries):
            require(index < 64 and entry.name.isdecimal())
            descriptor = int(entry.name)
            observed.add(descriptor)
            info = os.fstat(descriptor)
            require((info.st_dev, info.st_ino) != (identity.device, identity.inode))
    require({0, 1, 2} <= observed and len(observed) == 4)
    inspection_fd, = observed - {0, 1, 2}
    denied(lambda: os.fstat(inspection_fd), {errno.EBADF})
    denied_open(stage / "canary", os.O_RDONLY)
    denied_open(stage / "restricted_worker_child.py", os.O_WRONLY)
    cgroup = Path("/sys/fs/cgroup") / f"{username}.slice" / f"{username}.service"
    scopes = [cgroup, cgroup.parent]
    if role != "s":
        sibling = username[:-1] + "s"
        scopes.append(cgroup.parent.parent / f"{sibling}.slice" / f"{sibling}.service")
    for directory in scopes:
        for name in ("cgroup.procs", "cgroup.kill", "cgroup.subtree_control"):
            path = directory / name
            require(stat.S_ISREG(path.stat().st_mode))
            denied_open(path, os.O_WRONLY)
    denied_open(f"/proc/{supervisor_pid}/fd/{source_fd}", os.O_RDONLY, DENIED | {errno.ENOENT})
    _denied_namespaces_and_mount()
    _deny_manager_and_ip()


def _post_transfer(fd, identity, supervisor_uid):
    source = os.fstat(fd)
    require(source.st_uid == supervisor_uid and stat.S_IMODE(source.st_mode) == 0o400
            and not os.get_inheritable(fd))
    denied(lambda: os.pwrite(fd, b"X", 0), {errno.EBADF, errno.EPERM})
    denied(lambda: os.fchmod(fd, 0o600))
    for access in (os.O_RDONLY, os.O_RDWR):
        denied_open(f"/proc/self/fd/{fd}", access)
    flags = fcntl.fcntl(fd, fcntl.F_GETFL)
    fcntl.fcntl(fd, fcntl.F_SETFL, flags | os.O_RDWR)
    require(fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE == os.O_RDONLY)
    require(hashlib.sha256(os.pread(fd, identity.byte_count, 0)).hexdigest() == identity.sha256)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    require(len(args) == 10 and sys.platform == "linux" and sys.flags.isolated
            and sys.flags.no_site and sys.dont_write_bytecode
            and sys.executable == "/usr/bin/python3")
    username, role, *details, digest = args
    match = re.fullmatch(r"sbw([1-9][0-9]{0,19})x([1-9][0-9]{0,5})([sndct])", username)
    require(match is not None and match[3] == role)
    require(all(re.fullmatch(r"[0-9]{1,20}", value) for value in details)
            and re.fullmatch(r"[0-9a-f]{64}", digest))
    supervisor_pid, uid, gid, source_fd, device, inode, count = map(int, details)
    require(0 < count <= 1024 and 0 < os.getuid() != uid and 0 < os.getgid() != gid)
    stage = Path(f"/run/sebaverse-worker-proof-{match[1]}-{match[2]}")
    require(Path(__file__) == stage / "restricted_worker_child.py")
    version = f"python{sys.version_info.major}.{sys.version_info.minor}"
    require(sys.path == [f"/usr/lib/{version.replace('.', '')}.zip", f"/usr/lib/{version}",
                         f"/usr/lib/{version}/lib-dynload"])
    sys.path.extend([str(stage), str(stage / "backend")])
    from workers.parser import source_channel as api

    def deadline(seconds=8):
        return time.monotonic_ns() + seconds * 1_000_000_000

    supervisor = api.PeerCredentials(supervisor_pid, uid, gid)
    identity = api.SourceIdentity(device, inode, count, digest)
    signal.alarm(110 if role == "s" else 28)
    # Reconstruct only from inherited FD0. A pipe, PTY or relay fails here.
    with socket.socket(fileno=0) as channel:
        require(channel.family == socket.AF_UNIX
                and channel.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) == socket.SOCK_DGRAM
                and channel.getsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED) == 1)
        os.set_inheritable(0, False)

        def send(marker):
            api._send(channel, marker, [], deadline())

        def receive(marker, seconds=8):
            acquired = []
            try:
                api._receive(channel, marker, 0, supervisor, deadline(seconds), acquired)
            finally:
                require(api._close_descriptors(*acquired))

        _pre_transfer(stage, username, role, supervisor_pid, source_fd, identity)
        if role in ("c", "d", "t"):
            # The held fixtures exercise bounded manager escalation.
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
        send(b"PRE1")
        receive(b"REL1", 24 if role == "s" else 8)
        with api.receive_source(channel, identity, peer=supervisor, deadline_ns=deadline()) as source:
            fd = source.fileno()
            _post_transfer(fd, identity, uid)
            send(b"GOT1")
            if role == "s":
                for _ in range(4):
                    receive(b"PNG1", 65)
                    send(b"PON1")
            elif role == "n":
                receive(b"EXT1")
                return 0
            elif role == "d":
                receive(b"FRK1")
                if os.fork() != 0:
                    os._exit(0)
                os.setsid()
                signal.alarm(22)
                _post_transfer(fd, identity, uid)
                send(b"DES1")
            while True:
                signal.pause()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        raise SystemExit(1) from None
