"""DEV-010 R040/R046 fixture for DynamicUser, FD0 and manager teardown.

Import runs no experiment. Manager execution needs separate authorization.
"""
import argparse
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import select
import signal
import stat
import subprocess
import sys
import time


PYTHON = "/usr/bin/python3"
CGROUP = Path("/sys/fs/cgroup")
CHILD = "restricted_worker_child.py"
CLOSURE = (
    CHILD,
    "workers/parser/source_channel.py",
    "workers/parser/sealed_source.py",
    "workers/parser/release_gate.py",
    "workers/parser/keyless_transport.py",
    "workers/parser/digital_pdf.py",
    "workers/parser/input_transport.py",
    "workers/parser/dispatch_deadline.py",
    "backend/modules/__init__.py",
    "backend/modules/ingestion/__init__.py",
    "backend/modules/ingestion/contracts.py",
)
MANAGER_SOCKETS = ("/run/systemd/private", "/run/dbus/system_bus_socket")
SYNTHETIC = b"%PDF-1.4\n% Sebaverse authored restricted-source fixture\n%%EOF\n"
LIMIT = 16_384
ENVIRONMENT = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8"}


class ProofError(RuntimeError):
    """A fixed, content-free proof failure."""


class _FixtureCancellation(Exception):
    """Explicit synthetic cancellation while an owned worker holds a source."""


def require(condition, code):
    if not condition:
        raise ProofError(code)


def validate_run_id(value):
    require(isinstance(value, str) and re.fullmatch(
        r"[1-9][0-9]{0,19}-[1-9][0-9]{0,5}", value), "invalid_run_id")
    return value


def validate_stage(value, run_id):
    expected = f"/run/sebaverse-worker-proof-{validate_run_id(run_id)}"
    require(isinstance(value, (str, Path)) and str(value) == expected, "invalid_stage")
    return Path(expected)


@dataclass(frozen=True)
class UnitNames:
    run_id: str
    role: str

    def __post_init__(self):
        validate_run_id(self.run_id)
        require(self.role in ("s", "n", "d", "c", "t"), "invalid_role")

    @property
    def user(self):
        return "sbw" + self.run_id.replace("-", "x") + self.role

    @property
    def service(self):
        return self.user + ".service"

    @property
    def slice(self):
        return self.user + ".slice"

    @property
    def slice_path(self):
        return "/" + self.slice

    @property
    def service_path(self):
        return self.slice_path + "/" + self.service

    @property
    def description(self):
        return f"Sebaverse restricted worker fixture {self.user}"


def read_text(path, limit=LIMIT):
    with Path(path).open("rb") as stream:
        data = stream.read(limit + 1)
    require(len(data) <= limit, "observation_too_large")
    return data.decode("ascii", "strict")


def parse_properties(text, expected_keys):
    require(isinstance(text, str) and len(text) <= LIMIT and "\0" not in text, "invalid_properties")
    keys = set(expected_keys)
    result = {}
    for line in text.splitlines():
        key, separator, value = line.partition("=")
        require(separator and key in keys and key not in result, "invalid_properties")
        result[key] = value
    require(result.keys() == keys, "missing_properties")
    return result


def parse_membership(text, names):
    require(text == "0::" + names.service_path + "\n", "invalid_membership")
    return names.service_path


def parse_populated(text):
    require(isinstance(text, str) and 0 < len(text) <= LIMIT, "invalid_events")
    seen = {}
    for line in text.splitlines():
        match = re.fullmatch(r"([a-z_]+) ([0-9]{1,20})", line)
        require(match and match[1] not in seen, "invalid_events")
        seen[match[1]] = match[2]
    require(seen.get("populated") in ("0", "1"), "invalid_events")
    return int(seen["populated"])


