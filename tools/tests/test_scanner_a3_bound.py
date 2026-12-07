"""AUTH-042 P1 bound launcher tests. Fake docker runners only: subprocess.run/Popen are patched to raise for this module.

No Docker, no clamscan, no network, no image build/load/pull. Every negative test asserts a refusal (no `docker run`)
or a recorded launcher error.
"""
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import threading
import tempfile
import unittest
from unittest import mock

from test_scanner_a3 import A3, FastClock

IMG = "sha256:" + "1" * 64
OTHER_IMG = "sha256:" + "2" * 64
CANARY = b"SEBAVERSE-P1-CANARY-authored-bytes-0b7e\n"
CANARY_SIG = "Sebaverse.Canary.P1"
SOURCE = b"%PDF-1.4 synthetic controller-measured input\n"
SOURCE_SHA = hashlib.sha256(SOURCE).hexdigest()
CREATED = "2027-01-15T08:00:00+00:00"
INV = "0123456789abcdef0123456789abcdef"
BIN_DATA = {rel: f"bin-{rel}".encode() for rel in A3.EXPECTED_BINARY_SHA256}
BIN_HASHES = {rel: hashlib.sha256(b).hexdigest() for rel, b in BIN_DATA.items()}

_GUARDS = []


def setUpModule():
    for name in ("run", "Popen", "call", "check_call", "check_output"):
        patcher = mock.patch.object(subprocess, name, side_effect=AssertionError(f"real subprocess.{name} called"))
        _GUARDS.append((name, patcher.start(), patcher))


def tearDownModule():
    for name, guard, patcher in _GUARDS:
        patcher.stop()
        if guard.call_count:
            raise AssertionError(f"subprocess.{name} was called {guard.call_count} times")


def sig_files():
    hdb = A3.canary_hdb_line(CANARY, CANARY_SIG) + b"\n" + b"0" * 32 + b":5:Sebaverse.TestOnly.Other\n"
    ndb = b"Sebaverse.TestOnly.Marker:0:*:414243\n"
    return {"p1.hdb": hdb, "p1.ndb": ndb}


def good_stdout(known=3, scanned=2, infected=1, target="OK", canary=f"{CANARY_SIG}.UNOFFICIAL FOUND",
                target_path=None, canary_path=None):
    return (
        f"{target_path or A3.BOUND_EXPECTED_PATH}: {target}\n{canary_path or A3.BOUND_CANARY_PATH}: {canary}\n\n"
        f"----------- SCAN SUMMARY -----------\nKnown viruses: {known}\nEngine version: 1.4.7\n"
        f"Scanned directories: 0\nScanned files: {scanned}\nInfected files: {infected}\nData scanned: 0.00 MB\n"
        "Time: 0.010 sec (0 m 0 s)\n"
    ).encode()


class FakeProc:
    """Popen-protocol fake. `hang=True` never exits until killed. Streams may be any object with read(n)."""

    def __init__(self, args, returncode, stdout, stderr, hang=False):
        self.args, self._rc, self.returncode, self.hang, self.killed = args, returncode, None, hang, False
        self.stdout = self._stream(stdout)
        self.stderr = self._stream(stderr)

    @staticmethod
    def _stream(value):
        if hasattr(value, "read"):
            return value
        if isinstance(value, str):
            return io.StringIO(value)
        return io.BytesIO(value or b"")

    def poll(self):
        if self.hang and not self.killed:
            return None
        self.returncode = -9 if self.killed else self._rc
        return self.returncode

    def wait(self, timeout=None):
        if self.poll() is None:
            raise subprocess.TimeoutExpired(self.args, timeout)
        return self.returncode

    def kill(self):
        self.killed = True


class FakeDocker:
    """Subprocess-compatible fake. `scan(cmd, kw)` answers `docker run` (via `popen`); `ids` answers image inspects.

    `scan` may return a CompletedProcess-like object (wrapped into a FakeProc), a FakeProc, or raise TimeoutExpired
    (becomes a process that never exits until killed).
    """

    def __init__(self, scan=None, ids=None, binaries=None, ps_output=""):
        self.calls = []
        self.scan = scan or (lambda cmd, kw: subprocess.CompletedProcess(cmd, 1, good_stdout(), b""))
        self.ids = list(ids) if ids is not None else None
        self.binaries = BIN_DATA if binaries is None else binaries
        self.ps_output = ps_output
        self.run_seen = []

    def __call__(self, cmd, **kw):
        self.calls.append(list(cmd))
        if cmd[:3] == ["docker", "image", "inspect"]:
            ident = self.ids.pop(0) if self.ids else IMG
            if ident is None:
                return subprocess.CompletedProcess(cmd, 1, b"", b"No such image")
            return subprocess.CompletedProcess(cmd, 0, (ident + "\n").encode(), b"")
        if cmd[:2] == ["docker", "create"]:
            return subprocess.CompletedProcess(cmd, 0, "cid123\n", "")
        if cmd[:2] == ["docker", "cp"]:
            rel = cmd[2].split(":/", 1)[1]
            if rel in self.binaries:
                Path(cmd[3]).write_bytes(self.binaries[rel])
                return subprocess.CompletedProcess(cmd, 0, "", "")
            return subprocess.CompletedProcess(cmd, 1, "", "no such")
        if cmd[:2] == ["docker", "run"]:
            raise AssertionError("docker run must go through popen")
        if cmd[:2] == ["docker", "ps"]:
            return subprocess.CompletedProcess(cmd, 0, self.ps_output, "")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    def popen(self, cmd, **kw):
        self.calls.append(list(cmd))
        self.popen_kwargs = kw
        try:
            out = self.scan(cmd, kw)
        except subprocess.TimeoutExpired as exc:
            self.last_proc = FakeProc(cmd, None, exc.output or b"", exc.stderr or b"", hang=True)
            return self.last_proc
        if isinstance(out, FakeProc):
            self.last_proc = out
        else:
            self.last_proc = FakeProc(getattr(out, "args", None), getattr(out, "returncode", None),
                                      getattr(out, "stdout", None), getattr(out, "stderr", None))
        return self.last_proc

    def runs(self):
        return [c for c in self.calls if c[:2] == ["docker", "run"]]


