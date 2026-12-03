"""DEV-010 R040/R046: portable synthetic negatives, never Linux qualification.

Discovery/import may not invoke a manager, start a worker, or touch controls.
Mocks exercise refusal and cleanup contracts, not kernel enforcement.
"""
import importlib.util
import ctypes
import errno
import os
from pathlib import Path
import re
import shutil
import subprocess
import stat
import signal
import socket
import sys
import tempfile
import textwrap
import types
import unittest
from unittest import mock


HELPER = Path(__file__).parents[1] / "proofs" / "restricted_worker.py"
CHILD = HELPER.with_name("restricted_worker_child.py")
WORKFLOW = Path(__file__).parents[2] / ".github" / "workflows" / "restricted-worker-proof.yml"
RUN_ID = "123456-2"


def load_helper():
    spec = importlib.util.spec_from_file_location("restricted_worker_portable", HELPER)
    module = importlib.util.module_from_spec(spec)
    with mock.patch.object(subprocess, "Popen") as popen, \
         mock.patch.object(subprocess, "run") as run, \
         mock.patch.object(os, "open") as opened, \
         mock.patch.object(os, "write") as written, \
         mock.patch.object(os, "mkdir") as mkdir, \
         mock.patch.object(os, "fork", create=True) as fork:
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        for boundary in (popen, run, opened, written, mkdir, fork):
            boundary.assert_not_called()
    return module


m = load_helper()


def load_child():
    spec = importlib.util.spec_from_file_location("restricted_child_portable", CHILD)
    module = importlib.util.module_from_spec(spec)
    with mock.patch.object(subprocess, "Popen") as popen, \
         mock.patch.object(os, "open") as opened, \
         mock.patch.object(os, "write") as written, \
         mock.patch.object(os, "fork", create=True) as fork, \
         mock.patch.object(ctypes, "CDLL") as native, \
         mock.patch.object(socket, "socket") as network, \
         mock.patch.object(signal, "alarm") as alarm:
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        for boundary in (popen, opened, written, fork, native, network, alarm):
            boundary.assert_not_called()
    return module


child = load_child()


class OwnedNameTests(unittest.TestCase):
    def test_run_and_stage_are_exactly_owned(self):
        self.assertEqual(m.validate_run_id(RUN_ID), RUN_ID)
        stage = "/run/sebaverse-worker-proof-" + RUN_ID
        self.assertEqual(m.validate_stage(stage, RUN_ID), Path(stage))

    def test_run_id_rejects_options_controls_unicode_and_unbounded_numbers(self):
        for value in ("", "0-1", "1-0", "01-2", "1-02", "-1-1", "1-1\n",
                      "1-1\x00", "1/2", "١-2", "1-2-3", "1" * 21 + "-1",
                      "1-" + "1" * 7, None, 1, True, b"1-2"):
            with self.subTest(value=value), self.assertRaises((ValueError, TypeError, m.ProofError)):
                m.validate_run_id(value)

    def test_stage_rejects_other_run_and_lexical_aliases_before_io(self):
        stage = "/run/sebaverse-worker-proof-" + RUN_ID
        for value in (stage + "/", stage + "/child", stage + "/../" + Path(stage).name,
                      stage.replace("/run/", "/tmp/"), "/run//" + Path(stage).name,
                      stage + "\n", stage.replace(RUN_ID, "123456-3"),
                      "../" + stage, None, 7):
            with self.subTest(value=value), mock.patch.object(m.os, "open") as opened:
                with self.assertRaises((ValueError, TypeError, m.ProofError)):
                    m.validate_stage(value, RUN_ID)
                opened.assert_not_called()

    def test_generated_names_are_distinct_and_tied_to_run_and_role(self):
        first = m.UnitNames(RUN_ID, "s")
        second = m.UnitNames(RUN_ID, "n")
        self.assertEqual(first.user, "sbw123456x2s")
        self.assertNotEqual(first.service, second.service)
        self.assertNotEqual(first.slice, second.slice)
        self.assertTrue(first.service.endswith(".service"))
        self.assertTrue(first.slice.endswith(".slice"))
        self.assertTrue(first.service_path.endswith("/" + first.service))
        self.assertTrue(first.slice_path.endswith("/" + first.slice))

    def test_unit_roles_cannot_target_unowned_manager_objects(self):
        for value in ("", "S", "ss", "ssh.service", "../s", "s\n", None, True):
            with self.subTest(value=value), self.assertRaises((ValueError, TypeError, m.ProofError)):
                m.UnitNames(RUN_ID, value)
        for run_id in ("0-1", "1-0", "1-2/other", "1-2\n", None):
            with self.subTest(run_id=run_id), self.assertRaises((ValueError, TypeError, m.ProofError)):
                m.UnitNames(run_id, "s")