def parse_start_time(text, pid):
    require(isinstance(text, str) and len(text) <= LIMIT, "invalid_proc_stat")
    start, separator, tail = text.rstrip("\n").rpartition(") ")
    fields = tail.split(" ")
    require(separator and start.startswith(f"{pid} (") and len(fields) >= 20
            and re.fullmatch(r"[A-Z]", fields[0])
            and re.fullmatch(r"[1-9][0-9]{0,19}", fields[19]), "invalid_proc_stat")
    return int(fields[19])


def validate_identity(text):
    require(isinstance(text, str) and 0 < len(text) <= LIMIT, "invalid_proc_status")
    caps = ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")
    keys = {"Uid", "Gid", "Groups", "NoNewPrivs", "Seccomp", *caps}
    status = {}
    for line in text.splitlines():
        key, _, value = line.partition(":")
        if key in keys:
            require(key not in status, "invalid_proc_status")
            status[key] = value.split()
    require(status.keys() == keys, "invalid_proc_status")
    ids = []
    for key in ("Uid", "Gid"):
        values = status[key]
        require(len(values) == 4 and len(set(values)) == 1
                and re.fullmatch(r"[1-9][0-9]{0,9}", values[0])
                and int(values[0]) < 2**32 - 1, "invalid_identity")
        ids.append(int(values[0]))
    require(status["Groups"] in ([], [str(ids[1])]), "invalid_groups")
    require(all(status[key] == ["0000000000000000"] for key in caps), "capabilities_present")
    require(status["NoNewPrivs"] == ["1"] and status["Seccomp"] == ["2"], "controls_unset")
    return tuple(ids)


def _protected(path, mode=None):
    info = path.lstat()
    require(info.st_uid == 0 and info.st_gid == 0 and not info.st_mode & 0o022,
            "staging_owner")
    require(stat.S_ISDIR(info.st_mode) if mode is None else
            stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) == mode, "staging_type")


def _protected_route(path):
    for ancestor in reversed(path.parents):
        _protected(ancestor)
    _protected(path)


def _staging(stage):
    _protected_route(stage)
    expected = set(CLOSURE)
    directories = {directory.as_posix() for item in expected
                   for directory in Path(item).parents if directory != Path(".")}
    for directory in (".", *sorted(directories)):
        path = stage / directory
        _protected_route(path)
        prefix = Path(directory)
        names = {Path(item).name for item in expected | directories | {"canary"}
                 if Path(item).parent == prefix}
        count = 0
        with os.scandir(path) as entries:
            for entry in entries:
                count += 1
                require(count <= len(names) and entry.name in names, "staging_extra")
        require(count == len(names), "staging_missing")
    hashes = {}
    for filename in CLOSURE:
        file = stage / filename
        _protected(file, 0o444)
        with file.open("rb") as stream:
            contents = stream.read(256 * 1024 + 1)
        require(len(contents) <= 256 * 1024, "staging_size")
        hashes[filename] = hashlib.sha256(contents).hexdigest()
    canary = (stage / "canary").lstat()
    require(stat.S_ISREG(canary.st_mode) and stat.S_IMODE(canary.st_mode) == 0o400
            and canary.st_uid == os.getuid() and 0 < canary.st_size <= 64, "canary_invalid")
    return hashes


def _preflight(stage):
    require(sys.platform == "linux" and os.getuid() != 0 and os.getuid() == os.geteuid()
            and os.getgid() == os.getegid() and hasattr(os, "pidfd_open"), "linux_nonroot_required")
    require(sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode
            and sys.executable == PYTHON, "isolated_distro_python_required")
    version = f"python{sys.version_info.major}.{sys.version_info.minor}"
    stdlib = Path("/usr/lib") / version
    archives = Path("/usr/lib") / f"{version.replace('.', '')}.zip"
    require(sys.path == [str(archives), str(stdlib), str(stdlib / "lib-dynload")],
            "unexpected_python_path")
    for directory in (stdlib, stdlib / "lib-dynload", Path("/usr/bin")):
        _protected_route(directory)
    require(not os.path.lexists(archives), "unexpected_python_archive")
    interpreter = Path(PYTHON).resolve(strict=True)
    require(interpreter == Path("/usr/bin") / version, "unexpected_interpreter")
    _protected(interpreter, 0o755)
    mounts = read_text("/proc/self/mountinfo", 1024 * 1024)
    entries = [line.split() for line in mounts.splitlines()
               if " - cgroup2 " in line or line.split()[4] == str(CGROUP)]
    require(len(entries) == 1 and entries[0][3:5] == ["/", str(CGROUP)]
            and entries[0][entries[0].index("-") + 1] == "cgroup2", "unified_cgroup_required")
    for path in MANAGER_SOCKETS:
        require(stat.S_ISSOCK(Path(path).stat().st_mode), "manager_socket_missing")
    return _staging(stage)