def mount_source(cmd, target):
    for i, arg in enumerate(cmd):
        if arg == "-v" and cmd[i + 1].endswith(f":{target}:ro"):
            return Path(cmd[i + 1].rsplit(":", 2)[0])
    raise AssertionError("mount missing")


class BoundBase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="p1-bound-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.src = self.tmp / "pinned-sigs"
        self.src.mkdir()
        for name, data in sig_files().items():
            (self.src / name).write_bytes(data)
        self.pin = {"files": {n: hashlib.sha256(d).hexdigest() for n, d in sig_files().items()}, "created_at": CREATED}
        self.receipts = self.tmp / "receipts"
        self.fast = FastClock()
        patcher = mock.patch.object(A3, "load_expected_binaries", return_value=dict(BIN_HASHES))
        patcher.start()
        self.addCleanup(patcher.stop)

    def launcher(self, docker, **over):
        kw = dict(image_ref=IMG, pinned_image_id=IMG, definitions_source_dir=self.src, definitions_pin=self.pin,
                  canary_bytes=CANARY, canary_signature=CANARY_SIG, runner=docker,
                  popen=getattr(docker, "popen", None), receipts_dir=self.receipts, scan_timeout=0.3,
                  sleep=self.fast.sleep, monotonic=self.fast.monotonic)
        kw.update(over)
        return A3.BoundScanLauncher(**kw)

    def prepared(self, docker, **over):
        launcher = self.launcher(docker, **over)
        launcher.prepare()
        return launcher

    def launch(self, launcher, source=SOURCE, sha=SOURCE_SHA, inv=INV):
        return launcher.launch(source, expected_sha256=sha, invocation_id=inv)

    def assertRefused(self, code, fn, *args, **kw):
        with self.assertRaises(A3.ScanLaunchRefused) as ctx:
            fn(*args, **kw)
        self.assertEqual(ctx.exception.code, code)


