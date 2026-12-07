"""AUTH-029 / U45 portable verification unit tests for PostgreSQL Option C.

All fixtures are synthetic and run strictly offline without Docker, image
execution, or network access.
"""
import contextlib
import copy
from datetime import datetime, timedelta, timezone
import gzip
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest import mock
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
HELPER = ROOT / "tools" / "proofs" / "postgres_option_c.py"
WORKFLOW = ROOT / ".github" / "workflows" / "postgres-option-c-scan.yml"
RECIPE_DIR = ROOT / "infra" / "local" / "postgres-option-c"
GOSU_SOURCE = ROOT / "infra" / "local" / "postgres" / "gosu-disabled.sh"

_kev_fx_spec = importlib.util.spec_from_file_location("kev_pin_fixture", ROOT / "tools" / "tests" / "kev_pin_fixture.py")
kev_fx = importlib.util.module_from_spec(_kev_fx_spec)
_kev_fx_spec.loader.exec_module(kev_fx)


def synthetic_kev(extra=(), n=600, released_days_ago=1, fetched_days_ago=0):
    """Offline synthetic KEV catalog (>= min_count ids) as (bytes, fetched_at) kwargs for summarize_scan."""
    now = datetime.now(timezone.utc)
    ids = [f"CVE-2025-{1000 + i}" for i in range(n)] + list(extra)
    doc = {"catalogVersion": "2026.12.05", "dateReleased": (now - timedelta(days=released_days_ago)).isoformat(),
           "count": len(ids), "vulnerabilities": [{"cveID": i} for i in ids]}
    raw = json.dumps(doc).encode()
    pin = kev_fx.synthetic_pin(raw, now=now)
    pinned = next(s["fetched_at"] for s in pin["sources"] if s["final_url"].startswith("https://raw.githubusercontent.com/"))
    # A1: pinned bytes carry the pin's own retrieval time; any other value is refused (kev_fetched_at_mismatch).
    fetched = pinned if not fetched_days_ago else (now - timedelta(days=fetched_days_ago)).isoformat()
    return {"kev_bytes": raw, "kev_fetched_at": fetched, "kev_pin": pin}


@contextlib.contextmanager
def no_network():
    """A1: any socket or urlopen use inside the KEV path fails the test."""
    def boom(*_a, **_k):
        raise AssertionError("KEV path attempted network access")
    with mock.patch.object(socket, "create_connection", boom), mock.patch.object(socket.socket, "connect", boom), \
         mock.patch.object(urllib.request, "urlopen", boom):
        yield


def load_helper():
    """Import postgres_option_c without side effects or network/subprocess calls."""
    spec = importlib.util.spec_from_file_location("postgres_option_c_portable", HELPER)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load helper module at {HELPER}")
    module = importlib.util.module_from_spec(spec)
    with mock.patch.object(subprocess, "Popen") as popen, \
         mock.patch.object(subprocess, "run") as run, \
         mock.patch.object(os, "open") as opened, \
         mock.patch.object(os, "write") as written, \
         mock.patch.object(os, "mkdir") as mkdir, \
         mock.patch.object(os, "fork", create=True) as fork, \
         mock.patch.object(urllib.request, "urlopen") as urlopen:
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        for boundary in (popen, run, opened, written, mkdir, fork, urlopen):
            boundary.assert_not_called()
    return module


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def encoded_json(value):
    return json.dumps(value, sort_keys=True).encode("utf-8")


def descriptor(data, media_type=None):
    item = {"digest": "sha256:" + sha256_hex(data), "size": len(data)}
    if media_type is not None:
        item["mediaType"] = media_type
    return item