class Manager:
    systemctl = ("/usr/bin/systemctl", "--system", "--no-pager")
    elevated = ("/usr/bin/sudo", "-n", "--")
    bus = ("/usr/bin/busctl", "--system", "--timeout=3s", "call",
           "org.freedesktop.systemd1", "/org/freedesktop/systemd1",
           "org.freedesktop.systemd1.Manager")

    def call(self, arguments, *, timeout=7):
        try:
            result = subprocess.run(arguments, capture_output=True, close_fds=True,
                                    stdin=subprocess.DEVNULL, timeout=timeout, env=ENVIRONMENT)
        except (OSError, subprocess.TimeoutExpired):
            raise ProofError("manager_call_failed") from None
        require(len(result.stdout) <= LIMIT and len(result.stderr) <= LIMIT, "manager_output_large")
        return result

    def absent(self, name):
        result = self.call([*self.bus, "GetUnit", "s", name])
        if result.returncode == 0:
            return False
        require(result.returncode == 1 and result.stderr.strip() ==
                f"Call failed: Unit {name} not loaded.".encode("ascii"), "unit_lookup_uncertain")
        return True

    def owned(self, name, names, *keys):
        require(name in (names.service, names.slice), "unexpected_unit_name")
        if self.absent(name):
            return None
        keys = ("LoadState", "Description", "Transient", *keys)
        result = self.call([*self.systemctl, "show", "--all",
                            *(f"--property={key}" for key in keys), "--", name])
        state = parse_properties(result.stdout.decode("ascii", "strict"), keys)
        if state["LoadState"] == "not-found":
            return None
        require(result.returncode == 0 and state["LoadState"] == "loaded"
                and state["Description"] == names.description and state["Transient"] == "yes",
                "unit_not_owned")
        return state

    def create_slice(self, names):
        result = self.call([
            *self.elevated, *self.bus, "StartTransientUnit", "ssa(sv)a(sa(sv))",
            names.slice, "fail", "3", "Description", "s", names.description,
            "TasksAccounting", "b", "true", "MemoryAccounting", "b", "true", "0",
        ])
        require(result.returncode == 0, "slice_start_failed")

    def launch(self, names, stdin, command, runtime):
        properties = (
            f"Description={names.description}", f"User={names.user}", "DynamicUser=yes",
            "Delegate=no", "KillMode=control-group", "SendSIGKILL=yes", "TimeoutStopSec=2s",
            "TimeoutStartSec=6s",
            f"RuntimeMaxSec={runtime}s", "ExitType=cgroup", "TasksMax=8", "MemoryMax=96M",
            "CPUQuota=100%", "NoNewPrivileges=yes", "CapabilityBoundingSet=",
            "AmbientCapabilities=", "ProtectControlGroups=yes", "ProtectSystem=strict",
            "ProtectHome=yes", "PrivateDevices=yes", "PrivateNetwork=yes", "PrivateMounts=yes",
            "ProtectProc=invisible", "RestrictAddressFamilies=AF_UNIX", "RestrictNamespaces=yes",
            "SystemCallFilter=~@mount", "SystemCallErrorNumber=EPERM", "WorkingDirectory=/",
            "InaccessiblePaths=" + " ".join(MANAGER_SOCKETS),
            "UnsetEnvironment=LD_PRELOAD LD_AUDIT LD_LIBRARY_PATH PYTHONPATH PYTHONHOME",
        )
        return subprocess.Popen(
            [*self.elevated, "/usr/bin/systemd-run", "--system", "--quiet", "--wait", "--pipe",
             "--service-type=exec", f"--unit={names.service}", f"--slice={names.slice}",
             *(f"--property={item}" for item in properties), "--", *command],
            stdin=stdin, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True,
            start_new_session=True, env=ENVIRONMENT,
        )

    def action(self, verb, name):
        require(verb in ("stop", "reset-failed"), "invalid_manager_action")
        result = self.call([*self.elevated, *self.systemctl, verb, "--", name])
        require(result.returncode == 0, "manager_action_failed")

    def require_new_identity(self, name):
        for database in ("passwd", "group"):
            result = self.call(["/usr/bin/getent", database, name], timeout=3)
            require(result.returncode == 2 and not result.stdout and not result.stderr,
                    "identity_not_absent")