class CleanPathTests(BoundBase):
    def test_clean_launch_owns_every_fact(self):
        docker = FakeDocker()
        launcher = self.prepared(docker)
        run = self.launch(launcher)
        self.assertEqual(run.launcher_errors, ())
        self.assertEqual(run.image_id, IMG)
        self.assertEqual(run.binary_sha256, BIN_HASHES)
        self.assertEqual(run.exit_code, 1)
        self.assertEqual(run.sha256_before, SOURCE_SHA)
        self.assertEqual(run.sha256_after, SOURCE_SHA)
        self.assertEqual(run.definitions_before.files, self.pin["files"])
        self.assertEqual(run.definitions_before.created_at, CREATED)
        self.assertEqual(run.definitions_before.scan_path, "/sigs")
        self.assertEqual(run.known_signatures, 3)
        self.assertEqual(run.container_name, f"sebaverse-p1-{INV}")
        [cmd] = docker.runs()
        self.assertEqual(cmd, list(run.docker_argv))
        self.assertEqual(cmd[cmd.index("--name") + 1], f"sebaverse-p1-{INV}")
        self.assertEqual(cmd.count(IMG), 1)
        self.assertNotIn(A3.IMAGE_TAG, cmd)
        self.assertEqual(cmd[cmd.index("--entrypoint") + 1], "/usr/bin/clamscan")
        self.assertEqual(cmd[cmd.index(IMG) + 1:], list(A3.BOUND_CLAMSCAN_ARGV))
        self.assertEqual(run.clamscan_argv, list(A3.BOUND_CLAMSCAN_ARGV))
        self.assertEqual([a for a in cmd if a.startswith("--database")], ["--database=/sigs"])
        self.assertEqual(sum(1 for a in cmd if a == "-v"), 2)
        self.assertEqual(A3.bound_command_problems(cmd, image_id=IMG, name=run.container_name,
                                                   input_dir=mount_source(cmd, "/in"),
                                                   sigs_dir=mount_source(cmd, "/sigs")), [])
        # Removal and settle probe use the invocation name.
        self.assertIn(["docker", "rm", "-f", run.container_name], docker.calls)
        self.assertIn(["docker", "ps", "-aq", "--filter", f"name=^/{run.container_name}$"], docker.calls)
        # Session directories were removed after the run.
        self.assertFalse(mount_source(cmd, "/in").exists())
        receipt = json.loads((self.receipts / f"bound-launch-{INV}.json").read_text())
        self.assertEqual(receipt["image_id"], IMG)
        self.assertEqual(receipt["binary_sha256"], BIN_HASHES)
        self.assertFalse(receipt["scanner_qualified"])
        self.assertIn("supporting evidence only", receipt["note"])
        self.assertEqual(receipt["launcher_errors"], [])
        self.assertTrue((self.receipts / "binary-verification.json").is_file())

    def test_mount_modes_and_fresh_dirs(self):
        seen = {}

        def scan(cmd, kw):
            for target in ("/in", "/sigs"):
                d = mount_source(cmd, target)
                seen[target] = (d, stat_mode(d), sorted((p.name, stat_mode(p)) for p in d.iterdir()),
                                stat_mode(d.parent))
            return subprocess.CompletedProcess(cmd, 1, good_stdout(), b"")

        launcher = self.prepared(FakeDocker(scan))
        self.launch(launcher)
        self.launch(launcher, inv="b" * 32)
        d_in, mode_in, files_in, parent = seen["/in"]
        self.assertEqual(mode_in, 0o555)
        self.assertEqual(parent, 0o700)
        self.assertEqual(files_in, [("canary.bin", 0o444), ("input.bin", 0o444)])
        d_sigs, mode_sigs, files_sigs, _ = seen["/sigs"]
        self.assertEqual(mode_sigs, 0o555)
        self.assertEqual(files_sigs, [("p1.hdb", 0o444), ("p1.ndb", 0o444)])
        self.assertNotEqual(d_sigs, self.src)
        self.assertEqual(d_in.parent, d_sigs.parent)

    def test_controller_binding_is_derived_from_pin(self):
        launcher = self.launcher(FakeDocker())
        self.assertEqual(launcher.controller_binding(), {
            "expected_path": "/in/input.bin", "canary_path": "/in/canary.bin", "canary_signature": CANARY_SIG,
            "expected_known_signatures": 3, "definitions_created_at": CREATED})
        self.assertEqual(launcher.definitions_expected(), {"files": self.pin["files"]})

    def test_no_default_runner_and_no_real_subprocess(self):
        with self.assertRaises(TypeError):
            self.launcher(None)
        for name, guard, _ in _GUARDS:
            self.assertEqual(guard.call_count, 0, name)


def stat_mode(path):
    return os.stat(path).st_mode & 0o777


class ExecutableTests(BoundBase):
    def test_tag_only_refs_refused_without_any_docker_call(self):
        for ref in ("sebaverse-scanner-a3:candidate", "clamav", "sebaverse-scanner-a3", "", "SHA256:" + "1" * 64,
                    "sha256:" + "1" * 63, "repo@sha256:" + "z" * 64, None):
            docker = FakeDocker()
            self.assertRefused("image_ref_not_immutable", self.launcher, docker, image_ref=ref)
            self.assertEqual(docker.calls, [])

    def test_unresolved_image_refused(self):
        for ids in ([None], ["not-an-id"], [IMG + "\n" + OTHER_IMG], [OTHER_IMG]):
            docker = FakeDocker(ids=ids)
            self.assertRefused("image_unresolved", self.launcher(docker).prepare)
            self.assertEqual(docker.runs(), [])

    def test_digest_ref_resolves_to_id(self):
        docker = FakeDocker()
        launcher = self.launcher(docker, image_ref="registry.example/scanner@sha256:" + "3" * 64)
        self.assertEqual(launcher.prepare()["image_id"], IMG)
        run = self.launch(launcher)
        self.assertIn(IMG, run.docker_argv)
        self.assertNotIn("registry.example/scanner@sha256:" + "3" * 64, run.docker_argv)

    def test_binary_digest_mismatch_means_no_scan(self):
        tampered = dict(BIN_DATA)
        tampered["usr/bin/clamscan"] = b"tampered"
        docker = FakeDocker(binaries=tampered)
        launcher = self.launcher(docker)
        self.assertRefused("binary_mismatch", launcher.prepare)
        self.assertRefused("not_prepared", self.launch, launcher)
        self.assertEqual(docker.runs(), [])

    def test_missing_binary_means_no_scan(self):
        partial = dict(BIN_DATA)
        del partial["usr/bin/sigtool"]
        docker = FakeDocker(binaries=partial)
        self.assertRefused("binary_mismatch", self.launcher(docker).prepare)
        self.assertEqual(docker.runs(), [])

    def test_verify_receipt_for_another_image_refused(self):
        docker = FakeDocker()
        launcher = self.launcher(docker)
        receipt = {"all_match": True, "error": None, "image": OTHER_IMG,
                   "results": {r: {"expected": h, "actual": h, "match": True} for r, h in BIN_HASHES.items()}}
        with mock.patch.object(A3, "verify_binaries", return_value=receipt):
            self.assertRefused("binary_mismatch", launcher.prepare)
        self.assertEqual(docker.runs(), [])

    def test_verified_against_the_same_resolved_id(self):
        docker = FakeDocker()
        self.prepared(docker)
        create = [c for c in docker.calls if c[:2] == ["docker", "create"]]
        self.assertEqual(len(create), 1)
        self.assertEqual(create[0][-1], IMG)

    def test_image_id_changed_between_verification_and_run(self):
        # A changed ID can never equal the pin, so it is refused as not pinned before any docker run.
        docker = FakeDocker(ids=[IMG, OTHER_IMG])
        launcher = self.prepared(docker, image_ref="repo@sha256:" + "4" * 64)
        self.assertRefused("image_id_not_pinned", self.launch, launcher)
        self.assertEqual(docker.runs(), [])
        receipt = json.loads((self.receipts / f"bound-launch-{INV}.json").read_text())
        self.assertEqual(receipt["refused"], "image_id_not_pinned")

    def test_digest_ref_must_resolve_to_pinned_id(self):
        docker = FakeDocker(ids=[OTHER_IMG])
        launcher = self.launcher(docker, image_ref="repo@sha256:" + "4" * 64)
        self.assertRefused("image_id_not_pinned", launcher.prepare)
        self.assertEqual([c for c in docker.calls if c[:2] == ["docker", "create"]], [])
        self.assertRefused("not_prepared", self.launch, launcher)

    def test_pinned_image_id_must_be_an_id(self):
        for bad in (None, A3.IMAGE_TAG, "repo@sha256:" + "1" * 64, "sha256:" + "1" * 63):
            with self.subTest(bad=bad):
                self.assertRefused("invalid_config", self.launcher, FakeDocker(), pinned_image_id=bad)

    def test_controller_image_pin_comes_from_reviewed_config(self):
        launcher = self.launcher(FakeDocker())
        self.assertEqual(launcher.controller_image_pin(), {"image_id": IMG, "binary_sha256": BIN_HASHES})


