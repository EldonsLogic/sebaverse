"""DEV-010 R040/R046 portable negatives; mocks/tmp files are NOT kernel proof.

Import and discovery cannot bootstrap a privileged experiment. These original
fixtures contain no learner/source data and never write a real cgroup.
"""
import importlib.util
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


UNIT = "sebaverse-cgroup-proof-123456-2.service"
HELPER = Path(__file__).parents[1] / "proofs" / "cgroup_teardown.py"


def load_helper():
    spec = importlib.util.spec_from_file_location("cgroup_teardown_portable", HELPER)
    module = importlib.util.module_from_spec(spec)
    # Block effects even during discovery. Source loading itself uses the loader,
    # not os.open; none of these boundaries may be used by the imported helper.
    with mock.patch.object(os, "fork", create=True) as fork, \
         mock.patch.object(os, "open") as opened, \
         mock.patch.object(os, "write") as write, \
         mock.patch.object(os, "mkdir") as mkdir, \
         mock.patch.object(subprocess, "Popen") as popen:
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        for boundary in (fork, opened, write, mkdir, popen):
            boundary.assert_not_called()
    return module


m = load_helper()


class ParsingTests(unittest.TestCase):
    def test_unit_trusted_decimal_ids(self):
        self.assertEqual(m.validate_unit(UNIT), UNIT)

    def test_unit_rejects_paths_and_unrelated_services(self):
        for unit in ("/", "../" + UNIT, "/" + UNIT, UNIT + "/supervisor",
                     "ssh.service", "sebaverse-cgroup-proof-1.service",
                     "sebaverse-cgroup-proof-a-2.service", UNIT + "\n",
                     "sebaverse-cgroup-proof-1-2.service\x00", UNIT.upper()):
            with self.subTest(unit=unit), self.assertRaises(ValueError):
                m.validate_unit(unit)

    def test_unit_rejects_non_strings(self):
        for unit in (None, 1, True, b"sebaverse-cgroup-proof-1-2.service", [UNIT]):
            with self.subTest(unit=unit), self.assertRaises((TypeError, ValueError)):
                m.validate_unit(unit)

    def test_membership_returns_all_validated_components(self):
        text = f"0::/system.slice/{UNIT}/supervisor\n"
        self.assertEqual(m.parse_membership(text, UNIT),
                         ("system.slice", UNIT, "supervisor"))

    def test_membership_rejects_root_ancestor_or_other_unit(self):
        for path in ("/", f"/{UNIT}", "/supervisor", f"/{UNIT}x/supervisor",
                     "/sebaverse-cgroup-proof-123456-3.service/supervisor",
                     f"/{UNIT}/supervisor/child", f"/{UNIT}/job-deadbeef"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                m.parse_membership(f"0::{path}\n", UNIT)

    def test_membership_rejects_lexical_traversal_and_controls(self):
        for path in (f"/../{UNIT}/supervisor", f"/./{UNIT}/supervisor",
                     f"//{UNIT}/supervisor", f"/{UNIT}//supervisor",
                     f"/{UNIT}/supervisor/", f"/x\x00/{UNIT}/supervisor"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                m.parse_membership(f"0::{path}\n", UNIT)

    def test_membership_requires_one_unified_record(self):
        valid = f"0::/{UNIT}/supervisor\n"
        for text in ("", valid + valid, "1:cpu:/other\n" + valid,
                     f"1::/{UNIT}/supervisor", f"0:cpu:/{UNIT}/supervisor",
                     f"0::{UNIT}/supervisor", "garbage", valid + "garbage\n"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                m.parse_membership(text, UNIT)

    def test_membership_rejects_non_string_inputs(self):
        for text in (None, b"0::/", 0, True):
            with self.subTest(text=text), self.assertRaises((TypeError, ValueError)):
                m.parse_membership(text, UNIT)

    def test_events_requires_explicit_recursive_population_state(self):
        self.assertEqual(m.parse_events("populated 0\nfrozen 0\n"),
                         {"populated": 0, "frozen": 0})
        self.assertEqual(m.parse_events("populated 1\n")["populated"], 1)

    def test_events_rejects_absent_or_duplicate_population(self):
        for text in ("", "frozen 0\n", "populated 0\npopulated 0\n",
                     "populated 1\npopulated 0\n", "populated 0\nfrozen 0\nfrozen 0\n"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                m.parse_events(text)

    def test_events_rejects_malformed_and_unsafe_values(self):
        for text in ("populated 2", "populated -1", "populated +0", "populated 0.0",
                     "populated ٠", "populated", "populated 0 extra",
                     "populated 0\nbad-key 0", "populated 0\nfrozen -1",
                     "populated 0\nfrözen 0", "populated 0\nfrozen\x00 0"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                m.parse_events(text)

    def test_events_rejects_non_string_inputs(self):
        for text in (None, b"populated 0\n", 0, True):
            with self.subTest(text=text), self.assertRaises((TypeError, ValueError)):
                m.parse_events(text)

    def test_event_and_membership_input_bounds_fail_closed(self):
        with self.assertRaises(ValueError):
            m.parse_events("populated 0\n" + "frozen 0\n" * 1024)
        with self.assertRaises(ValueError):
            m.parse_membership(f"0::/{'x' * 4096}/{UNIT}/supervisor\n", UNIT)

    def test_mountinfo_accepts_only_expected_v2_mount(self):
        text = ("25 1 0:22 / /proc rw - proc proc rw\n"
                "36 25 0:32 / /sys/fs/cgroup rw,nosuid,nodev,noexec - cgroup2 cgroup rw\n")
        self.assertEqual(m.parse_mountinfo(text), ("sys", "fs", "cgroup"))

    def test_mountinfo_rejects_missing_alternate_or_ambiguous_mounts(self):
        valid = "36 25 0:32 / /sys/fs/cgroup rw - cgroup2 cgroup rw\n"
        for text in ("", "garbage", valid.replace("cgroup2", "cgroup"),
                     valid.replace("/sys/fs/cgroup", "/tmp/cgroup"), valid + valid,
                     valid.replace(" / /sys", " /nested /sys")):
            with self.subTest(text=text), self.assertRaises(ValueError):
                m.parse_mountinfo(text)


class ControlBoundaryTests(unittest.TestCase):
    """Ordinary temporary files exercise I/O denial, never cgroup semantics."""

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)
        self.fd = os.open(self.directory, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, self.fd)

    def test_bounded_control_read_and_write_at_owned_directory(self):
        control = self.directory / "cgroup.events"
        control.write_text("populated 0\n", encoding="ascii")
        self.assertEqual(m.read_control(self.fd, "cgroup.events"), "populated 0\n")
        kill = self.directory / "cgroup.kill"
        kill.write_text("", encoding="ascii")
        m.write_control(self.fd, "cgroup.kill", "1")
        self.assertEqual(kill.read_text(encoding="ascii").strip(), "1")

    def test_control_missing_and_permission_errors_propagate(self):
        with self.assertRaises(OSError):
            m.read_control(self.fd, "cgroup.events")
        with mock.patch.object(m.os, "open", side_effect=PermissionError("synthetic")):
            with self.assertRaises(OSError):
                m.write_control(self.fd, "cgroup.kill", "1")

    def test_control_symlinks_are_not_followed(self):
        outside = self.directory / "untouched"
        outside.write_text("unchanged", encoding="ascii")
        (self.directory / "cgroup.events").symlink_to(outside)
        (self.directory / "cgroup.kill").symlink_to(outside)
        with self.assertRaises((OSError, ValueError, RuntimeError)):
            m.read_control(self.fd, "cgroup.events")
        with self.assertRaises((OSError, ValueError, RuntimeError)):
            m.write_control(self.fd, "cgroup.kill", "1")
        self.assertEqual(outside.read_text(encoding="ascii"), "unchanged")

    def test_control_rejects_traversal_or_arbitrary_names_before_open(self):
        for name in ("../cgroup.kill", "/cgroup.kill", ".", "", "unrelated",
                     "cgroup.kill/child", "cgroup.kill\x00"):
            with self.subTest(name=name), mock.patch.object(m.os, "open") as opened:
                with self.assertRaises((TypeError, ValueError, RuntimeError)):
                    m.write_control(self.fd, name, "1")
                opened.assert_not_called()

    def test_control_oversized_and_invalid_encoding_reads_fail(self):
        control = self.directory / "cgroup.events"
        for content in (b"x" * 4097, b"populated 0\n\xff"):
            with self.subTest(length=len(content)):
                control.write_bytes(content)
                with self.assertRaises((ValueError, RuntimeError, UnicodeError)):
                    m.read_control(self.fd, "cgroup.events")

    def test_control_short_write_is_failure_and_descriptor_closed(self):
        with mock.patch.object(m.os, "open", return_value=101), \
             mock.patch.object(m.os, "write", return_value=0), \
             mock.patch.object(m.os, "close") as closed:
            with self.assertRaises(RuntimeError):
                m.write_control(self.fd, "cgroup.kill", "1")
            closed.assert_called_once_with(101)

    def test_non_linux_preflight_denies_before_open_fork_or_write(self):
        with mock.patch.object(m.platform, "system", return_value="Darwin"), \
             mock.patch.object(m.os, "fork", create=True) as fork, \
             mock.patch.object(m.os, "open") as opened, \
             mock.patch.object(m.os, "write") as write:
            with self.assertRaises((ValueError, RuntimeError)):
                m.preflight(UNIT)
            for boundary in (fork, opened, write):
                boundary.assert_not_called()

    def test_root_preflight_denies_before_open_fork_or_write(self):
        with mock.patch.object(m.platform, "system", return_value="Linux"), \
             mock.patch.object(m.os, "geteuid", return_value=0, create=True), \
             mock.patch.object(m.os, "fork", create=True) as fork, \
             mock.patch.object(m.os, "open") as opened, \
             mock.patch.object(m.os, "write") as write:
            with self.assertRaises((ValueError, RuntimeError)):
                m.preflight(UNIT)
            for boundary in (fork, opened, write):
                boundary.assert_not_called()

    def test_missing_delegation_denies_before_fork_or_control_write(self):
        mount = "36 25 0:32 / /sys/fs/cgroup rw - cgroup2 cgroup rw\n"
        membership = f"0::/system.slice/{UNIT}/supervisor\n"
        for owner, controllers in ((0, "pids"), (1000, "cpu memory")):
            with self.subTest(owner=owner, controllers=controllers), \
                 mock.patch.object(m.platform, "system", return_value="Linux"), \
                 mock.patch.object(m.os, "geteuid", return_value=1000, create=True), \
                 mock.patch.object(m.Path, "read_text", side_effect=[mount, membership]), \
                 mock.patch.object(m, "_directory", side_effect=range(100, 120)), \
                 mock.patch.object(m.os, "fstat", return_value=mock.Mock(st_uid=owner)), \
                 mock.patch.object(m.os, "close"), \
                 mock.patch.object(m, "read_control", side_effect=lambda fd, name:
                                   "domain\n" if name == "cgroup.type" else controllers), \
                 mock.patch.object(m.os, "fork", create=True) as fork, \
                 mock.patch.object(m.os, "open") as opened, \
                 mock.patch.object(m.os, "write") as write, \
                 mock.patch.object(m, "write_control") as control_write, \
                 mock.patch.object(m.subprocess, "run") as run:
                with self.assertRaises(RuntimeError):
                    m.preflight(UNIT)
                for boundary in (fork, opened, write, control_write, run):
                    boundary.assert_not_called()

    def test_preflight_needs_no_unit_root_kill_write_authority(self):
        # All directory/control/metadata boundaries are mocked. The unit root is
        # never a kill target; only subsequently created jobs need that authority.
        mount = "36 25 0:32 / /sys/fs/cgroup rw - cgroup2 cgroup rw\n"
        membership = f"0::/system.slice/{UNIT}/supervisor\n"
        controls = {"cgroup.type": "domain\n", "cgroup.controllers": "pids\n",
                    "cgroup.procs": "", "cgroup.events": "populated 1\n"}
        with mock.patch.object(m.platform, "system", return_value="Linux"), \
             mock.patch.object(m.platform, "release", return_value="synthetic-kernel"), \
             mock.patch.object(m.os, "geteuid", return_value=1000, create=True), \
             mock.patch.object(m.Path, "read_text", side_effect=[mount, membership]), \
             mock.patch.object(m, "_directory", side_effect=range(100, 120)), \
             mock.patch.object(m.os, "fstat", return_value=mock.Mock(st_uid=1000)), \
             mock.patch.object(m.os, "close"), \
             mock.patch.object(m, "read_control", side_effect=lambda fd, name: controls[name]), \
             mock.patch.object(m.os, "open", side_effect=PermissionError("synthetic root kill denial")) as opened, \
             mock.patch.object(m.os, "fork", create=True) as fork, \
             mock.patch.object(m.os, "write") as write, \
             mock.patch.object(m.subprocess, "run", return_value=mock.Mock(stdout=b"systemd 255\n")):
            parent, supervisor, metadata = m.preflight(UNIT)
            self.assertEqual((parent, supervisor), (105, 106))
            self.assertEqual(metadata["systemd"], 255)
            for boundary in (opened, fork, write):
                boundary.assert_not_called()


class PreparedWorkflowTests(unittest.TestCase):
    def test_service_has_explicit_workspace_working_directory(self):
        workflow = (Path(__file__).parents[2] / ".github" / "workflows" /
                    "cgroup-teardown-proof.yml").read_text(encoding="utf-8")
        self.assertIn('--property="WorkingDirectory=$GITHUB_WORKSPACE"', workflow)

    def test_workflow_is_reserved_branch_pinned_bounded_and_runs_payload_as_non_root(self):
        # Static preparation check only: never create/push the reserved branch or
        # execute shell content. Founder approval is a separate prerequisite.
        workflow = (Path(__file__).parents[2] / ".github" / "workflows" /
                    "cgroup-teardown-proof.yml").read_text(encoding="utf-8")
        trigger = re.search(r"(?m)^on:\n((?:[ \t].*\n)*)", workflow)
        self.assertIsNotNone(trigger)
        self.assertEqual([line.strip() for line in trigger[1].splitlines()], [
            "push:", "branches:", "- codex/cgroup-proof-authorized-20261202",
        ])
        actions = re.findall(r"(?m)^\s*(?:- )?uses:\s*(\S+)\s*$", workflow)
        self.assertTrue(actions)
        for action in actions:
            self.assertRegex(action, r"^actions/[a-z-]+@[0-9a-f]{40}$")
        self.assertRegex(workflow, r"(?m)^permissions:\n  contents: read$")
        self.assertIn('test "$runner_uid" -ne 0', workflow)
        self.assertIn('unit="sebaverse-cgroup-proof-${GITHUB_RUN_ID}-${GITHUB_RUN_ATTEMPT}.service"',
                      workflow)
        privileged = re.findall(r"\bsudo\s+(\S+)", workflow)
        self.assertEqual(set(privileged), {"systemd-run", "systemctl"})
        self.assertIn('sudo systemd-run --unit="$unit"', workflow)
        self.assertIn('--property="User=$runner_uid"', workflow)
        self.assertIn('--property="Group=$runner_gid"', workflow)
        required_properties = {
            "Delegate": "yes", "DelegateSubgroup": "supervisor",
            "KillMode": "control-group", "SendSIGKILL": "yes",
            "TimeoutStopSec": "5s", "RuntimeMaxSec": "90s", "TasksMax": "32",
            "MemoryMax": "128M", "CPUQuota": "100%", "NoNewPrivileges": "yes",
        }
        properties = dict(re.findall(r"--property=([A-Za-z]+)=([^\s\\\"]+)", workflow))
        for name, value in required_properties.items():
            self.assertEqual(properties.get(name), value, name)
        self.assertIn('trap cleanup EXIT', workflow)
        self.assertIn('sudo systemctl stop "$unit"', workflow)
        self.assertIn('sudo systemctl is-active --quiet "$unit"', workflow)
        self.assertNotRegex(workflow, r"(?m)^\s*(?:sudo\s+)?(?:pip|apt|apt-get|npm)\s")


class BootstrapFailureTests(unittest.TestCase):
    def test_second_pipe_failure_closes_first_pipe_and_disowns_start(self):
        # Bypass constructor entirely: no cgroup directory/control can be touched.
        job = m.Job.__new__(m.Job)
        job.fd = job.pid = job.start = job.ready = None
        job.started = False
        failure = OSError("synthetic second pipe failure")
        with mock.patch.object(m.os, "pipe", side_effect=[(31, 32), failure]), \
             mock.patch.object(m.os, "close") as closed, \
             mock.patch.object(m.os, "fork", create=True) as fork:
            with self.assertRaises(OSError) as raised:
                job.spawn("normal")
            self.assertIs(raised.exception, failure)
            fork.assert_not_called()
            self.assertCountEqual(closed.call_args_list, [mock.call(31), mock.call(32)])
            self.assertIsNone(job.start)


if __name__ == "__main__":
    unittest.main()