def _wait_for(predicate, seconds, code):
    deadline = time.monotonic() + seconds
    while True:
        value = predicate()
        require(time.monotonic() <= deadline, code)
        if value:
            return value
        time.sleep(0.02)


def _file_absent(path):
    try:
        path.lstat()
    except FileNotFoundError:
        return True
    return False


def _peer(api, pid, names, command):
    path = Path("/proc") / str(pid)
    before = parse_start_time(read_text(path / "stat"), pid)
    uid, gid = validate_identity(read_text(path / "status"))
    parse_membership(read_text(path / "cgroup"), names)
    require(read_text(path / "cmdline") == "\0".join(command) + "\0", "command_mismatch")
    require(parse_start_time(read_text(path / "stat"), pid) == before, "identity_changed")
    require(uid != os.getuid() and gid != os.getgid(), "supervisor_identity")
    return api.PeerCredentials(pid, uid, gid), before


def _exited(pidfd):
    # poll also works when the descriptor number exceeds select FD_SETSIZE.
    watcher = select.poll()
    watcher.register(pidfd, select.POLLIN)
    events = watcher.poll(0)
    if not events:
        return False
    require(not events[0][1] & (select.POLLNVAL | select.POLLERR), "pidfd_poll_failed")
    return bool(events[0][1] & (select.POLLIN | select.POLLHUP))


def _deadline(seconds=5):
    return time.monotonic_ns() + seconds * 1_000_000_000


def _receive_marker(api, channel, marker, peer):
    acquired = []
    try:
        api._receive(channel, marker, 0, peer, _deadline(), acquired)
    finally:
        require(api._close_descriptors(*acquired), "marker_cleanup_failed")