class CommandBindingTests(BoundBase):
    def base_cmd(self, launcher_dirs=("/h/in", "/h/sigs"), name="sebaverse-p1-x"):
        return A3.build_scan_command(IMG, name, launcher_dirs[0], launcher_dirs[1], list(A3.BOUND_CLAMSCAN_ARGV))

    def problems(self, cmd):
        return A3.bound_command_problems(cmd, image_id=IMG, name="sebaverse-p1-x", input_dir="/h/in",
                                         sigs_dir="/h/sigs")

    def test_canonical_command_is_bound(self):
        self.assertEqual(self.problems(self.base_cmd()), [])

    def test_mutated_commands_are_unbound(self):
        cmd = self.base_cmd()
        img = cmd.index(IMG)
        variants = {
            "extra_mount": cmd[:img] + ["-v", "/h/other:/other:ro"] + cmd[img:],
            "writable_mount": [a.replace("/h/sigs:/sigs:ro", "/h/sigs:/sigs:rw") for a in cmd],
            "mount_flag": cmd[:img] + ["--mount", "type=bind,src=/h/x,dst=/x"] + cmd[img:],
            "second_database": cmd + ["--database=/sigs"],
            "other_database": [a.replace("--database=/sigs", "--database=/in") for a in cmd],
            "short_database": cmd[:img + 1] + ["-d", "/other"] + cmd[img + 1:],
            "tag_image": [A3.IMAGE_TAG if a == IMG else a for a in cmd],
            "other_image": [OTHER_IMG if a == IMG else a for a in cmd],
            "network": [("bridge" if a == "none" else a) for a in cmd],
            "other_name": [("sebaverse-p1-y" if a == "sebaverse-p1-x" else a) for a in cmd],
            "no_entrypoint": [a for a in cmd if a not in ("--entrypoint", "/usr/bin/clamscan")],
            "tuple": tuple(cmd),
        }
        for label, variant in variants.items():
            with self.subTest(label):
                self.assertNotEqual(self.problems(variant), [], label)
        self.assertIn("database_not_single_sigs", self.problems(variants["second_database"]))
        self.assertIn("database_not_single_sigs", self.problems(variants["other_database"]))
        self.assertIn("unexpected_mounts", self.problems(variants["extra_mount"]))
        self.assertIn("unexpected_mounts", self.problems(variants["writable_mount"]))

    def _launch_with_built_command(self, mutate):
        docker = FakeDocker()
        launcher = self.prepared(docker)
        original = A3.build_scan_command

        def patched(image, name, fixtures_dir, sigs_dir, args):
            return mutate(original(image, name, fixtures_dir, sigs_dir, args))

        with mock.patch.object(A3, "build_scan_command", patched):
            self.assertRefused("command_unbound", self.launch, launcher)
        self.assertEqual(docker.runs(), [])

    def test_launch_refuses_extra_mount(self):
        self._launch_with_built_command(lambda c: c[:c.index(IMG)] + ["-v", "/tmp:/extra:ro"] + c[c.index(IMG):])

    def test_launch_refuses_writable_mount(self):
        self._launch_with_built_command(lambda c: [a.replace(":/in:ro", ":/in:rw") for a in c])

    def test_launch_refuses_second_database(self):
        self._launch_with_built_command(lambda c: c + ["--database=/sigs"])

    def test_launch_refuses_database_other_than_sigs(self):
        self._launch_with_built_command(lambda c: [a.replace("--database=/sigs", "--database=/var/lib/clamav")
                                                   for a in c])

    def test_launch_refuses_tag_in_argv(self):
        self._launch_with_built_command(lambda c: [A3.IMAGE_TAG if a == IMG else a for a in c])

    def test_launch_refuses_tampered_clamscan_args(self):
        docker = FakeDocker()
        launcher = self.prepared(docker)
        with mock.patch.object(A3, "bound_clamscan_args", lambda: list(A3.BOUND_CLAMSCAN_ARGV) + ["--database=/x"]):
            self.assertRefused("command_unbound", self.launch, launcher)
        self.assertEqual(docker.runs(), [])