class ManagerPropertyTests(unittest.TestCase):
    def test_properties_preserve_exact_values_and_key_set(self):
        self.assertEqual(m.parse_properties("MainPID=123\nActiveState=active\n",
                                            {"MainPID", "ActiveState"}),
                         {"MainPID": "123", "ActiveState": "active"})

    def test_properties_reject_duplicate_missing_extra_and_malformed_records(self):
        for text in ("", "MainPID=123\n", "MainPID=123\nMainPID=123\nActiveState=active\n",
                     "MainPID=123\nActiveState=active\nOther=value\n",
                     "MainPID 123\nActiveState=active\n", "MainPID=123\n\nActiveState=active\n",
                     "MainPID=123\x00\nActiveState=active\n", "x" * 100000,
                     None, b"MainPID=123"):
            with self.subTest(text=repr(text)[:100]), self.assertRaises((ValueError, TypeError, m.ProofError)):
                m.parse_properties(text, {"MainPID", "ActiveState"})

    def test_membership_binds_one_unified_record_to_exact_service(self):
        names = m.UnitNames(RUN_ID, "s")
        self.assertIsNotNone(m.parse_membership("0::" + names.service_path + "\n", names))
        other = m.UnitNames(RUN_ID, "n")
        for path in ("/", names.slice_path, other.service_path,
                     names.service_path + "/child", names.service_path + "/../other",
                     names.service_path.replace("/", "//", 1)):
            with self.subTest(path=path), self.assertRaises((ValueError, TypeError, m.ProofError)):
                m.parse_membership("0::" + path + "\n", names)
        valid = "0::" + names.service_path + "\n"
        for text in ("", valid + valid, "1:cpu:/other\n" + valid,
                     valid.replace("0::", "1::"), valid + "garbage\n", None):
            with self.subTest(text=text), self.assertRaises((ValueError, TypeError, m.ProofError)):
                m.parse_membership(text, names)

    def test_population_requires_explicit_valid_recursive_population(self):
        self.assertEqual(m.parse_populated("populated 0\nfrozen 0\n"), 0)
        self.assertEqual(m.parse_populated("populated 1\n"), 1)
        for text in ("", "frozen 0\n", "populated 0\npopulated 0\n",
                     "populated 1\npopulated 0\n", "populated 2\n", "populated -1\n",
                     "populated ٠\n", "populated +0\n", "populated 0 extra\n",
                     "populated 0\nfrozen 0\nfrozen 0\n", "populated 0\x00\n",
                     "populated 0\n" + "x" * 100000, None, b"populated 0\n"):
            with self.subTest(text=repr(text)[:100]), self.assertRaises((ValueError, TypeError, m.ProofError)):
                m.parse_populated(text)