class Worker:
    def __init__(self, manager, names):
        self.manager, self.names = manager, names
        self.slice_dir = CGROUP / names.slice_path[1:]
        self.service_dir = CGROUP / names.service_path[1:]
        self.slice_attempted = self.service_attempted = False
        self.launcher = self.channel = self.pidfd = self.descendant = None
        self.peer = self.start_time = self.command = None

    def _slice_active(self):
        state = self.manager.owned(self.names.slice, self.names, "ActiveState", "ControlGroup")
        require(state is not None and state["ActiveState"] in ("active", "activating"),
                "slice_inactive")
        if state["ActiveState"] == "activating":
            return False
        require(state["ControlGroup"] == self.names.slice_path, "slice_cgroup_mismatch")
        return True

    def _main_pid(self):
        expected = {"ControlGroup": self.names.service_path, "DynamicUser": "yes",
                    "User": self.names.user, "Delegate": "no", "KillMode": "control-group",
                    "SendSIGKILL": "yes", "TimeoutStopUSec": "2s", "ExitType": "cgroup",
                    "TasksMax": "8", "MemoryMax": str(96 * 1024 * 1024)}
        state = self.manager.owned(self.names.service, self.names, "MainPID", "ActiveState", *expected)
        if state is None or state["MainPID"] == "0" or state["ActiveState"] != "active":
            require(self.launcher.poll() is None, "launcher_exited")
            return 0
        require(all(state[key] == value for key, value in expected.items()), "unit_controls_mismatch")
        require(re.fullmatch(r"[1-9][0-9]{0,9}", state["MainPID"]), "invalid_main_pid")
        return int(state["MainPID"])

    def members(self):
        members = read_text(self.service_dir / "cgroup.procs").splitlines()
        require(len(members) <= 8 and len(members) == len(set(members))
                and all(re.fullmatch(r"[1-9][0-9]{0,9}", value) for value in members),
                "invalid_members")
        return set(map(int, members))

    def active(self, api):
        require(self._slice_active() and self.members() == {self.peer.pid}
                and parse_populated(read_text(self.slice_dir / "cgroup.events")) == 1
                and not _exited(self.pidfd), "worker_not_live")
        current = _peer(api, self.peer.pid, self.names, self.command)
        state = self.manager.owned(self.names.service, self.names, "ActiveState", "MainPID")
        require(current == (self.peer, self.start_time) and state is not None
                and state["ActiveState"] == "active" and state["MainPID"] == str(self.peer.pid)
                and not _exited(self.pidfd), "worker_identity_changed")
        return self.peer

    def start(self, api, stage, source_fd, identity):
        self.manager.require_new_identity(self.names.user)
        require(self.manager.absent(self.names.slice) and self.manager.absent(self.names.service)
                and _file_absent(self.slice_dir), "existing_unit")
        supervisor = read_text("/proc/self/cgroup").strip()
        require(not (supervisor == "0::" + self.names.slice_path
                     or supervisor.startswith("0::" + self.names.slice_path + "/")),
                "supervisor_inside_slice")
        self.slice_attempted = True
        self.manager.create_slice(self.names)
        _wait_for(self._slice_active, 4, "slice_start_timeout")
        require(parse_populated(read_text(self.slice_dir / "cgroup.events")) == 0,
                "slice_not_empty_at_start")
        self.channel, endpoint = api.create_channel()
        runtime = {"s": 105, "t": 12}.get(self.names.role, 25)
        self.command = (PYTHON, "-I", "-S", "-B", str(stage / CHILD), self.names.user,
                        self.names.role, str(os.getpid()), str(os.getuid()), str(os.getgid()),
                        str(source_fd), str(identity.device), str(identity.inode),
                        str(identity.byte_count), identity.sha256)
        with endpoint:
            self.service_attempted = True
            self.launcher = self.manager.launch(self.names, endpoint, self.command, runtime)
        pid = _wait_for(self._main_pid, 5, "main_pid_timeout")
        self.pidfd = os.pidfd_open(pid, 0)
        self.peer, self.start_time = _peer(api, pid, self.names, self.command)
        require(not _exited(self.pidfd), "worker_exited")
        _receive_marker(api, self.channel, b"PRE1", self.peer)
        return self.active(api)

    def release(self, api, source_fd, identity):
        self.active(api)
        api._send(self.channel, b"REL1", [], _deadline())
        api.send_source(self.channel, source_fd, identity, peer=self.peer, deadline_ns=_deadline())
        _receive_marker(api, self.channel, b"GOT1", self.peer)

    def direct_exit(self, api):
        api._send(self.channel, b"FRK1", [], _deadline())
        _wait_for(lambda: _exited(self.pidfd), 5, "direct_exit_timeout")
        members = self.members()
        require(len(members) == 1 and self.peer.pid not in members, "descendant_missing")
        pid, = members
        self.descendant = os.pidfd_open(pid, 0)
        peer, _ = _peer(api, pid, self.names, self.command)
        require(peer.uid == self.peer.uid and peer.gid == self.peer.gid
                and os.getsid(pid) == pid and not _exited(self.descendant), "descendant_invalid")
        _receive_marker(api, self.channel, b"DES1", peer)
        require(parse_populated(read_text(self.slice_dir / "cgroup.events")) == 1
                and not _exited(self.descendant), "descendant_not_live")

    def timeout(self):
        def expired():
            state = self.manager.owned(self.names.service, self.names, "ActiveState", "Result")
            return state is not None and state["ActiveState"] == "failed" and state["Result"] == "timeout"
        _wait_for(expired, 18, "runtime_timeout_unconfirmed")

    def cleanup(self):
        """Attempt each exact owned resource even when another cleanup check fails."""
        errors = []
        evidence = {}

        def guarded(action, code):
            try:
                action()
            except (Exception, KeyboardInterrupt) as exc:
                errors.append("cleanup_interrupted" if isinstance(exc, KeyboardInterrupt) else code)

        def stop_service():
            state = self.manager.owned(self.names.service, self.names, "ActiveState")
            if state is not None:
                self.manager.action("stop", self.names.service)
                state = self.manager.owned(self.names.service, self.names, "ActiveState")
                if state is not None and state["ActiveState"] == "failed":
                    self.manager.action("reset-failed", self.names.service)
                require(state is None or state["ActiveState"] in ("inactive", "failed"),
                        "service_stop_unconfirmed")

        def observe_and_stop_slice():
            state = self.manager.owned(self.names.slice, self.names, "ActiveState")
            if state is None:
                require(self.pidfd is None and _file_absent(self.slice_dir), "slice_disappeared")
                return

            def empty():
                require(self._slice_active(), "slice_inactive")
                return parse_populated(read_text(self.slice_dir / "cgroup.events")) == 0

            try:
                _wait_for(empty, 4, "slice_empty_unconfirmed")
                evidence["recursive_populated_zero"] = True
            finally:
                self.manager.action("stop", self.names.slice)
                _wait_for(lambda: _file_absent(self.slice_dir), 4, "slice_removal_unconfirmed")
                evidence["slice_removed"] = True

        def reap_launcher():
            try:
                self.launcher.wait(timeout=4)
            except subprocess.TimeoutExpired:
                self.launcher.kill()
                self.launcher.wait(timeout=3)
                raise ProofError("launcher_forced_kill") from None
            evidence["launcher_reaped"] = True

        if self.service_attempted:
            guarded(stop_service, "service_cleanup_failed")
        if self.launcher is not None:
            guarded(reap_launcher, "launcher_cleanup_failed")
        # On a partial start the launcher may have been submitting its request.
        if self.service_attempted:
            guarded(stop_service, "service_cleanup_recheck_failed")
        if self.slice_attempted:
            guarded(observe_and_stop_slice, "slice_cleanup_failed")
        for descriptor in (self.pidfd, self.descendant):
            if descriptor is not None:
                guarded(lambda: require(_exited(descriptor), "worker_still_live"), "pidfd_live")
                guarded(lambda: os.close(descriptor), "pidfd_close_failed")
        if self.channel is not None:
            guarded(self.channel.close, "channel_close_failed")
        if self.service_attempted:
            guarded(lambda: require(_file_absent(self.service_dir), "service_cgroup_remains"),
                    "service_cgroup_remains")
        if errors:
            raise ProofError(errors[0])
        return evidence