class DefinitionsTests(BoundBase):
    def test_source_differs_from_pin_at_construction(self):
        (self.src / "p1.ndb").write_bytes(b"drifted\n")
        self.assertRefused("definitions_source_mismatch", self.launcher, FakeDocker())

    def test_source_drift_after_preparation_refused_before_run(self):
        docker = FakeDocker()
        launcher = self.prepared(docker)
        (self.src / "p1.ndb").write_bytes(b"Sebaverse.TestOnly.Marker:0:*:414244\n")
        self.assertRefused("definitions_source_mismatch", self.launch, launcher)
        self.assertEqual(docker.runs(), [])

    def test_symlinked_definition_refused(self):
        real = self.tmp / "real.ndb"
        real.write_bytes(sig_files()["p1.ndb"])
        (self.src / "p1.ndb").unlink()
        (self.src / "p1.ndb").symlink_to(real)
        self.assertRefused("definitions_source_mismatch", self.launcher, FakeDocker())

    def test_read_regular_refuses_fifo_and_oversize_before_reading(self):
        fifo = self.tmp / "pipe.hdb"
        os.mkfifo(fifo)
        big = self.tmp / "big.hdb"
        big.write_bytes(b"x" * 100)
        real_read = os.read
        with mock.patch.object(A3.os, "read", wraps=real_read) as reader:
            with self.assertRaises(OSError):
                A3._read_regular(fifo, 1000)
            with self.assertRaises(OSError):
                A3._read_regular(big, 99)
            self.assertEqual(reader.call_count, 0)
        self.assertEqual(A3._read_regular(big, 100), b"x" * 100)

    def test_fifo_in_place_of_pinned_file_refused(self):
        (self.src / "p1.ndb").unlink()
        os.mkfifo(self.src / "p1.ndb")
        self.assertRefused("definitions_source_mismatch", self.launcher, FakeDocker())

    def test_measured_copy_differs_before(self):
        docker = FakeDocker()
        launcher = self.prepared(docker)
        other = self.tmp / "other"
        other.mkdir()
        (other / "x.hdb").write_bytes(b"x\n")
        fake = A3.measure_definitions(other, scan_path="/sigs", created_at=CREATED)
        with mock.patch.object(A3, "measure_definitions", return_value=fake):
            self.assertRefused("definitions_differ_before", self.launch, launcher)
        self.assertEqual(docker.runs(), [])

    def test_copy_unmeasurable_refused(self):
        docker = FakeDocker()
        launcher = self.prepared(docker)
        with mock.patch.object(A3, "measure_definitions", side_effect=A3.DefinitionsMeasurementError("x")):
            self.assertRefused("definitions_unmeasurable", self.launch, launcher)
        self.assertEqual(docker.runs(), [])

    def test_definitions_changed_during_run(self):
        def scan(cmd, kw):
            sigs = mount_source(cmd, "/sigs")
            sigs.chmod(0o755)
            (sigs / "p1.ndb").chmod(0o644)
            (sigs / "p1.ndb").write_bytes(b"swapped\n")
            return subprocess.CompletedProcess(cmd, 1, good_stdout(), b"")

        run = self.launch(self.prepared(FakeDocker(scan)))
        self.assertIn("definitions_differ_after", run.launcher_errors)
        self.assertNotEqual(run.definitions_after.files, self.pin["files"])

    def test_definitions_removed_during_run(self):
        def scan(cmd, kw):
            sigs = mount_source(cmd, "/sigs")
            sigs.chmod(0o755)
            for p in sigs.iterdir():
                p.unlink()
            return subprocess.CompletedProcess(cmd, 1, good_stdout(), b"")

        run = self.launch(self.prepared(FakeDocker(scan)))
        self.assertIn("definitions_unmeasurable_after", run.launcher_errors)

    def test_created_at_comes_from_pin(self):
        run = self.launch(self.prepared(FakeDocker()))
        self.assertEqual(run.definitions_before.created_at, CREATED)
        self.assertEqual(run.definitions_after.created_at, CREATED)

    def test_invalid_pins_refused(self):
        bad = [None, {"files": self.pin["files"]}, {**self.pin, "extra": 1}, {**self.pin, "created_at": "x"},
               {**self.pin, "created_at": "2027-01-15T08:00:00"}, {"files": {}, "created_at": CREATED},
               {"files": {"../x.hdb": "a" * 64}, "created_at": CREATED},
               {"files": {"p1.hdb": "A" * 64}, "created_at": CREATED}]
        for pin in bad:
            with self.subTest(pin=pin):
                self.assertRefused("definitions_pin_invalid", self.launcher, FakeDocker(), definitions_pin=pin)