def identity_status(uid=61111, gid=61112):
    return (f"Name:\tsynthetic\nUid:\t{uid}\t{uid}\t{uid}\t{uid}\n"
            f"Gid:\t{gid}\t{gid}\t{gid}\t{gid}\nGroups:\t{gid}\n" +
            "".join(f"{key}:\t0000000000000000\n" for key in
                    ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb")) +
            "NoNewPrivs:\t1\nSeccomp:\t2\n")


class IdentityTests(unittest.TestCase):
    def test_live_status_accepts_only_unprivileged_equal_four_ids(self):
        self.assertEqual(m.validate_identity(identity_status()), (61111, 61112))
        self.assertEqual(m.validate_identity(identity_status().replace("Groups:\t61112", "Groups:")),
                         (61111, 61112))

    def test_uid_and_gid_root_saved_filesystem_or_extra_ids_fail(self):
        for key, number in (("Uid", 61111), ("Gid", 61112)):
            original = f"{key}:\t{number}\t{number}\t{number}\t{number}"
            for fields in ((0, 0, 0, 0), (number, number, 0, number),
                           (number, number, number, 0), (number, number, number),
                           (number,) * 5, (number, number, number, number + 1)):
                text = identity_status().replace(original, key + ":\t" + "\t".join(map(str, fields)))
                with self.subTest(key=key, fields=fields), self.assertRaises((ValueError, m.ProofError)):
                    m.validate_identity(text)

    def test_supplementary_group_or_any_capability_rejects_release(self):
        for replacement in ("Groups:\t0", "Groups:\t61112 61113", "Groups:\t61112 61112",
                            "Groups:\t-1", "Groups:\t+61112"):
            with self.subTest(replacement=replacement), self.assertRaises((ValueError, m.ProofError)):
                m.validate_identity(identity_status().replace("Groups:\t61112", replacement))
        for key in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"):
            for value in ("0000000000000001", "ffffffffffffffff", "0x0", "-1", ""):
                with self.subTest(key=key, value=value), self.assertRaises((ValueError, m.ProofError)):
                    m.validate_identity(identity_status().replace(key + ":\t0000000000000000",
                                                                 key + ":\t" + value))

    def test_missing_duplicate_or_unenforced_status_fields_fail(self):
        for key in ("Uid", "Gid", "Groups", "CapInh", "CapPrm", "CapEff", "CapBnd",
                    "CapAmb", "NoNewPrivs", "Seccomp"):
            lines = identity_status().splitlines(keepends=True)
            line = next(line for line in lines if line.startswith(key + ":"))
            for text in (identity_status().replace(line, ""), identity_status() + line):
                with self.subTest(key=key, text=text), self.assertRaises((ValueError, m.ProofError)):
                    m.validate_identity(text)
        for original, replacement in (("NoNewPrivs:\t1", "NoNewPrivs:\t0"),
                                      ("Seccomp:\t2", "Seccomp:\t0"),
                                      ("Seccomp:\t2", "Seccomp:\t1")):
            with self.subTest(replacement=replacement), self.assertRaises((ValueError, m.ProofError)):
                m.validate_identity(identity_status().replace(original, replacement))

    def test_status_control_characters_unbounded_and_non_text_fail(self):
        for text in (identity_status().replace("61111", "+61111"),
                     identity_status().replace("61111", "٦١١١١"),
                     identity_status().replace("61111", "61111\x00"),
                     "x" * 1000000, None, b"Uid: 1 1 1 1"):
            with self.subTest(text=repr(text)[:100]), self.assertRaises((ValueError, TypeError, m.ProofError)):
                m.validate_identity(text)

    def test_start_time_handles_spaces_and_closing_parenthesis_in_comm(self):
        # Fields 3..21, then starttime (field22), with ordinary trailing fields.
        text = "123 (authored ) worker) S " + " ".join(["1"] * 18) + " 777 0 0\n"
        self.assertEqual(m.parse_start_time(text, 123), 777)
        for changed in (text.replace("123 (", "124 (", 1), "", "123 (missing",
                        text.replace("777", "0"), text.replace("777", "-1"),
                        text.replace("777", "+777"), text.replace("777", "٧٧٧")):
            with self.subTest(text=changed), self.assertRaises((ValueError, m.ProofError)):
                m.parse_start_time(changed, 123)


class PreflightBoundaryTests(unittest.TestCase):
    def test_non_linux_root_or_mixed_credentials_deny_before_observation(self):
        for platform, uid, euid, gid, egid in (("darwin", 1000, 1000, 1000, 1000),
                                             ("linux", 0, 0, 0, 0),
                                             ("linux", 1000, 0, 1000, 1000),
                                             ("linux", 1000, 1000, 1000, 0)):
            with self.subTest(platform=platform, uid=uid, euid=euid, gid=gid, egid=egid), \
                 mock.patch.object(m.sys, "platform", platform), \
                 mock.patch.object(m.os, "getuid", return_value=uid), \
                 mock.patch.object(m.os, "geteuid", return_value=euid), \
                 mock.patch.object(m.os, "getgid", return_value=gid), \
                 mock.patch.object(m.os, "getegid", return_value=egid), \
                 mock.patch.object(m, "read_text") as read, \
                 mock.patch.object(m, "_protected_route") as route, \
                 mock.patch.object(m, "_staging") as staging, \
                 mock.patch.object(m.subprocess, "run") as run:
                with self.assertRaises(m.ProofError):
                    m._preflight(Path("/run/sebaverse-worker-proof-" + RUN_ID))
                for boundary in (read, route, staging, run):
                    boundary.assert_not_called()

    def test_staging_owner_writable_or_symlink_directory_rejects(self):
        for uid, gid, mode in ((1000, 0, stat.S_IFDIR | 0o755),
                               (0, 1000, stat.S_IFDIR | 0o755),
                               (0, 0, stat.S_IFDIR | 0o775),
                               (0, 0, stat.S_IFDIR | 0o757),
                               (0, 0, stat.S_IFLNK | 0o777),
                               (0, 0, stat.S_IFREG | 0o444)):
            path = mock.Mock()
            path.lstat.return_value = mock.Mock(st_uid=uid, st_gid=gid, st_mode=mode)
            with self.subTest(uid=uid, gid=gid, mode=mode), self.assertRaises(m.ProofError):
                m._protected(path)

    def test_read_observation_is_bounded_and_encoding_errors_fail(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "authored-observation"
            path.write_bytes(b"populated 0\n")
            self.assertEqual(m.read_text(path, 12), "populated 0\n")
            for data in (b"x" * 13, b"\xff"):
                path.write_bytes(data)
                with self.subTest(data=data), self.assertRaises((m.ProofError, UnicodeError)):
                    m.read_text(path, 12)
            path.unlink()
            with self.assertRaises(FileNotFoundError):
                m.read_text(path, 12)


class ManagerCallTests(unittest.TestCase):
    def test_calls_bound_deadline_environment_and_descriptor_inheritance(self):
        result = subprocess.CompletedProcess(["synthetic"], 0, b"ok", b"")
        with mock.patch.object(m.subprocess, "run", return_value=result) as run:
            self.assertIs(m.Manager().call(["/authored/observation"], timeout=3), result)
        self.assertEqual(run.call_args.args, (["/authored/observation"],))
        options = run.call_args.kwargs
        self.assertEqual(options["timeout"], 3)
        self.assertTrue(options["close_fds"])
        self.assertEqual(options["stdin"], subprocess.DEVNULL)
        self.assertEqual(options["env"], m.ENVIRONMENT)
        self.assertNotIn("shell", options)
        self.assertNotIn("pass_fds", options)

    def test_manager_timeout_os_error_and_oversized_output_fail(self):
        for error in (OSError("authored"), subprocess.TimeoutExpired(["authored"], 1)):
            with self.subTest(error=error), mock.patch.object(m.subprocess, "run", side_effect=error):
                with self.assertRaises(m.ProofError):
                    m.Manager().call(["/authored/observation"])
        for stdout, stderr in ((b"x" * (m.LIMIT + 1), b""), (b"", b"x" * (m.LIMIT + 1))):
            with self.subTest(stdout=len(stdout), stderr=len(stderr)), \
                 mock.patch.object(m.subprocess, "run", return_value=
                                   subprocess.CompletedProcess([], 0, stdout, stderr)):
                with self.assertRaises(m.ProofError):
                    m.Manager().call(["/authored/observation"])

    def test_unknown_lookup_error_does_not_prove_unit_absence(self):
        manager = m.Manager()
        name = m.UnitNames(RUN_ID, "n").service
        for result in (subprocess.CompletedProcess([], 1, b"", b"Access denied"),
                       subprocess.CompletedProcess([], 2, b"", b""),
                       subprocess.CompletedProcess([], 1, b"", b"Call failed: Unit other not loaded.")):
            with self.subTest(result=result), mock.patch.object(manager, "call", return_value=result):
                with self.assertRaises(m.ProofError):
                    manager.absent(name)

    def test_owned_refuses_wrong_description_or_nontransient_unit(self):
        names = m.UnitNames(RUN_ID, "n")
        manager = m.Manager()
        for description, transient in (("other", "yes"), (names.description, "no")):
            output = f"LoadState=loaded\nDescription={description}\nTransient={transient}\n".encode()
            with self.subTest(description=description, transient=transient), \
                 mock.patch.object(manager, "absent", return_value=False), \
                 mock.patch.object(manager, "call", return_value=subprocess.CompletedProcess([], 0, output, b"")):
                with self.assertRaises(m.ProofError):
                    manager.owned(names.service, names)


def immediate_wait(predicate, seconds, code):
    value = predicate()
    m.require(value, code)
    return value


class PartialStartupCleanupTests(unittest.TestCase):
    def setUp(self):
        self.names = m.UnitNames(RUN_ID, "n")
        self.manager = mock.Mock(spec=m.Manager)
        self.worker = m.Worker(self.manager, self.names)

        def owned(name, names, *keys):
            self.assertEqual(names, self.names)
            self.assertIn(name, (self.names.slice, self.names.service))
            if name == self.names.service:
                return None
            return {"ActiveState": "active", "ControlGroup": self.names.slice_path}

        self.manager.owned.side_effect = owned
        self.manager.absent.return_value = True

    def test_failed_live_identity_check_prevents_source_release(self):
        api = mock.Mock()
        with mock.patch.object(self.worker, "active", side_effect=m.ProofError("worker_identity_changed")):
            with self.assertRaises(m.ProofError):
                self.worker.release(api, 987, mock.Mock())
        api._send.assert_not_called()
        api.send_source.assert_not_called()

    def test_failed_launch_closes_endpoint_and_cleans_only_attempted_owned_slice(self):
        api = mock.Mock()
        channel = mock.Mock()
        endpoint = mock.MagicMock()
        api.create_channel.return_value = (channel, endpoint)
        identity = mock.Mock(device=11, inode=12, byte_count=13, sha256="0" * 64)
        self.manager.launch.side_effect = OSError("authored launch failure")
        with mock.patch.object(m, "_file_absent", return_value=True), \
             mock.patch.object(m, "read_text", side_effect=lambda path:
                               "0::/supervisor\n" if str(path) == "/proc/self/cgroup" else "populated 0\n"), \
             mock.patch.object(m, "_wait_for", side_effect=immediate_wait):
            with self.assertRaises(OSError):
                self.worker.start(api, Path("/unused/stage"), 987, identity)
            self.assertTrue(self.worker.slice_attempted)
            self.assertTrue(self.worker.service_attempted)
            self.assertIsNone(self.worker.launcher)
            receipt = self.worker.cleanup()
        endpoint.__exit__.assert_called_once()
        channel.close.assert_called_once()
        self.assertEqual(self.manager.action.call_args_list, [mock.call("stop", self.names.slice)])
        self.assertEqual(receipt, {"recursive_populated_zero": True, "slice_removed": True})
        api.send_source.assert_not_called()

    def test_missing_events_still_attempts_slice_stop_but_never_passes_cleanup(self):
        self.worker.slice_attempted = True
        with mock.patch.object(m, "_file_absent", return_value=True), \
             mock.patch.object(m, "read_text", side_effect=FileNotFoundError("authored")), \
             mock.patch.object(m, "_wait_for", side_effect=immediate_wait):
            with self.assertRaisesRegex(m.ProofError, "slice_cleanup_failed"):
                self.worker.cleanup()
        self.manager.action.assert_called_once_with("stop", self.names.slice)

    def test_ownership_failure_never_stops_foreign_objects_and_still_closes_channel(self):
        self.worker.slice_attempted = self.worker.service_attempted = True
        self.worker.channel = mock.Mock()
        self.manager.owned.side_effect = m.ProofError("unit_not_owned")
        with mock.patch.object(m, "_file_absent", return_value=True):
            with self.assertRaises(m.ProofError):
                self.worker.cleanup()
        self.manager.action.assert_not_called()
        self.worker.channel.close.assert_called_once()

    def test_failed_launcher_reap_still_rechecks_service_and_stops_slice(self):
        self.worker.slice_attempted = self.worker.service_attempted = True
        launcher = self.worker.launcher = mock.Mock()
        launcher.wait.side_effect = [subprocess.TimeoutExpired(["authored"], 4), 0]
        with mock.patch.object(m, "_file_absent", return_value=True), \
             mock.patch.object(m, "read_text", return_value="populated 0\n"), \
             mock.patch.object(m, "_wait_for", side_effect=immediate_wait):
            with self.assertRaisesRegex(m.ProofError, "launcher_cleanup_failed"):
                self.worker.cleanup()
        launcher.kill.assert_called_once()
        self.assertEqual(launcher.wait.call_args_list, [mock.call(timeout=4), mock.call(timeout=3)])
        service_lookups = [call for call in self.manager.owned.call_args_list if call.args[0] == self.names.service]
        self.assertEqual(len(service_lookups), 2)
        self.manager.action.assert_called_once_with("stop", self.names.slice)

    def test_keyboard_interrupt_during_reap_still_rechecks_service_and_stops_slice(self):
        self.worker.slice_attempted = self.worker.service_attempted = True
        self.worker.launcher = mock.Mock()
        self.worker.launcher.wait.side_effect = KeyboardInterrupt
        self.worker.channel = mock.Mock()
        with mock.patch.object(m, "_file_absent", return_value=True), \
             mock.patch.object(m, "read_text", return_value="populated 0\n"), \
             mock.patch.object(m, "_wait_for", side_effect=immediate_wait):
            with self.assertRaisesRegex(m.ProofError, "cleanup_interrupted"):
                self.worker.cleanup()
        self.manager.action.assert_called_once_with("stop", self.names.slice)
        self.worker.channel.close.assert_called_once()
        service_lookups = [call for call in self.manager.owned.call_args_list if call.args[0] == self.names.service]
        self.assertEqual(len(service_lookups), 2)


class OrchestrationTests(unittest.TestCase):
    def test_all_cases_cleanup_and_cancellation_takes_explicit_transition(self):
        # Replace the staged import closure and every OS/worker boundary. This
        # exercises orchestration only, never transfer or containment semantics.
        api = mock.Mock()
        source = mock.Mock(parser_fd=987, scanner_fd=988, byte_count=64, sha256="0" * 64)
        context = mock.MagicMock()
        context.__enter__.return_value = source
        create_source = mock.Mock(return_value=context)
        workers_package = types.ModuleType("workers")
        parser_package = types.ModuleType("workers.parser")
        parser_package.source_channel = api
        digital = types.ModuleType("workers.parser.digital_pdf")
        digital.PARSER_ID = "authored-parser-id"
        sealed = types.ModuleType("workers.parser.sealed_source")
        sealed.create_source = create_source
        modules = {"workers": workers_package, "workers.parser": parser_package,
                   "workers.parser.digital_pdf": digital, "workers.parser.sealed_source": sealed}
        workers = {}
        events = []

        def make_worker(manager, names):
            worker = mock.Mock(names=names, start_time=123)
            worker.peer = mock.Mock(pid=100 + len(workers), uid=61000 + len(workers), gid=62000 + len(workers))
            worker.active.side_effect = lambda api: (events.append((names.role, "active")) or worker.peer)
            worker.release.side_effect = lambda *args: events.append((names.role, "release"))
            worker.cleanup.side_effect = lambda: (events.append((names.role, "cleanup")) or {"cleaned": True})
            worker.launcher.wait.return_value = 0
            workers[names.role] = worker
            return worker

        receipt = {"cases": []}
        with mock.patch.dict(sys.modules, modules), \
             mock.patch.object(m.sys, "path", list(sys.path)), \
             mock.patch.object(m, "Manager") as manager, \
             mock.patch.object(m, "Worker", side_effect=make_worker), \
             mock.patch.object(m.os, "fchmod"), \
             mock.patch.object(m.os, "fstat", return_value=mock.Mock(st_uid=1000, st_mode=stat.S_IFREG | 0o400, st_dev=11, st_ino=12)), \
             mock.patch.object(m.os, "getuid", return_value=1000), \
             mock.patch.object(m.os, "get_inheritable", return_value=False), \
             mock.patch.object(m, "_wait_for", side_effect=immediate_wait), \
             mock.patch.object(m, "_exited", return_value=True), \
             mock.patch.object(m, "_receive_marker"):
            m._run(Path("/unused/stage"), RUN_ID, receipt)
        self.assertEqual([case["case"] for case in receipt["cases"]],
                         ["normal", "direct_exit", "cancellation", "timeout"])
        self.assertTrue(receipt["cases"][2]["synthetic_cancellation"])
        self.assertTrue(all(case["cleaned"] and case["unaffected_sibling"] for case in receipt["cases"]))
        self.assertEqual(receipt["sibling_cleanup"], {"cleaned": True})
        for worker in workers.values():
            worker.cleanup.assert_called_once()
        workers["d"].direct_exit.assert_called_once_with(api)
        workers["t"].timeout.assert_called_once_with()
        self.assertEqual([event for event in events if event[0] == "c"],
                         [("c", "active"), ("c", "release"), ("c", "active"), ("c", "cleanup")])
        manager.return_value.call.assert_not_called()


class ChildDenialTests(unittest.TestCase):
    def test_denied_open_closes_unexpected_success_and_fails(self):
        with mock.patch.object(child.os, "open", return_value=987) as opened, \
             mock.patch.object(child.os, "close") as closed:
            with self.assertRaisesRegex(ValueError, "fixture_denial_missing"):
                child.denied_open("/authored/canary", os.O_RDONLY)
        opened.assert_called_once_with("/authored/canary", os.O_RDONLY | os.O_CLOEXEC)
        closed.assert_called_once_with(987)

    def test_denied_open_expected_error_passes_unexpected_error_fails(self):
        for code in (errno.EACCES, errno.EPERM, errno.EROFS):
            with self.subTest(code=code), \
                 mock.patch.object(child.os, "open", side_effect=OSError(code, "authored")), \
                 mock.patch.object(child.os, "close") as closed:
                child.denied_open("/authored/canary", os.O_RDONLY)
                closed.assert_not_called()
        for code in (errno.ENOENT, errno.EMFILE, errno.EINTR):
            with self.subTest(code=code), \
                 mock.patch.object(child.os, "open", side_effect=OSError(code, "authored")), \
                 mock.patch.object(child.os, "close") as closed:
                with self.assertRaisesRegex(ValueError, "fixture_check_failed"):
                    child.denied_open("/authored/canary", os.O_RDONLY)
                closed.assert_not_called()

    def test_extra_inherited_descriptor_fails_before_any_denial_probe(self):
        identity = mock.Mock(device=11, inode=12)
        inspection = mock.MagicMock()
        entries = []
        # Five observed FDs: stdio, one inspection FD, and a forbidden inherited FD.
        for fd in (0, 1, 2, 3, 4):
            entry = mock.Mock()
            entry.name = str(fd)
            entries.append(entry)
        inspection.__enter__.return_value = iter(entries)
        with mock.patch.object(child.os, "scandir", return_value=inspection), \
             mock.patch.object(child.os, "fstat", return_value=mock.Mock(st_dev=21, st_ino=22)), \
             mock.patch.object(child, "denied_open") as opened, \
             mock.patch.object(child, "_denied_namespaces_and_mount") as namespaces, \
             mock.patch.object(child, "_deny_manager_and_ip") as network:
            with self.assertRaisesRegex(ValueError, "fixture_check_failed"):
                child._pre_transfer(Path("/unused/stage"), "sbw123456x2n", "n", 123, 987, identity)
        for boundary in (opened, namespaces, network):
            boundary.assert_not_called()


class WorkflowCleanupContractTests(unittest.TestCase):
    """Portable contract checks for the authorized-branch proof workflow."""

    @classmethod
    def _workflow_text(cls):
        return WORKFLOW.read_text(encoding="utf-8")

    @classmethod
    def _extract_run_script(cls, text):
        lines = text.splitlines()
        for index, line in enumerate(lines):
            if re.match(r"^(\s*)run:\s*\|\s*$", line):
                base_indent = len(line) - len(line.lstrip(" "))
                body = []
                for item in lines[index + 1:]:
                    if item.strip() == "":
                        body.append("")
                    elif (len(item) - len(item.lstrip(" "))) > base_indent:
                        body.append(item)
                    else:
                        break
                return textwrap.dedent("\n".join(body)) + "\n"
        raise AssertionError("run: | block not found in workflow")

    @classmethod
    def _extract_cleanup_fn(cls, script):
        match = re.search(r"^cleanup\(\) \{\n.*?\n\}\n", script, re.MULTILINE | re.DOTALL)
        if not match:
            raise AssertionError("cleanup() function not found in run script")
        return match.group(0)

    def test_trigger_branch_timeout_and_pinned_actions(self):
        text = self._workflow_text()
        on_match = re.search(r"^on:\n(.*?)(?=^[A-Za-z0-9_-]+:|\Z)", text, re.MULTILINE | re.DOTALL)
        self.assertIsNotNone(on_match)
        on_lines = [line for line in on_match.group(0).splitlines() if line.strip() and not line.lstrip().startswith("#")]
        self.assertEqual(
            on_lines,
            ["on:", "  push:", "    branches:", "      - codex/worker-proof-authorized-20261203-r2"],
        )
        self.assertNotIn("codex/worker-proof-authorized-20261203\n", text)
        self.assertNotIn("codex/cgroup-proof-authorized-20261202", text)
        self.assertRegex(text, r"(?m)^\s+timeout-minutes:\s+6\s*$")
        for action in ("actions/checkout", "actions/upload-artifact"):
            self.assertEqual(len(re.findall(rf"uses:\s+{re.escape(action)}@[0-9a-f]{{40}}\b", text)), 1)
        for ref in re.findall(r"uses:\s+([^\s]+)", text):
            self.assertRegex(ref, r"^[^@]+@[0-9a-f]{40}$")

    def test_cleanup_checks_busctl_not_loaded_before_systemctl_show(self):
        cleanup = self._extract_cleanup_fn(self._extract_run_script(self._workflow_text()))
        markers = [
            "busctl --system --timeout=3s call",
            'org.freedesktop.systemd1.Manager GetUnit s "$unit"',
            '"Call failed: Unit $unit not loaded."',
            'systemctl show "$unit" --property=LoadState --value',
        ]
        positions = [cleanup.find(marker) for marker in markers]
        self.assertTrue(all(pos != -1 for pos in positions), f"missing marker in cleanup(): {positions}")
        self.assertEqual(positions, sorted(positions))
        self.assertIn("continue", cleanup[positions[2]:positions[3]])

    def test_cleanup_emits_stderr_reason_codes_with_nonzero_result(self):
        cleanup = self._extract_cleanup_fn(self._extract_run_script(self._workflow_text()))
        for code in (
            "cleanup: unit_lookup_uncertain",
            "cleanup: unit_not_owned",
            "cleanup: stop_failed",
            "cleanup: rmdir_failed",
        ):
            with self.subTest(code=code):
                self.assertRegex(cleanup, rf'echo "{re.escape(code)}[^"\n]*" >&2\n\s*result=1\b')

    def test_extracted_run_script_passes_bash_syntax_check(self):
        bash = shutil.which("bash")
        if bash is None:
            self.skipTest("bash not available")
        script = self._extract_run_script(self._workflow_text())
        proc = subprocess.run([bash, "-n"], input=script, text=True, capture_output=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr)


if __name__ == "__main__":
    unittest.main()