def _run(stage, run_id, receipt):
    # Only the protected closure is added. No site-packages or native parser.
    sys.path.extend([str(stage), str(stage / "backend")])
    from workers.parser import source_channel as api
    from workers.parser.digital_pdf import PARSER_ID
    from workers.parser.sealed_source import create_source

    manager = Manager()
    expected = {
        "parser_id": PARSER_ID, "media_type": "application/pdf",
        "byte_count": len(SYNTHETIC), "source_sha256": hashlib.sha256(SYNTHETIC).hexdigest(),
        "generation": 1, "object_id": "12345678-1234-4321-8765-123456789abc",
        "dispatch_id": "abcdefab-1234-4321-8765-123456789abc", "scope_digest": "0" * 64,
    }

    def start(worker, source):
        fd = source.parser_fd
        os.fchmod(fd, 0o400)
        info = os.fstat(fd)
        require(info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o400
                and not os.get_inheritable(fd) and not os.get_inheritable(source.scanner_fd),
                "unsafe_source")
        identity = api.SourceIdentity(info.st_dev, info.st_ino, source.byte_count, source.sha256)
        worker.start(api, stage, fd, identity)
        return fd, identity

    def release(worker, source):
        worker.release(api, *source)
        peer = worker.peer
        return {"uid": peer.uid, "gid": peer.gid, "pid": peer.pid,
                "start_time_ticks": worker.start_time, "unit": worker.names.service,
                "slice": worker.names.slice, "fd0_source_verified": True}

    sibling = Worker(manager, UnitNames(run_id, "s"))
    def cases(sibling_source):
        for role, case in (("n", "normal"), ("d", "direct_exit"),
                           ("c", "cancellation"), ("t", "timeout")):
            worker = Worker(manager, UnitNames(run_id, role))
            receipt["step"] = case + "_handoff"
            try:
                with create_source(SYNTHETIC, expected) as source:
                    owned_source = start(worker, source)
                    peer, other = worker.active(api), sibling.active(api)
                    require(peer.uid != other.uid and peer.gid != other.gid, "worker_identity_overlap")
                    if role == "n":
                        receipt["sibling"] = release(sibling, sibling_source)
                    result = release(worker, owned_source)
                receipt["step"] = case + "_transition"
                if role == "n":
                    api._send(worker.channel, b"EXT1", [], _deadline())
                    _wait_for(lambda: _exited(worker.pidfd), 5, "normal_exit_timeout")
                    require(worker.launcher.wait(timeout=5) == 0, "normal_exit_failed")
                elif role == "d":
                    worker.direct_exit(api)
                elif role == "c":
                    worker.active(api)
                    raise _FixtureCancellation
                elif role == "t":
                    worker.timeout()
            except _FixtureCancellation:
                result["synthetic_cancellation"] = True
            finally:
                cleaned = worker.cleanup()
            receipt["step"] = case + "_sibling"
            sibling.active(api)
            api._send(sibling.channel, b"PNG1", [], _deadline())
            _receive_marker(api, sibling.channel, b"PON1", sibling.peer)
            receipt["cases"].append({"case": case, **result, **cleaned, "unaffected_sibling": True})

    try:
        receipt["step"] = "sibling_start"
        with create_source(SYNTHETIC, expected) as source:
            cases(start(sibling, source))
    finally:
        receipt["sibling_cleanup"] = sibling.cleanup()