class CanaryConfigTests(BoundBase):
    def test_canary_signature_must_be_pinned(self):
        self.assertRefused("canary_signature_not_pinned", self.launcher, FakeDocker(), canary_bytes=b"other canary")
        self.assertRefused("canary_signature_not_pinned", self.launcher, FakeDocker(),
                           canary_signature="Sebaverse.Canary.Other")

    def test_known_count_must_be_derivable(self):
        (self.src / "main.cvd").write_bytes(b"opaque")
        pin = {"files": {**self.pin["files"], "main.cvd": hashlib.sha256(b"opaque").hexdigest()},
               "created_at": CREATED}
        self.assertRefused("known_signatures_underivable", self.launcher, FakeDocker(), definitions_pin=pin)

    def test_known_count_ignores_blank_and_comment_lines(self):
        self.assertEqual(A3.derive_known_signatures({"a.hdb": b"x:1:A\n\n# c\n y:2:B \n", "b.ndb": b"z\n"}), 3)
        self.assertIsNone(A3.derive_known_signatures({"a.hdb": b"\n# only\n"}))

    def test_canary_config_invalid(self):
        for kw in ({"canary_bytes": b""}, {"canary_bytes": "text"}, {"canary_signature": "Eicar.Test"},
                   {"canary_signature": "Sebaverse.Canary.x FOUND"}):
            with self.subTest(kw=kw):
                self.assertRefused("canary_config_invalid", self.launcher, FakeDocker(), **kw)


class InputTests(BoundBase):
    def test_source_bytes_differ_from_controller_hash(self):
        docker = FakeDocker()
        launcher = self.prepared(docker)
        self.assertRefused("input_source_mismatch", self.launch, launcher, source=SOURCE + b"x")
        self.assertRefused("input_source_mismatch", self.launch, launcher, sha="A" * 64)
        self.assertRefused("input_source_mismatch", self.launch, launcher, source=bytearray(SOURCE))
        self.assertEqual(docker.runs(), [])

    def test_input_copy_hash_differs(self):
        docker = FakeDocker()
        launcher = self.prepared(docker)
        real = A3.sha256_file
        with mock.patch.object(A3, "sha256_file",
                               lambda p: "f" * 64 if Path(p).name == "input.bin" else real(p)):
            self.assertRefused("input_copy_mismatch", self.launch, launcher)
        self.assertEqual(docker.runs(), [])

    def test_canary_copy_hash_differs(self):
        docker = FakeDocker()
        launcher = self.prepared(docker)
        real = A3.sha256_file
        with mock.patch.object(A3, "sha256_file",
                               lambda p: "f" * 64 if Path(p).name == "canary.bin" else real(p)):
            self.assertRefused("canary_copy_mismatch", self.launch, launcher)
        self.assertEqual(docker.runs(), [])

    def test_file_swapped_between_copy_and_scan(self):
        def scan(cmd, kw):
            d = mount_source(cmd, "/in")
            d.chmod(0o755)
            (d / "input.bin").unlink()
            (d / "input.bin").write_bytes(b"swapped input")
            return subprocess.CompletedProcess(cmd, 1, good_stdout(), b"")

        run = self.launch(self.prepared(FakeDocker(scan)))
        self.assertIn("input_changed", run.launcher_errors)
        self.assertNotEqual(run.sha256_after, run.sha256_before)

    def test_canary_swapped_during_scan(self):
        def scan(cmd, kw):
            d = mount_source(cmd, "/in")
            d.chmod(0o755)
            (d / "canary.bin").unlink()
            return subprocess.CompletedProcess(cmd, 1, good_stdout(), b"")

        run = self.launch(self.prepared(FakeDocker(scan)))
        self.assertIn("canary_changed", run.launcher_errors)

    def test_invocation_id_validated(self):
        docker = FakeDocker()
        launcher = self.prepared(docker)
        for inv in ("", "a/b", "a b", "x" * 65, None, "sebaverse-p1"):
            with self.subTest(inv=inv):
                self.assertRefused("invalid_invocation", self.launch, launcher, inv=inv)
        self.assertEqual(docker.runs(), [])