def make_tar_bytes(entries):
    """Build an uncompressed tar archive from 4- or 6-element entry tuples."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as archive:
        for entry in entries:
            name, payload, kind, mode = entry[:4]
            uid, gid = entry[4:6] if len(entry) >= 6 else (0, 0)
            info = tarfile.TarInfo(name)
            info.mode = mode
            info.uid = uid
            info.gid = gid
            if kind == "symlink":
                info.type = tarfile.SYMTYPE
                info.linkname = payload
                info.size = 0
                archive.addfile(info)
            elif kind == "dir":
                info.type = tarfile.DIRTYPE
                info.size = 0
                archive.addfile(info)
            else:
                raw = payload if isinstance(payload, bytes) else payload.encode("utf-8")
                info.size = len(raw)
                archive.addfile(info, io.BytesIO(raw))
    return buf.getvalue()


def make_targz_bytes(entries):
    """Build a deterministic gzipped tar stream for APK or OCI layers."""
    tar_bytes = make_tar_bytes(entries)
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as gz:
        gz.write(tar_bytes)
    return buf.getvalue()


class RecipeValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = load_helper()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.recipe_dir = self.root / "infra" / "local" / "postgres-option-c"
        self.recipe_dir.mkdir(parents=True)
        for name in ("manifest.json", "Dockerfile", "alpine-6165ee59.rsa.pub"):
            shutil.copyfile(RECIPE_DIR / name, self.recipe_dir / name)
        gosu_dest = self.root / "infra" / "local" / "postgres" / "gosu-disabled.sh"
        gosu_dest.parent.mkdir(parents=True)
        shutil.copyfile(GOSU_SOURCE, gosu_dest)
        self.dockerfile = self.recipe_dir / "Dockerfile"
        self.gosu = gosu_dest
        self.pubkey = self.recipe_dir / "alpine-6165ee59.rsa.pub"

    def test_real_repository_recipe_passes(self):
        self.m.validate_recipe(ROOT)

    def test_copied_recipe_tree_passes(self):
        self.m.validate_recipe(self.root)

    def test_rejects_shell_form_run(self):
        original = self.dockerfile.read_text(encoding="utf-8")
        mutated = original.replace(
            '["/sbin/apk", "add", "--no-network", "--no-scripts", "--no-cache", "--upgrade", '
            '"/tmp/sebaverse-apks/libcrypto3-3.5.10-r0.apk", "/tmp/sebaverse-apks/libssl3-3.5.10-r0.apk", '
            '"/tmp/sebaverse-apks/busybox-1.37.0-r32.apk", "/tmp/sebaverse-apks/busybox-binsh-1.37.0-r32.apk", '
            '"/tmp/sebaverse-apks/ssl_client-1.37.0-r32.apk", "/tmp/sebaverse-apks/libxml2-2.13.9-r5.apk"]',
            "/sbin/apk add --no-network --no-scripts --no-cache --upgrade "
            "/tmp/sebaverse-apks/libcrypto3-3.5.10-r0.apk /tmp/sebaverse-apks/libssl3-3.5.10-r0.apk "
            "/tmp/sebaverse-apks/busybox-1.37.0-r32.apk /tmp/sebaverse-apks/busybox-binsh-1.37.0-r32.apk "
            "/tmp/sebaverse-apks/ssl_client-1.37.0-r32.apk /tmp/sebaverse-apks/libxml2-2.13.9-r5.apk",
        )
        self.assertNotEqual(mutated, original)
        self.dockerfile.write_text(mutated, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Dockerfile lines"):
            self.m.validate_recipe(self.root)

    def test_rejects_missing_libxml2(self):
        original = self.dockerfile.read_text(encoding="utf-8")
        mutated = original.replace(', "/tmp/sebaverse-apks/libxml2-2.13.9-r5.apk"', "")
        self.assertNotEqual(mutated, original)
        self.dockerfile.write_text(mutated, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Dockerfile lines"):
            self.m.validate_recipe(self.root)

    def test_rejects_missing_no_network(self):
        mutated = self.dockerfile.read_text(encoding="utf-8").replace('"--no-network", ', "")
        self.dockerfile.write_text(mutated, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Dockerfile lines"):
            self.m.validate_recipe(self.root)

    def test_rejects_missing_no_scripts(self):
        mutated = self.dockerfile.read_text(encoding="utf-8").replace('"--no-scripts", ', "")
        self.dockerfile.write_text(mutated, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Dockerfile lines"):
            self.m.validate_recipe(self.root)

    def test_rejects_missing_or_altered_bind_mount(self):
        original = self.dockerfile.read_text(encoding="utf-8")
        for replacement in ("", "--mount=type=bind,source=apks,target=/tmp/sebaverse-apks "):
            with self.subTest(replacement=replacement):
                self.dockerfile.write_text(
                    original.replace("--mount=type=bind,source=apks,target=/tmp/sebaverse-apks,readonly ", replacement),
                    encoding="utf-8",
                )
                with self.assertRaisesRegex(ValueError, "Dockerfile lines"):
                    self.m.validate_recipe(self.root)

    def test_rejects_syntax_directive(self):
        original = self.dockerfile.read_text(encoding="utf-8")
        self.dockerfile.write_text("# syntax=docker/dockerfile:1\n" + original, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "parser directives"):
            self.m.validate_recipe(self.root)

    def test_rejects_wrong_user(self):
        mutated = self.dockerfile.read_text(encoding="utf-8").replace("USER postgres", "USER root")
        self.dockerfile.write_text(mutated, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Dockerfile lines"):
            self.m.validate_recipe(self.root)

    def test_rejects_tampered_gosu_disabled_sha256(self):
        self.gosu.write_bytes(self.gosu.read_bytes() + b"\n# tampered\n")
        with self.assertRaisesRegex(ValueError, "gosu-disabled.sh SHA-256"):
            self.m.validate_recipe(self.root)

    def test_rejects_tampered_alpine_pubkey_sha256(self):
        self.pubkey.write_bytes(self.pubkey.read_bytes() + b"\n# tampered\n")
        with self.assertRaisesRegex(ValueError, "Alpine signing key SHA-256"):
            self.m.validate_recipe(self.root)


class WorkflowContractTests(unittest.TestCase):
    def _workflow_text(self):
        return WORKFLOW.read_text(encoding="utf-8")

    def test_triggers_only_on_approved_option_c_branch(self):
        workflow = self._workflow_text()
        trigger = re.search(r"(?m)^on:\n((?:[ \t].*\n)*)", workflow)
        self.assertIsNotNone(trigger)
        self.assertEqual(
            [line.strip() for line in trigger.group(1).splitlines() if line.strip()],
            ["push:", "branches:", "- codex/postgres-option-c-authorized-20261203-r4"],
        )
        stripped_lines = [line.strip() for line in workflow.splitlines()]
        for consumed_option_c_ref in (
            "codex/postgres-option-c-authorized-20261203",
            "codex/postgres-option-c-authorized-20261203-r2",
            "codex/postgres-option-c-authorized-20261203-r3",
        ):
            self.assertNotIn(f"- {consumed_option_c_ref}", stripped_lines)
            self.assertNotRegex(
                workflow,
                rf"(?m)^\s*(?:-\s*)?{re.escape(consumed_option_c_ref)}\s*$",
            )
        for forbidden_ref in (
            "codex/worker-proof-authorized-20261203",
            "codex/worker-proof-authorized-20261203-r2",
            "codex/cgroup-proof-authorized-20261202",
        ):
            self.assertNotIn(forbidden_ref, workflow)

    def test_permissions_timeout_and_sha_pinned_actions(self):
        workflow = self._workflow_text()
        self.assertRegex(workflow, r"(?m)^permissions:\n  contents:\s*read$")
        self.assertNotIn("write", workflow.split("jobs:")[0])
        self.assertRegex(workflow, r"(?m)^\s+timeout-minutes:\s*10\s*$")
        actions = re.findall(r"(?m)^\s*(?:- )?uses:\s*(\S+)\s*$", workflow)
        self.assertGreaterEqual(len(actions), 3)
        for action in actions:
            self.assertRegex(action, r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@[0-9a-f]{40}$")

    def test_never_invokes_runtime_execution_or_privileged_docker(self):
        workflow = self._workflow_text()
        for forbidden in ("run_postgres_smoke.py", "docker run", "--privileged", "/var/run/docker.sock"):
            self.assertNotIn(forbidden, workflow)


class ApkVerificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = load_helper()
        cls._key_dir = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls._key_dir.cleanup)
        key_root = Path(cls._key_dir.name)
        cls.privkey = key_root / "synthetic.rsa.priv"
        cls.pubkey = key_root / "synthetic.rsa.pub"
        subprocess.run(
            ["openssl", "genrsa", "-out", str(cls.privkey), "2048"],
            check=True,
            capture_output=True,
        )
        subprocess.run(
            ["openssl", "rsa", "-in", str(cls.privkey), "-pubout", "-out", str(cls.pubkey)],
            check=True,
            capture_output=True,
        )
        cls.signature_member = ".SIGN.RSA.synthetic-test.rsa.pub"

    def _sign(self, payload):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            data_path = tmp_path / "control.tar.gz"
            sig_path = tmp_path / "control.sig"
            data_path.write_bytes(payload)
            subprocess.run(
                ["openssl", "dgst", "-sha1", "-sign", str(self.privkey), "-out", str(sig_path), str(data_path)],
                check=True,
                capture_output=True,
            )
            return sig_path.read_bytes()

    def _build_synthetic_apk(
        self,
        *,
        depends=("so:libc.musl-x86_64.so.1",),
        allowed_depends=("so:libc.musl-x86_64.so.1",),
        extra_control=(),
        allowed_control_scripts=(),
        data_entries=None,
        expected_data_entries=None,
        tamper_sig=False,
    ):
        if data_entries is None:
            data_entries = [
                ("usr/lib/libsynthetic.so.3", b"synthetic-lib-bytes", "file", 0o755),
                ("usr/lib/libsynthetic.so", "/usr/lib/libsynthetic.so.3", "symlink", 0o777),
            ]
        if expected_data_entries is None:
            expected_data_entries = len(data_entries)
        data_gz = make_targz_bytes(data_entries)
        datahash = sha256_hex(data_gz)
        installed_size = sum(len(p) for _, p, kind, _ in data_entries if kind == "file")
        pkginfo_lines = [
            "# synthetic APK metadata",
            "pkgname = synthetic-pkg",
            "pkgver = 1.0.0-r0",
            "arch = x86_64",
            f"size = {installed_size}",
            "license = Apache-2.0",
            *(f"depend = {dep}" for dep in depends),
            f"datahash = {datahash}",
        ]
        pkginfo_bytes = ("\n".join(pkginfo_lines) + "\n").encode("utf-8")
        control_entries = [(".PKGINFO", pkginfo_bytes, "file", 0o644), *extra_control]
        ctrl_gz = make_targz_bytes(control_entries)
        sig_bytes = bytearray(self._sign(ctrl_gz))
        if tamper_sig:
            sig_bytes[0] ^= 0xFF
        sig_gz = make_targz_bytes([(self.signature_member, bytes(sig_bytes), "file", 0o644)])
        apk_bytes = sig_gz + ctrl_gz + data_gz
        spec = {
            "name": "synthetic-pkg",
            "version": "1.0.0-r0",
            "filename": "synthetic-pkg-1.0.0-r0.apk",
            "url": "https://dl-cdn.alpinelinux.org/alpine/v3.24/main/x86_64/synthetic-pkg-1.0.0-r0.apk",
            "size": len(apk_bytes),
            "sha256": sha256_hex(apk_bytes),
            "license": "Apache-2.0",
            "allowed_depends": list(allowed_depends),
            "allowed_control_scripts": list(allowed_control_scripts),
            "expected_data_entries": expected_data_entries,
        }
        return apk_bytes, spec

    def test_valid_synthetic_apk_passes(self):
        apk_bytes, spec = self._build_synthetic_apk()
        result = self.m.verify_apk_bytes(apk_bytes, spec, self.pubkey, self.signature_member)
        self.assertTrue(result["signature_verified"])
        self.assertEqual(result["data_entries"], ["usr/lib/libsynthetic.so", "usr/lib/libsynthetic.so.3"])

    def test_allowed_control_script_passes(self):
        apk_bytes, spec = self._build_synthetic_apk(
            extra_control=[(".post-install", b"#!/bin/sh\nexit 0\n", "file", 0o755)],
            allowed_control_scripts=(".post-install",),
        )
        result = self.m.verify_apk_bytes(apk_bytes, spec, self.pubkey, self.signature_member)
        self.assertEqual(result["control_scripts"], [".post-install"])

    def test_tampered_data_byte_fails(self):
        apk_bytes, spec = self._build_synthetic_apk()
        corrupted = bytearray(apk_bytes)
        corrupted[-4] ^= 0x01
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            self.m.verify_apk_bytes(bytes(corrupted), spec, self.pubkey, self.signature_member)

    def test_tampered_signature_fails(self):
        apk_bytes, spec = self._build_synthetic_apk(tamper_sig=True)
        with self.assertRaisesRegex(ValueError, "RSA-SHA1 verification failed"):
            self.m.verify_apk_bytes(apk_bytes, spec, self.pubkey, self.signature_member)

    def test_unexpected_dependency_in_pkginfo_fails(self):
        apk_bytes, spec = self._build_synthetic_apk(
            depends=("so:libc.musl-x86_64.so.1", "unexpected-extra-pkg"),
            allowed_depends=("so:libc.musl-x86_64.so.1",),
        )
        with self.assertRaisesRegex(ValueError, "depends mismatch"):
            self.m.verify_apk_bytes(apk_bytes, spec, self.pubkey, self.signature_member)

    def test_unexpected_control_script_fails(self):
        apk_bytes, spec = self._build_synthetic_apk(
            extra_control=[(".pre-install", b"#!/bin/sh\nexit 0\n", "file", 0o755)],
            allowed_control_scripts=(),
        )
        with self.assertRaisesRegex(ValueError, "control scripts mismatch"):
            self.m.verify_apk_bytes(apk_bytes, spec, self.pubkey, self.signature_member)

    def test_unexpected_data_entry_count_fails(self):
        apk_bytes, spec = self._build_synthetic_apk(
            data_entries=[
                ("usr/lib/libsynthetic.so.3", b"a", "file", 0o755),
                ("usr/lib/libsynthetic.so", b"b", "file", 0o755),
                ("usr/lib/extra.so", b"c", "file", 0o755),
            ],
            expected_data_entries=2,
        )
        with self.assertRaisesRegex(ValueError, "Data entry count mismatch"):
            self.m.verify_apk_bytes(apk_bytes, spec, self.pubkey, self.signature_member)


class OciArchiveInspectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = load_helper()
        cls.manifest_spec = json.loads((RECIPE_DIR / "manifest.json").read_text(encoding="utf-8"))
        cls.gosu_bytes = GOSU_SOURCE.read_bytes()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.archive_path = self.root / "postgres-option-c.oci.tar"

    def _installed_db_text(self, version_overrides=None):
        overrides = version_overrides or {}
        blocks = ["P:musl\nV:1.2.5-r21\nA:x86_64\n\n"]
        for pkg in self.manifest_spec["packages"]:
            name = pkg["name"]
            version = overrides.get(name, pkg["version"])
            blocks.append(f"P:{name}\nV:{version}\nA:x86_64\n\n")
        return "".join(blocks).encode("utf-8")

    def _build_oci_archive(
        self,
        *,
        extra_run_entries=(),
        extra_copy_entries=(),
        version_overrides=None,
        omit_symlinks=(),
        user="postgres",
        derived_onbuild=None,
        parent_onbuild=None,
    ):
        parent_tar = make_tar_bytes([
            ("usr/local/bin/docker-entrypoint.sh", b"#!/bin/sh\n# synthetic parent\n", "file", 0o755),
        ])
        parent_gz = gzip.compress(parent_tar, mtime=0)
        parent_config = {
            "architecture": "amd64",
            "os": "linux",
            "config": {
                "Entrypoint": ["docker-entrypoint.sh"],
                "Cmd": ["postgres"],
                "Env": ["PGDATA=/var/lib/postgresql/data"],
                "User": "",
            },
            "rootfs": {
                "type": "layers",
                "diff_ids": ["sha256:" + sha256_hex(parent_tar)],
            },
        }
        if parent_onbuild is not None:
            parent_config["config"]["OnBuild"] = parent_onbuild
        parent_config_bytes = encoded_json(parent_config)
        parent_manifest = {
            "schemaVersion": 2,
            "mediaType": "application/vnd.oci.image.manifest.v1+json",
            "config": descriptor(parent_config_bytes, "application/vnd.oci.image.config.v1+json"),
            "layers": [descriptor(parent_gz, "application/vnd.oci.image.layer.v1.tar+gzip")],
        }

        symlinks = [
            s for s in self.manifest_spec["required_busybox_symlinks"]
            if s not in set(omit_symlinks)
        ]
        apk_file_entries = [
            ("bin/busybox", b"synthetic-busybox-binary", "file", 0o755),
            ("usr/lib/libcrypto.so.3", b"synthetic-libcrypto", "file", 0o755),
            ("usr/lib/libssl.so.3", b"synthetic-libssl", "file", 0o755),
            ("usr/bin/ssl_client", b"synthetic-ssl-client", "file", 0o755),
            ("usr/lib/libxml2.so.2.13.9", b"synthetic-libxml2", "file", 0o755, 0, 0),
            *[(sym, "/bin/busybox", "symlink", 0o777) for sym in symlinks],
        ]
        expected_apk_paths = {entry[0] for entry in apk_file_entries}
        run_entries = [
            ("lib/apk/db/installed", self._installed_db_text(version_overrides), "file", 0o644),
            *apk_file_entries,
            *extra_run_entries,
        ]
        run_tar = make_tar_bytes(run_entries)
        run_gz = gzip.compress(run_tar, mtime=0)

        copy_entries = [
            ("usr/local/bin/gosu", self.gosu_bytes, "file", self.manifest_spec["gosu_stub"]["mode"]),
            *extra_copy_entries,
        ]
        copy_tar = make_tar_bytes(copy_entries)
        copy_gz = gzip.compress(copy_tar, mtime=0)

        derived_config = copy.deepcopy(parent_config)
        derived_config["config"]["User"] = user
        if derived_onbuild is not None:
            derived_config["config"]["OnBuild"] = derived_onbuild
        derived_config["rootfs"]["diff_ids"].extend([
            "sha256:" + sha256_hex(run_tar),
            "sha256:" + sha256_hex(copy_tar),
        ])
        derived_config_bytes = encoded_json(derived_config)
        derived_manifest = {
            "schemaVersion": 2,
            "mediaType": "application/vnd.oci.image.manifest.v1+json",
            "config": descriptor(derived_config_bytes, "application/vnd.oci.image.config.v1+json"),
            "layers": [
                *parent_manifest["layers"],
                descriptor(run_gz, "application/vnd.oci.image.layer.v1.tar+gzip"),
                descriptor(copy_gz, "application/vnd.oci.image.layer.v1.tar+gzip"),
            ],
        }
        derived_manifest_bytes = encoded_json(derived_manifest)
        index = {
            "schemaVersion": 2,
            "manifests": [
                {
                    **descriptor(derived_manifest_bytes, "application/vnd.oci.image.manifest.v1+json"),
                    "platform": {"os": "linux", "architecture": "amd64"},
                }
            ],
        }
        members = {
            "oci-layout": encoded_json({"imageLayoutVersion": "1.0.0"}),
            "index.json": encoded_json(index),
        }
        for blob in (parent_gz, run_gz, copy_gz, derived_config_bytes, derived_manifest_bytes):
            members["blobs/sha256/" + sha256_hex(blob)] = blob
        with tarfile.open(self.archive_path, "w") as archive:
            for name, payload in members.items():
                info = tarfile.TarInfo(name)
                info.size = len(payload)
                archive.addfile(info, io.BytesIO(payload))
        return parent_manifest, parent_config, expected_apk_paths

    def test_valid_synthetic_oci_passes(self):
        parent_manifest, parent_config, expected_apk_paths = self._build_oci_archive()
        result = self.m.inspect_oci_archive(
            self.archive_path,
            parent_manifest,
            parent_config,
            self.manifest_spec,
            expected_apk_paths,
            self.gosu_bytes,
        )
        self.assertEqual(result["user"], "postgres")
        self.assertTrue(result["apk_layer_verified"])
        self.assertTrue(result["gosu_layer_verified"])

    def test_etc_apk_world_in_run_layer_is_accepted(self):
        parent_manifest, parent_config, expected_apk_paths = self._build_oci_archive(
            extra_run_entries=[("etc/apk/world", b"alpine-baselayout\n", "file", 0o644)],
        )
        result = self.m.inspect_oci_archive(
            self.archive_path,
            parent_manifest,
            parent_config,
            self.manifest_spec,
            expected_apk_paths,
            self.gosu_bytes,
        )
        self.assertTrue(result["apk_layer_verified"])

    def test_lib_apk_db_scripts_tar_gz_in_run_layer_is_accepted(self):
        parent_manifest, parent_config, expected_apk_paths = self._build_oci_archive(
            extra_run_entries=[("lib/apk/db/scripts.tar.gz", b"synthetic-gzipped-scripts", "file", 0o644)],
        )
        result = self.m.inspect_oci_archive(
            self.archive_path,
            parent_manifest,
            parent_config,
            self.manifest_spec,
            expected_apk_paths,
            self.gosu_bytes,
        )
        self.assertTrue(result["apk_layer_verified"])

    def test_var_log_apk_log_regular_file_in_run_layer_is_accepted(self):
        parent_manifest, parent_config, expected_apk_paths = self._build_oci_archive(
            extra_run_entries=[("var/log/apk.log", b"synthetic apk log\n", "file", 0o644, 0, 0)],
        )
        result = self.m.inspect_oci_archive(
            self.archive_path,
            parent_manifest,
            parent_config,
            self.manifest_spec,
            expected_apk_paths,
            self.gosu_bytes,
        )
        self.assertTrue(result["apk_layer_verified"])
        self.assertIs(result["apk_log_verified"], True)

    def test_var_log_apk_log_symlink_fails(self):
        parent_manifest, parent_config, expected_apk_paths = self._build_oci_archive(
            extra_run_entries=[("var/log/apk.log", "/etc/passwd", "symlink", 0o777, 0, 0)],
        )
        with self.assertRaises(ValueError):
            self.m.inspect_oci_archive(
                self.archive_path,
                parent_manifest,
                parent_config,
                self.manifest_spec,
                expected_apk_paths,
                self.gosu_bytes,
            )

    def test_var_log_apk_log_non_root_uid_fails(self):
        parent_manifest, parent_config, expected_apk_paths = self._build_oci_archive(
            extra_run_entries=[("var/log/apk.log", b"synthetic apk log\n", "file", 0o644, 1000, 0)],
        )
        with self.assertRaises(ValueError):
            self.m.inspect_oci_archive(
                self.archive_path,
                parent_manifest,
                parent_config,
                self.manifest_spec,
                expected_apk_paths,
                self.gosu_bytes,
            )

    def test_var_log_apk_log_unsafe_mode_fails(self):
        for bad_mode in (0o666, 0o755):
            with self.subTest(mode=oct(bad_mode)):
                parent_manifest, parent_config, expected_apk_paths = self._build_oci_archive(
                    extra_run_entries=[("var/log/apk.log", b"synthetic apk log\n", "file", bad_mode, 0, 0)],
                )
                with self.assertRaises(ValueError):
                    self.m.inspect_oci_archive(
                        self.archive_path,
                        parent_manifest,
                        parent_config,
                        self.manifest_spec,
                        expected_apk_paths,
                        self.gosu_bytes,
                    )

    def test_var_log_apk_log_oversized_fails(self):
        parent_manifest, parent_config, expected_apk_paths = self._build_oci_archive(
            extra_run_entries=[("var/log/apk.log", b"x" * 65537, "file", 0o644, 0, 0)],
        )
        with self.assertRaises(ValueError):
            self.m.inspect_oci_archive(
                self.archive_path,
                parent_manifest,
                parent_config,
                self.manifest_spec,
                expected_apk_paths,
                self.gosu_bytes,
            )

    def test_var_log_other_log_in_run_layer_fails(self):
        parent_manifest, parent_config, expected_apk_paths = self._build_oci_archive(
            extra_run_entries=[("var/log/other.log", b"unexpected log\n", "file", 0o644, 0, 0)],
        )
        with self.assertRaisesRegex(ValueError, r"var/log/other\.log"):
            self.m.inspect_oci_archive(
                self.archive_path,
                parent_manifest,
                parent_config,
                self.manifest_spec,
                expected_apk_paths,
                self.gosu_bytes,
            )

    def test_leftover_apk_file_in_run_layer_fails(self):
        parent_manifest, parent_config, expected_apk_paths = self._build_oci_archive(
            extra_run_entries=[("tmp/sebaverse-apks/libcrypto3-3.5.10-r0.apk", b"leftover", "file", 0o644)],
        )
        with self.assertRaisesRegex(ValueError, r"\.apk file"):
            self.m.inspect_oci_archive(
                self.archive_path,
                parent_manifest,
                parent_config,
                self.manifest_spec,
                expected_apk_paths,
                self.gosu_bytes,
            )

    def test_unexpected_file_in_run_layer_fails(self):
        parent_manifest, parent_config, expected_apk_paths = self._build_oci_archive(
            extra_run_entries=[("usr/bin/unexpected-binary", b"unexpected", "file", 0o755)],
        )
        with self.assertRaisesRegex(ValueError, r"unexpected non-directory members.*usr/bin/unexpected-binary"):
            self.m.inspect_oci_archive(
                self.archive_path,
                parent_manifest,
                parent_config,
                self.manifest_spec,
                expected_apk_paths,
                self.gosu_bytes,
            )

    def test_multiple_unexpected_files_in_run_layer_all_reported(self):
        parent_manifest, parent_config, expected_apk_paths = self._build_oci_archive(
            extra_run_entries=[
                ("usr/bin/unexpected-one", b"one", "file", 0o755),
                ("etc/unexpected-two", b"two", "file", 0o644),
            ],
        )
        with self.assertRaises(ValueError) as raised:
            self.m.inspect_oci_archive(
                self.archive_path,
                parent_manifest,
                parent_config,
                self.manifest_spec,
                expected_apk_paths,
                self.gosu_bytes,
            )
        message = str(raised.exception)
        self.assertIn("usr/bin/unexpected-one", message)
        self.assertIn("etc/unexpected-two", message)

    def test_unexpected_file_in_copy_layer_fails(self):
        parent_manifest, parent_config, expected_apk_paths = self._build_oci_archive(
            extra_copy_entries=[("usr/local/bin/extra-helper", b"unexpected", "file", 0o755)],
        )
        with self.assertRaisesRegex(ValueError, "Final COPY layer must contain only usr/local/bin/gosu"):
            self.m.inspect_oci_archive(
                self.archive_path,
                parent_manifest,
                parent_config,
                self.manifest_spec,
                expected_apk_paths,
                self.gosu_bytes,
            )

    def test_stale_installed_db_versions_fail(self):
        for pkg_name, stale_version in (
            ("libcrypto3", "3.5.9-r0"),
            ("busybox", "1.37.0-r31"),
            ("libxml2", "2.13.9-r2"),
        ):
            with self.subTest(pkg_name=pkg_name, stale_version=stale_version):
                parent_manifest, parent_config, expected_apk_paths = self._build_oci_archive(
                    version_overrides={pkg_name: stale_version},
                )
                with self.assertRaisesRegex(ValueError, "Stale package"):
                    self.m.inspect_oci_archive(
                        self.archive_path,
                        parent_manifest,
                        parent_config,
                        self.manifest_spec,
                        expected_apk_paths,
                        self.gosu_bytes,
                    )

    def test_missing_required_busybox_symlink_fails(self):
        parent_manifest, parent_config, expected_apk_paths = self._build_oci_archive(
            omit_symlinks=("bin/sh",),
        )
        with self.assertRaisesRegex(ValueError, "Missing required busybox symlink"):
            self.m.inspect_oci_archive(
                self.archive_path,
                parent_manifest,
                parent_config,
                self.manifest_spec,
                expected_apk_paths,
                self.gosu_bytes,
            )

    def test_wrong_user_fails(self):
        parent_manifest, parent_config, expected_apk_paths = self._build_oci_archive(user="root")
        with self.assertRaisesRegex(ValueError, "User must be postgres"):
            self.m.inspect_oci_archive(
                self.archive_path,
                parent_manifest,
                parent_config,
                self.manifest_spec,
                expected_apk_paths,
                self.gosu_bytes,
            )

    def test_onbuild_fails(self):
        for case, kwargs in (
            ("derived", {"derived_onbuild": ["RUN /bin/sh -c id"]}),
            ("parent_and_derived", {"parent_onbuild": ["RUN /bin/sh -c id"], "derived_onbuild": ["RUN /bin/sh -c id"]}),
        ):
            with self.subTest(case=case):
                parent_manifest, parent_config, expected_apk_paths = self._build_oci_archive(**kwargs)
                with self.assertRaisesRegex(ValueError, "OnBuild"):
                    self.m.inspect_oci_archive(
                        self.archive_path,
                        parent_manifest,
                        parent_config,
                        self.manifest_spec,
                        expected_apk_paths,
                        self.gosu_bytes,
                    )


class ScanSummaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = load_helper()
        cls.manifest_spec = json.loads((RECIPE_DIR / "manifest.json").read_text(encoding="utf-8"))

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.sbom_path = self.root / "image-sbom.json"
        self.cves_path = self.root / "image-cves.json"
        self.out_path = self.root / "scan-summary.json"
        self._write_sbom()

    def _artifact(self, name, version, pkg_type="apk"):
        return {
            "id": f"synthetic-{name}-{version}",
            "name": name,
            "version": version,
            "type": pkg_type,
        }

    def _write_sbom(self):
        artifacts = [
            self._artifact(pkg["name"], pkg["version"])
            for pkg in self.manifest_spec["packages"]
        ]
        artifacts.append(self._artifact("postgresql17", "17.12-r0"))
        artifacts.append(self._artifact("musl", "1.2.5-r21"))
        sbom = {
            "artifacts": artifacts,
            "artifactRelationships": [],
            "files": [],
            "source": {
                "id": "synthetic-source",
                "name": "postgres-option-c",
                "type": "image",
                "metadata": {
                    "architecture": "amd64",
                    "os": "linux",
                    "manifestDigest": "sha256:" + "a" * 64,
                },
            },
            "distro": {"id": "alpine", "versionID": "3.24.0"},
            "descriptor": {"name": "syft", "version": "1.57.1"},
            "schema": {"version": "16.1.13"},
        }
        self.sbom_path.write_text(json.dumps(sbom, indent=2), encoding="utf-8")

    def _write_cves(self, matches):
        report = {
            "matches": matches,
            "source": {
                "type": "image",
                "target": {
                    "architecture": "amd64",
                    "os": "linux",
                    "manifestDigest": "sha256:" + "a" * 64,
                },
            },
            "distro": {"name": "alpine", "version": "3.24.0"},
            "descriptor": {
                "name": "grype",
                "version": "0.121.3",
                "timestamp": "2026-12-03T12:00:00Z",
                "db": {
                    "status": {
                        "valid": True,
                        "schemaVersion": "v6.1.10",
                        "built": "2026-12-03T10:00:00Z",
                    },
                    "providers": {
                        "alpine": {"captured": "2026-12-03T10:00:00Z", "input": "xxh64:synthetic"},
                        "nvd": {"captured": "2026-12-03T10:00:00Z", "input": "xxh64:synthetic"},
                    },
                },
            },
        }
        self.cves_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    def _match(self, cve_id, severity, package, version, related_ids=()):
        return {
            "vulnerability": {"id": cve_id, "severity": severity},
            "artifact": self._artifact(package, version),
            "relatedVulnerabilities": [{"id": rid} for rid in related_ids],
        }

    def test_clean_report_clears_previous_5_and_openssl(self):
        self._write_cves([self._match("CVE-2026-100001", "Low", "postgresql17", "17.12-r0")])
        returned = self.m.summarize_scan(
            self.sbom_path,
            self.cves_path,
            self.out_path,
            **synthetic_kev(("CVE-2026-999999",)),
        )
        self.assertTrue(self.out_path.is_file())
        summary = json.loads(self.out_path.read_text(encoding="utf-8"))
        self.assertEqual(returned, summary)
        self.assertIs(summary["previous_5_blocking_cleared"], True)
        self.assertIs(summary["auth_007_openssl_cleared"], True)
        self.assertEqual(summary["total_matches"], 1)
        self.assertEqual(summary["by_severity"], {
            "critical": 0,
            "high": 0,
            "medium": 0,
            "low": 1,
            "negligible": 0,
            "unknown": 0,
        })
        self.assertEqual(summary["kev_matches"], 0)
        self.assertEqual(summary["remaining_actionable"], [])

    def test_non_clean_previous_5_and_openssl_cves_report_not_cleared(self):
        self._write_cves([
            self._match("CVE-2026-140044", "High", "busybox", "1.37.0-r32"),
            self._match("CVE-2026-95692", "Critical", "libcrypto3", "3.5.10-r0"),
        ])
        summary = self.m.summarize_scan(self.sbom_path, self.cves_path, self.out_path, **synthetic_kev())
        self.assertIs(summary["previous_5_blocking_cleared"], False)
        self.assertIs(summary["auth_007_openssl_cleared"], False)
        self.assertEqual(summary["by_severity"]["critical"], 1)
        self.assertEqual(summary["by_severity"]["high"], 1)
        self.assertEqual({item["id"] for item in summary["remaining_actionable"]}, {"CVE-2026-140044", "CVE-2026-95692"})

    def test_related_vulnerability_id_marks_openssl_not_cleared(self):
        self._write_cves([
            self._match(
                "GHSA-synthetic-openssl",
                "High",
                "libssl3",
                "3.5.10-r0",
                related_ids=("CVE-2026-107496",),
            ),
        ])
        summary = self.m.summarize_scan(self.sbom_path, self.cves_path, self.out_path, **synthetic_kev())
        self.assertIs(summary["previous_5_blocking_cleared"], True)
        self.assertIs(summary["auth_007_openssl_cleared"], False)
        self.assertEqual(summary["by_severity"]["high"], 1)

    def test_kev_high_critical_and_unknown_severities_are_flagged_honestly(self):
        self._write_cves([
            self._match("CVE-2026-999999", "Medium", "ssl_client", "1.37.0-r32"),
            self._match("CVE-2026-400001", "Unknown", "musl", "1.2.5-r21"),
            self._match("CVE-2026-400002", "High", "postgresql17", "17.12-r0"),
            self._match("CVE-2026-400003", "Critical", "postgresql17", "17.12-r0"),
        ])
        summary = self.m.summarize_scan(
            self.sbom_path,
            self.cves_path,
            self.out_path,
            **synthetic_kev(("CVE-2026-999999",)),
        )
        self.assertEqual(summary["total_matches"], 4)
        self.assertEqual(summary["by_severity"], {
            "critical": 1,
            "high": 1,
            "medium": 1,
            "low": 0,
            "negligible": 0,
            "unknown": 1,
        })
        self.assertEqual(summary["kev_matches"], 1)
        actionable_by_id = {item["id"]: item for item in summary["remaining_actionable"]}
        self.assertEqual(set(actionable_by_id), {"CVE-2026-999999", "CVE-2026-400001", "CVE-2026-400002", "CVE-2026-400003"})
        self.assertTrue(actionable_by_id["CVE-2026-999999"]["kev"])
        self.assertFalse(actionable_by_id["CVE-2026-400001"]["kev"])

    def test_summary_carries_verified_kev_provenance_and_saved_artifact(self):
        self._write_cves([self._match("CVE-2026-999999", "Medium", "ssl_client", "1.37.0-r32")])
        kev = synthetic_kev(("CVE-2026-999999",))
        summary = self.m.summarize_scan(self.sbom_path, self.cves_path, self.out_path, **kev)
        kp = self.m.kp
        raw = (self.root / "kev.json").read_bytes()
        self.assertEqual(raw, kev["kev_bytes"])
        record = json.loads((self.root / "kev.provenance.json").read_text(encoding="utf-8"))
        self.assertEqual(record, summary["kev_provenance"])
        ids = kp.verify_kev_provenance(record, raw, max_age_days=self.m.KEV_MAX_AGE_DAYS, pin=kev["kev_pin"])
        self.assertIn("CVE-2026-999999", ids)
        self.assertEqual(summary["kev_matches"], 1)
        self.assertEqual(summary["kev_pin_sha256"], kp.load_kev_pin(kev["kev_pin"]).pin_sha256)

    def test_summary_refuses_without_kev_pin_before_fetching(self):
        self._write_cves([self._match("CVE-2026-100001", "Low", "postgresql17", "17.12-r0")])
        kev = synthetic_kev()
        del kev["kev_pin"]
        with no_network():
            for kw in (kev, {}):
                with self.subTest(kw=sorted(kw)), self.assertRaisesRegex(ValueError, "kev_pin_missing"):
                    self.m.summarize_scan(self.sbom_path, self.cves_path, self.out_path, **kw)
                with self.assertRaisesRegex(ValueError, "kev_pin_missing"):
                    self.m.resolve_kev(None, None, kev_pin=None)
        self.assertFalse(self.out_path.exists())
        self.assertFalse((self.root / "kev.json").exists())
        other = synthetic_kev(("CVE-2026-777777",))
        with self.assertRaisesRegex(ValueError, "kev_digest_mismatch"):
            self.m.summarize_scan(self.sbom_path, self.cves_path, self.out_path,
                                  kev_bytes=kev["kev_bytes"], kev_pin=other["kev_pin"])
        self.assertFalse(self.out_path.exists())

    def test_summarize_scan_cli_without_kev_pin_refuses(self):
        self._write_cves([self._match("CVE-2026-999999", "High", "postgresql17", "17.12-r0")])
        with no_network(), self.assertRaisesRegex(ValueError, "kev_pin_missing"):
            self.m.main(["summarize-scan", "--out-dir", str(self.root)])
        self.assertFalse(self.out_path.exists())
        pin_path = kev_fx.write_pin(self.root / "pin.json", synthetic_kev()["kev_pin"])
        with no_network(), self.assertRaisesRegex(ValueError, "kev_bytes_missing"):
            self.m.main(["summarize-scan", "--out-dir", str(self.root), "--kev-pin", str(pin_path)])
        self.assertFalse(self.out_path.exists())

    def test_summary_cannot_be_produced_without_verified_kev(self):
        self._write_cves([self._match("CVE-2026-100001", "Low", "postgresql17", "17.12-r0")])
        with self.assertRaises(TypeError):  # the unverified kev_ids path no longer exists
            self.m.summarize_scan(self.sbom_path, self.cves_path, self.out_path, kev_ids=set())
        good = synthetic_kev()
        now = datetime.now(timezone.utc)
        ago = kev_fx.synthetic_pin  # pin built 8.5 d ago (1-day expiry): fetched_at stale fires before expiry
        old_doc = synthetic_kev(released_days_ago=9)
        fetched_stale = {"kev_bytes": old_doc["kev_bytes"],
                         "kev_pin": ago(old_doc["kev_bytes"], now=now - timedelta(days=8, hours=12))}
        cases = {
            "kev_pin_missing": {"kev_bytes": good["kev_bytes"]},
            "dateReleased is stale": synthetic_kev(released_days_ago=40),
            "fetched_at is stale": fetched_stale,
            "kev_fetched_at_mismatch": synthetic_kev(released_days_ago=40, fetched_days_ago=40),
            "below min_count": synthetic_kev(n=10),
            "kev_digest_mismatch": {"kev_bytes": b"{}", "kev_pin": good["kev_pin"]},
        }
        for label, kw in cases.items():
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, label):
                self.m.summarize_scan(self.sbom_path, self.cves_path, self.out_path, **kw)
            self.assertFalse(self.out_path.exists())
            self.assertFalse((self.root / "kev.json").exists())

    def test_a1_no_download_path_exists(self):
        import inspect
        self.assertFalse(hasattr(self.m, "_fetch_kev_bytes"))
        params = inspect.signature(self.m.resolve_kev).parameters
        self.assertNotIn("fetcher", params)
        src = inspect.getsource(self.m.resolve_kev) + inspect.getsource(self.m.summarize_scan)
        for name in ("_https_get", "urlopen", "http.client", "socket"):
            self.assertNotIn(name, src)

    def test_a1_pinned_bytes_used_and_bad_evidence_refused_without_network(self):
        self._write_cves([self._match("CVE-2026-999999", "Medium", "ssl_client", "1.37.0-r32")])
        good = synthetic_kev(("CVE-2026-999999",))
        now = datetime.now(timezone.utc)
        other = synthetic_kev(("CVE-2026-777777",))
        old = synthetic_kev(released_days_ago=4)
        cases = {
            "kev_bytes_missing": {"kev_pin": good["kev_pin"]},
            "kev_bytes_missing ": {"kev_pin": good["kev_pin"], "kev_bytes": self.root / "absent.json"},
            "kev_digest_mismatch": {"kev_pin": good["kev_pin"], "kev_bytes": other["kev_bytes"]},
            # released 4 d ago, pinned 3 d ago with a 1-day expiry: every catalog-age limit passes, only expiry fails
            "kev_pin_expired": {"kev_bytes": old["kev_bytes"],
                                "kev_pin": kev_fx.synthetic_pin(old["kev_bytes"], now=now - timedelta(days=3))},
            "dateReleased is stale": synthetic_kev(released_days_ago=8),
            "kev_fetched_at_mismatch": {**good, "kev_fetched_at": now.isoformat()},
        }
        with no_network():
            for reason, kw in cases.items():
                with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason.strip()):
                    self.m.summarize_scan(self.sbom_path, self.cves_path, self.out_path, **kw)
                self.assertFalse(self.out_path.exists())
                self.assertFalse((self.root / "kev.json").exists())
            kev_file = self.root / "committed-kev.json"
            kev_file.write_bytes(good["kev_bytes"])
            summary = self.m.summarize_scan(self.sbom_path, self.cves_path, self.out_path,
                                            kev_bytes=kev_file, kev_pin=good["kev_pin"])
        self.assertEqual(summary["kev_matches"], 1)
        self.assertEqual(summary["kev_provenance"]["fetched_at"], good["kev_fetched_at"])
        self.assertEqual(summary["kev_provenance"]["source_url"], self.m.KEV_URL)
        self.assertEqual((self.root / "kev.json").read_bytes(), good["kev_bytes"])

    def test_summarize_scan_cli_defaults_to_image_sbom_and_image_cves(self):
        self._write_cves([self._match("CVE-2026-999999", "High", "postgresql17", "17.12-r0")])
        stdout = io.StringIO()
        kev = synthetic_kev(("CVE-2026-999999",))
        pin_path = kev_fx.write_pin(self.root / "synthetic-kev-pin.json", kev["kev_pin"])
        kev_file = self.root / "committed-kev.json"
        kev_file.write_bytes(kev["kev_bytes"])
        with no_network(), mock.patch.object(sys, "stdout", stdout):
            rc = self.m.main(["summarize-scan", "--out-dir", str(self.root), "--kev-pin", str(pin_path),
                              "--kev-json", str(kev_file)])
        self.assertEqual(rc, 0)
        self.assertTrue(self.out_path.is_file())
        summary = json.loads(self.out_path.read_text(encoding="utf-8"))
        self.assertEqual(summary["sbom_path"], str(self.sbom_path))
        self.assertEqual(summary["cves_path"], str(self.cves_path))
        self.assertEqual(summary["kev_matches"], 1)


if __name__ == "__main__":
    unittest.main()