def _abort(_number, _frame):
    raise KeyboardInterrupt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--stage", required=True)
    args = parser.parse_args(argv)
    receipt = {"status": "failed", "step": "preflight", "cases": []}
    signal.signal(signal.SIGTERM, _abort)
    try:
        run_id = validate_run_id(args.run_id)
        stage = validate_stage(args.stage, run_id)
        receipt["run_id"] = run_id
        receipt["staged_sha256"] = _preflight(stage)
        receipt["controller_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
        receipt["interpreter"] = {"command": PYTHON, "resolved_path": str(Path(PYTHON).resolve()),
                                  "version": sys.version.splitlines()[0][:128]}
        version = Manager().call(["/usr/bin/systemctl", "--version"], timeout=3)
        require(version.returncode == 0 and re.match(rb"systemd 255\b", version.stdout),
                "systemd_255_required")
        receipt["systemd"] = version.stdout.decode("ascii").splitlines()[0][:128]
        receipt["kernel"] = os.uname().release[:128]
        _run(stage, run_id, receipt)
        receipt["step"] = "complete"
        receipt["status"] = "passed"
    except KeyboardInterrupt:
        receipt["error"] = "interrupted"
    except ProofError as exc:
        receipt["error"] = str(exc)
    except Exception:
        receipt["error"] = "observation_or_setup_failed"
    finally:
        print(json.dumps(receipt, sort_keys=True))
    return 0 if receipt["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