class RunnerOwnershipTests(BoundBase):
    def test_runner_cannot_inject_argv(self):
        def scan(cmd, kw):
            cmd.append("--database=/evil")  # mutates only its own copy
            return subprocess.CompletedProcess(["docker", "run", "evil"], 1, good_stdout(), b"")

        run = self.launch(self.prepared(FakeDocker(scan)))
        self.assertIn("runner_args_mismatch", run.launcher_errors)
        self.assertEqual(run.clamscan_argv, list(A3.BOUND_CLAMSCAN_ARGV))
        self.assertNotIn("--database=/evil", run.docker_argv)

    def test_runner_cannot_inject_exit_code(self):
        class Proc:
            def __init__(self, cmd):
                self.args, self.returncode, self.stdout, self.stderr = cmd, "0", good_stdout(), b""
                self.exit_code = 0

        run = self.launch(self.prepared(FakeDocker(lambda cmd, kw: Proc(cmd))))
        self.assertIn("exit_code_invalid", run.launcher_errors)
        self.assertIsNone(run.exit_code)

        class BoolProc(Proc):
            def __init__(self, cmd):
                super().__init__(cmd)
                self.returncode = False

        run = self.launch(self.prepared(FakeDocker(lambda cmd, kw: BoolProc(cmd))), inv="c" * 32)
        self.assertIn("exit_code_invalid", run.launcher_errors)

    def test_runner_cannot_inject_text_output_or_files(self):
        def scan(cmd, kw):
            self.assertEqual(kw, {"stdout": subprocess.PIPE, "stderr": subprocess.PIPE})
            return subprocess.CompletedProcess(cmd, 1, good_stdout().decode(), b"")

        run = self.launch(self.prepared(FakeDocker(scan)))
        self.assertIn("output_invalid", run.launcher_errors)
        self.assertEqual(run.stdout, "")

    def test_non_utf8_output_is_invalid(self):
        run = self.launch(self.prepared(FakeDocker(
            lambda c, k: subprocess.CompletedProcess(c, 1, good_stdout() + b"\xff\xfe", b""))))
        self.assertIn("output_invalid", run.launcher_errors)

    def test_falsy_runner_is_used_never_replaced(self):
        class FalsyRunner(FakeDocker):
            def __bool__(self):
                return False

            def __len__(self):
                return 0

        docker = FalsyRunner()
        launcher = self.prepared(docker)
        run = self.launch(launcher)
        self.assertEqual(run.launcher_errors, ())
        self.assertTrue([c for c in docker.calls if c[:2] == ["docker", "create"]])
        self.assertTrue([c for c in docker.calls if c[:2] == ["docker", "cp"]])
        for name, guard, _ in _GUARDS:
            self.assertEqual(guard.call_count, 0, name)

    def test_falsy_popen_is_used(self):
        docker = FakeDocker()
        calls = []

        class FalsyPopen:
            def __bool__(self):
                return False

            def __call__(self, cmd, **kw):
                calls.append(cmd)
                return docker.popen(cmd, **kw)

        run = self.launch(self.prepared(docker, popen=FalsyPopen()))
        self.assertEqual(run.launcher_errors, ())
        self.assertEqual(len(calls), 1)


class OutputExitTimeoutTests(BoundBase):
    def test_output_truncation_is_an_error(self):
        big = good_stdout() + b"x" * 200
        run = self.launch(self.prepared(FakeDocker(lambda c, k: subprocess.CompletedProcess(c, 1, big, b"")),
                                        max_output_bytes=len(good_stdout()) + 10))
        self.assertIn("output_truncated", run.launcher_errors)
        self.assertTrue(run.output_truncated)
        self.assertEqual(len(run.stdout), len(good_stdout()) + 10)

    def test_stream_stops_reading_at_cap_and_kills(self):
        cap = 1000

        class Endless:
            def __init__(self):
                self.read_total = 0

            def read(self, n):
                if self.read_total > 50 * cap:
                    raise AssertionError("read past the cap")
                self.read_total += n
                return b"x" * n

        endless = Endless()
        docker = FakeDocker(lambda c, k: FakeProc(c, None, endless, b"", hang=True))
        run = self.launch(self.prepared(docker, max_output_bytes=cap, scan_timeout=30))
        self.assertEqual(endless.read_total, cap + 1)
        self.assertTrue(docker.last_proc.killed)
        self.assertIn("output_truncated", run.launcher_errors)
        self.assertNotIn("timeout", run.launcher_errors)
        self.assertEqual(len(run.stdout), cap)
        self.assertIsNone(run.exit_code)
        self.assertIn(["docker", "rm", "-f", f"sebaverse-p1-{INV}"], docker.calls)

    def test_stderr_truncation_is_an_error(self):
        run = self.launch(self.prepared(
            FakeDocker(lambda c, k: subprocess.CompletedProcess(c, 1, good_stdout(), b"e" * (len(good_stdout()) + 11))),
            max_output_bytes=len(good_stdout()) + 10))
        self.assertEqual(run.launcher_errors, ("output_truncated",))

    def test_docker_failure_exit_codes(self):
        for code in (125, 126, 127):
            with self.subTest(code=code):
                docker = FakeDocker(lambda c, k, code=code: subprocess.CompletedProcess(c, code, b"", b"docker err"))
                run = self.launch(self.prepared(docker), inv=f"e{code}")
                self.assertIn(f"docker_exit_{code}", run.launcher_errors)
                self.assertIn(["docker", "rm", "-f", f"sebaverse-p1-e{code}"], docker.calls)

    def test_timeout_forces_removal_and_settles(self):
        def scan(cmd, kw):
            raise subprocess.TimeoutExpired(cmd, 0, output=b"partial", stderr=b"")

        docker = FakeDocker(scan)
        run = self.launch(self.prepared(docker))
        self.assertIn("timeout", run.launcher_errors)
        self.assertTrue(run.timed_out)
        self.assertIsNone(run.exit_code)
        name = f"sebaverse-p1-{INV}"
        self.assertIn(["docker", "rm", "-f", name], docker.calls)
        probes = [c for c in docker.calls if c[:2] == ["docker", "ps"]]
        self.assertTrue(probes)
        self.assertTrue(all(c == ["docker", "ps", "-aq", "--filter", f"name=^/{name}$"] for c in probes))
        self.assertNotIn("container_leftover", run.launcher_errors)

    def test_reader_blocked_in_read_cannot_hang_timeout_path(self):
        release = threading.Event()
        self.addCleanup(release.set)

        class StuckStream:
            """read() blocks until released; close() blocks too while a read is in progress (as a real pipe can)."""
            def read(self, n):
                release.wait()
                return b""

            def close(self):
                release.wait()

        docker = FakeDocker(lambda c, k: FakeProc(c, None, StuckStream(), b"", hang=True))
        prepared = self.prepared(docker)
        box = {}
        worker = threading.Thread(target=lambda: box.setdefault("run", self.launch(prepared)), daemon=True)
        worker.start()
        worker.join(timeout=10)
        self.assertFalse(worker.is_alive(), "launch hung on a reader blocked in read()")
        run = box["run"]
        self.assertIn("timeout", run.launcher_errors)
        self.assertIn("output_invalid", run.launcher_errors)
        self.assertIn(["docker", "rm", "-f", f"sebaverse-p1-{INV}"], docker.calls)

    def test_reader_exception_after_partial_or_full_output_is_invalid(self):
        full = good_stdout()
        for exc in (OSError("pipe broke"), SystemExit(3), KeyboardInterrupt()):
            for served in (full[: len(full) // 2], full):
                with self.subTest(exc=type(exc).__name__, partial=len(served) < len(full)):
                    class Raising:
                        def __init__(self, data, err):
                            self.data, self.err, self.done = data, err, False

                        def read(self, n):
                            if not self.done:
                                self.done = True
                                return self.data
                            raise self.err

                        def close(self):
                            pass

                    docker = FakeDocker(lambda c, k, d=served, e=exc: FakeProc(c, 1, Raising(d, e), b""))
                    run = self.launch(self.prepared(docker))
                    self.assertIn("output_invalid", run.launcher_errors)
                    self.assertIn(["docker", "rm", "-f", f"sebaverse-p1-{INV}"], docker.calls)

    def test_reader_setup_failure_kills_and_reaps_client(self):
        procs = []

        def scan(c, k):
            proc = FakeProc(c, 1, good_stdout(), b"")
            procs.append(proc)
            return proc

        docker = FakeDocker(scan)
        launcher = self.prepared(docker)
        original = A3.threading.Thread.start
        self.addCleanup(setattr, A3.threading.Thread, "start", original)
        A3.threading.Thread.start = lambda self: (_ for _ in ()).throw(RuntimeError("no threads"))
        with self.assertRaises(RuntimeError):
            self.launch(launcher)
        A3.threading.Thread.start = original
        self.assertTrue(procs and procs[0].killed)
        self.assertIn(["docker", "rm", "-f", f"sebaverse-p1-{INV}"], docker.calls)

    def test_leftover_container_is_an_error(self):
        def scan(cmd, kw):
            raise subprocess.TimeoutExpired(cmd, 0)

        run = self.launch(self.prepared(FakeDocker(scan, ps_output="abc123\n")))
        self.assertIn("timeout", run.launcher_errors)
        self.assertIn("container_leftover", run.launcher_errors)

    def test_leftover_after_normal_exit_is_an_error(self):
        run = self.launch(self.prepared(FakeDocker(ps_output="abc123\n")))
        self.assertEqual(run.launcher_errors, ("container_leftover",))

    def test_runner_exception_still_removes_container(self):
        def scan(cmd, kw):
            raise OSError("daemon gone")

        docker = FakeDocker(scan)
        with self.assertRaises(OSError):
            self.launch(self.prepared(docker))
        self.assertIn(["docker", "rm", "-f", f"sebaverse-p1-{INV}"], docker.calls)

    def test_launch_error_codes_are_fixed(self):
        with self.assertRaises(ValueError):
            A3.ScanLaunchError(["anything"])
        with self.assertRaises(ValueError):
            A3.ScanLaunchError([])
        with self.assertRaises(ValueError):
            A3.ScanLaunchRefused("free text")


class HistoricalPathTests(unittest.TestCase):
    def test_auth036_run_cases_command_unchanged(self):
        cmd = A3.build_scan_command("img", "n", "/a", "/b", A3.clamscan_args_for("/sigs", "/in/x"))
        self.assertEqual(cmd[:5], ["docker", "run", "--rm", "--name", "n"])
        self.assertEqual(cmd[-8:], ["img", "--database=/sigs", *A3.CLAMSCAN_LIMIT_ARGS, "/in/x"])
        self.assertEqual(A3.IMAGE_TAG, "sebaverse-scanner-a3:candidate")


if __name__ == "__main__":
    unittest.main()
