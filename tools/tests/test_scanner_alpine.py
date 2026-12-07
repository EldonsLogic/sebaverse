"""AUTH-034 offline unit tests for the Alpine/ClamAV scanner candidate verifier.

All fixtures are synthetic. No Docker, no network, no scanner or container execution.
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
HELPER = ROOT / "tools" / "proofs" / "scanner_alpine.py"
WORKFLOW = ROOT / ".github" / "workflows" / "scanner-a2-scan.yml"
RECIPE_DIR = ROOT / "infra" / "local" / "scanner-alpine"
CRATE_BLOB = (
    b"\x00junk/rustc/abc/library/core\x00/root/.cargo/registry/src/index.crates.io-1949cf8c6b5b557f/"
    b"rustls-0.23.1/src/lib.rs\x00registry/src/index.crates.io-6f17d22bba15001f/serde_json-1.0.140/src/x.rs\x00"
    b"registry/src/github.com-1ecc6299db9ec823/zip-0.6.6-beta.1+x/src/y.rs"
)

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
    """Import scanner_alpine without side effects or network/subprocess calls."""
    spec = importlib.util.spec_from_file_location("scanner_alpine_portable", HELPER)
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
    """Entries: (name, payload, kind, mode[, uid, gid]); kind in file/dir/symlink/hardlink/fifo."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as archive:
        for entry in entries:
            name, payload, kind, mode = entry[:4]
            uid, gid = entry[4:6] if len(entry) >= 6 else (0, 0)
            info = tarfile.TarInfo(name)
            info.mode = mode
            info.uid = uid
            info.gid = gid
            if kind in ("symlink", "hardlink"):
                info.type = tarfile.SYMTYPE if kind == "symlink" else tarfile.LNKTYPE
                info.linkname = payload
                archive.addfile(info)
            elif kind == "dir":
                info.type = tarfile.DIRTYPE
                archive.addfile(info)
            elif kind == "fifo":
                info.type = tarfile.FIFOTYPE
                archive.addfile(info)
            else:
                raw = payload if isinstance(payload, bytes) else payload.encode("utf-8")
                info.size = len(raw)
                archive.addfile(info, io.BytesIO(raw))
    return buf.getvalue()


def make_targz_bytes(entries):
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as gz:
        gz.write(make_tar_bytes(entries))
    return buf.getvalue()


class RecipeValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = load_helper()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.recipe = self.root / "infra" / "local" / "scanner-alpine"
        self.recipe.mkdir(parents=True)
        for name in ("manifest.json", "Dockerfile", "alpine-6165ee59.rsa.pub"):
            shutil.copyfile(RECIPE_DIR / name, self.recipe / name)
        self.dockerfile = self.recipe / "Dockerfile"
        self.manifest_path = self.recipe / "manifest.json"
        self.pubkey = self.recipe / "alpine-6165ee59.rsa.pub"

    def _mutate_dockerfile(self, old, new):
        original = self.dockerfile.read_text(encoding="utf-8")
        mutated = original.replace(old, new)
        self.assertNotEqual(mutated, original)
        self.dockerfile.write_text(mutated, encoding="utf-8")

    def _mutate_manifest(self, fn):
        doc = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        fn(doc)
        self.manifest_path.write_text(json.dumps(doc), encoding="utf-8")

    def test_real_and_copied_recipe_pass(self):
        manifest, _ = self.m.validate_recipe(ROOT)
        self.assertEqual(len(manifest["packages"]), 24)
        self.m.validate_recipe(self.root)

    def test_apk_cap_allows_14_3_mb_packages(self):
        self.assertGreaterEqual(self.m.MAX_APK, 32 * 1024 * 1024)
        self.assertGreater(self.m.MAX_APK, 14_300_000)

    def test_rejects_wrong_from_digest(self):
        self._mutate_dockerfile("alpine@sha256:0f49f331", "alpine@sha256:1f49f331")
        with self.assertRaisesRegex(ValueError, "Dockerfile lines"):
            self.m.validate_recipe(self.root)

    def test_rejects_shell_form_run(self):
        text = self.dockerfile.read_text(encoding="utf-8")
        m = re.search(r'\[("/sbin/apk".*)\]', text)
        shell = " ".join(json.loads("[" + m.group(1) + "]"))
        self._mutate_dockerfile(m.group(0), shell)
        with self.assertRaisesRegex(ValueError, "Dockerfile lines"):
            self.m.validate_recipe(self.root)

    def test_rejects_extra_flag_and_missing_flags(self):
        for old, new in (
            ('"--upgrade", ', '"--upgrade", "--allow-untrusted", '),
            ('"--no-scripts", ', ""),
            ('"--no-network", ', ""),
            ('"--no-cache", ', ""),
            ('"--upgrade", ', ""),
        ):
            with self.subTest(old=old, new=new):
                self.dockerfile.write_text((RECIPE_DIR / "Dockerfile").read_text(encoding="utf-8"), encoding="utf-8")
                self._mutate_dockerfile(old, new)
                with self.assertRaisesRegex(ValueError, "Dockerfile lines"):
                    self.m.validate_recipe(self.root)

    def test_rejects_missing_and_extra_apk(self):
        original = (RECIPE_DIR / "Dockerfile").read_text(encoding="utf-8")
        self._mutate_dockerfile(', "/tmp/sebaverse-apks/ssl_client-1.37.0-r32.apk"', "")
        with self.assertRaisesRegex(ValueError, "Dockerfile lines"):
            self.m.validate_recipe(self.root)
        self.dockerfile.write_text(original, encoding="utf-8")
        self._mutate_dockerfile('ssl_client-1.37.0-r32.apk"]', 'ssl_client-1.37.0-r32.apk", "/tmp/sebaverse-apks/extra-1.0-r0.apk"]')
        with self.assertRaisesRegex(ValueError, "Dockerfile lines"):
            self.m.validate_recipe(self.root)

    def test_rejects_changed_user_and_extra_instructions(self):
        original = (RECIPE_DIR / "Dockerfile").read_text(encoding="utf-8")
        for old, new in (("USER 65534:65534", "USER root"), ("USER 65534:65534", "USER 65534")):
            with self.subTest(new=new):
                self.dockerfile.write_text(original, encoding="utf-8")
                self._mutate_dockerfile(old, new)
                with self.assertRaisesRegex(ValueError, "Dockerfile lines"):
                    self.m.validate_recipe(self.root)
        for extra in ("ENV X=1", "COPY a b", 'RUN ["/bin/true"]', "ENTRYPOINT [\"clamscan\"]"):
            with self.subTest(extra=extra):
                self.dockerfile.write_text(original + extra + "\n", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "Dockerfile lines"):
                    self.m.validate_recipe(self.root)

    def test_rejects_syntax_directive(self):
        self.dockerfile.write_text("# syntax=docker/dockerfile:1\n" + self.dockerfile.read_text(encoding="utf-8"), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "parser directives"):
            self.m.validate_recipe(self.root)

    def test_rejects_tampered_pubkey_and_manifest_hashes(self):
        self.pubkey.write_bytes(self.pubkey.read_bytes() + b"\n#x\n")
        with self.assertRaisesRegex(ValueError, "signing key SHA-256"):
            self.m.validate_recipe(self.root)
        self.pubkey.write_bytes((RECIPE_DIR / "alpine-6165ee59.rsa.pub").read_bytes())
        self._mutate_manifest(lambda d: d["alpine_signing_key"].__setitem__("sha256", "0" * 64))
        with self.assertRaisesRegex(ValueError, "signing key SHA-256"):
            self.m.validate_recipe(self.root)

    def test_rejects_tampered_package_fields(self):
        original = self.manifest_path.read_text(encoding="utf-8")
        cases = {
            "malformed sha": (lambda d: d["packages"][0].__setitem__("sha256", "zz"), "Malformed sha256"),
            "oversized": (lambda d: d["packages"][0].__setitem__("size", 33 * 1024 * 1024), "cap"),
            "bad url": (lambda d: d["packages"][0].__setitem__("url", "http://evil.example/x.apk"), "Unexpected APK URL"),
            "count": (lambda d: d["packages"].pop(), "exactly 24"),
            "filename": (lambda d: d["packages"][0].__setitem__("filename", "../x.apk"), "Unsafe|does not match"),
            "authority": (lambda d: d.__setitem__("authority", "AUTH-999"), "authority"),
            "parent digest": (lambda d: d["parent"].__setitem__("platform_manifest_digest", "sha256:abc"), "Malformed parent"),
        }
        for label, (fn, pattern) in cases.items():
            with self.subTest(label):
                self.manifest_path.write_text(original, encoding="utf-8")
                self._mutate_manifest(fn)
                with self.assertRaisesRegex(ValueError, pattern):
                    self.m.validate_recipe(self.root)

    def test_manifest_parent_digest_change_breaks_from(self):
        self._mutate_manifest(lambda d: d["parent"].__setitem__("platform_manifest_digest", "sha256:" + "a" * 64))
        with self.assertRaisesRegex(ValueError, "Dockerfile lines"):
            self.m.validate_recipe(self.root)


class WorkflowContractTests(unittest.TestCase):
    def setUp(self):
        self.text = WORKFLOW.read_text(encoding="utf-8")

    def test_trigger_only_on_authorized_branch(self):
        trigger = re.search(r"(?m)^on:\n((?:[ \t].*\n)*)", self.text)
        self.assertIsNotNone(trigger)
        self.assertEqual(
            [line.strip() for line in trigger.group(1).splitlines() if line.strip()],
            ["push:", "branches:", "- codex/scanner-a2-authorized-20261205"],
        )

    def test_permissions_timeout_and_pinned_actions(self):
        self.assertRegex(self.text, r"(?m)^permissions:\n  contents:\s*read$")
        self.assertRegex(self.text, r"(?m)^\s+timeout-minutes:\s*12\s*$")
        self.assertRegex(self.text, r"(?m)^\s+runs-on:\s*ubuntu-24\.04\s*$")
        actions = re.findall(r"(?m)^\s*(?:- )?uses:\s*(\S+)\s*$", self.text)
        self.assertGreaterEqual(len(actions), 3)
        for action in actions:
            self.assertRegex(action, r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@[0-9a-f]{40}$")

    def test_never_runs_scanner_or_image(self):
        for forbidden in ("docker run", "--privileged", "/var/run/docker.sock", "freshclam", "clamd", "docker create", "docker exec"):
            self.assertNotIn(forbidden, self.text)
        for line in self.text.splitlines():
            if line.strip().startswith(("run:", "- run:")) or line.startswith("          "):
                self.assertNotRegex(line, r"(?<![\w-])clamscan\b(?!-)", line)

    def test_artifact_list_and_steps(self):
        self.assertIn("name: scanner-a2-evidence", self.text)
        for f in ("apk-verification.json", "build-receipt.json", "inspection.json", "embedded-components.json",
                  "scan-summary.json", "image-sbom.json", "image-cves.json"):
            self.assertIn("work/scanner-a2/" + f, self.text)
        for sub in ("fetch-verify", "build-inspect", "summarize-scan"):
            self.assertIn("scanner_alpine.py " + sub, self.text)
        self.assertIn("test_scanner_alpine.py", self.text)


class ApkVerificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = load_helper()
        cls._key_dir = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls._key_dir.cleanup)
        root = Path(cls._key_dir.name)
        cls.privkey = root / "synthetic.rsa.priv"
        cls.pubkey = root / "synthetic.rsa.pub"
        subprocess.run(["openssl", "genrsa", "-out", str(cls.privkey), "2048"], check=True, capture_output=True)
        subprocess.run(["openssl", "rsa", "-in", str(cls.privkey), "-pubout", "-out", str(cls.pubkey)], check=True, capture_output=True)
        cls.signature_member = ".SIGN.RSA.synthetic-test.rsa.pub"

    def _sign(self, payload):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "c.tar.gz"
            sig = Path(tmp) / "c.sig"
            data.write_bytes(payload)
            subprocess.run(["openssl", "dgst", "-sha1", "-sign", str(self.privkey), "-out", str(sig), str(data)], check=True, capture_output=True)
            return sig.read_bytes()

    def _apk(self, *, extra_control=(), allowed_control_scripts=(), depends=("so:libc.musl-x86_64.so.1",),
             allowed_depends=("so:libc.musl-x86_64.so.1",), tamper_sig=False, expected_entries=None):
        data_entries = [("usr/lib/libsynthetic.so.3", b"lib", "file", 0o755)]
        data_gz = make_targz_bytes(data_entries)
        pkginfo = "\n".join([
            "pkgname = synthetic-pkg", "pkgver = 1.0.0-r0", "arch = x86_64", "license = Apache-2.0",
            *(f"depend = {d}" for d in depends), f"datahash = {sha256_hex(data_gz)}",
        ]) + "\n"
        ctrl_gz = make_targz_bytes([(".PKGINFO", pkginfo, "file", 0o644), *extra_control])
        sig = bytearray(self._sign(ctrl_gz))
        if tamper_sig:
            sig[0] ^= 0xFF
        sig_gz = make_targz_bytes([(self.signature_member, bytes(sig), "file", 0o644)])
        apk = sig_gz + ctrl_gz + data_gz
        spec = {
            "name": "synthetic-pkg", "version": "1.0.0-r0", "size": len(apk), "sha256": sha256_hex(apk),
            "license": "Apache-2.0", "allowed_depends": list(allowed_depends),
            "allowed_control_scripts": list(allowed_control_scripts),
            "expected_data_entries": len(data_entries) if expected_entries is None else expected_entries,
        }
        return apk, spec

    def test_valid_apk(self):
        apk, spec = self._apk()
        self.assertTrue(self.m.verify_apk_bytes(apk, spec, self.pubkey, self.signature_member)["signature_verified"])

    def test_control_scripts_verified_present_not_run(self):
        scripts = [(".pre-install", b"#!/bin/sh\nexit 0\n", "file", 0o755)]
        apk, spec = self._apk(extra_control=scripts, allowed_control_scripts=(".pre-install",))
        result = self.m.verify_apk_bytes(apk, spec, self.pubkey, self.signature_member)
        self.assertEqual(result["control_scripts"], [".pre-install"])
        # Declared script missing from the APK must fail.
        apk, spec = self._apk(allowed_control_scripts=(".post-install",))
        with self.assertRaisesRegex(ValueError, "control scripts mismatch"):
            self.m.verify_apk_bytes(apk, spec, self.pubkey, self.signature_member)

    def test_negatives(self):
        apk, spec = self._apk()
        bad = bytearray(apk)
        bad[-4] ^= 1
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            self.m.verify_apk_bytes(bytes(bad), spec, self.pubkey, self.signature_member)
        apk, spec = self._apk(tamper_sig=True)
        with self.assertRaisesRegex(ValueError, "RSA-SHA1 verification failed"):
            self.m.verify_apk_bytes(apk, spec, self.pubkey, self.signature_member)
        apk, spec = self._apk(depends=("so:libc.musl-x86_64.so.1", "extra"))
        with self.assertRaisesRegex(ValueError, "depends mismatch"):
            self.m.verify_apk_bytes(apk, spec, self.pubkey, self.signature_member)
        apk, spec = self._apk(extra_control=[(".post-install", b"x", "file", 0o755)])
        with self.assertRaisesRegex(ValueError, "control scripts mismatch"):
            self.m.verify_apk_bytes(apk, spec, self.pubkey, self.signature_member)
        apk, spec = self._apk(expected_entries=3)
        with self.assertRaisesRegex(ValueError, "Data entry count mismatch"):
            self.m.verify_apk_bytes(apk, spec, self.pubkey, self.signature_member)
        apk, spec = self._apk()
        with self.assertRaisesRegex(ValueError, "size mismatch"):
            self.m.verify_apk_bytes(apk + b"\0", spec, self.pubkey, self.signature_member)

    def test_wrong_key_fails(self):
        apk, spec = self._apk()
        other = Path(self._key_dir.name) / "other.pub"
        priv = Path(self._key_dir.name) / "other.priv"
        subprocess.run(["openssl", "genrsa", "-out", str(priv), "2048"], check=True, capture_output=True)
        subprocess.run(["openssl", "rsa", "-in", str(priv), "-pubout", "-out", str(other)], check=True, capture_output=True)
        with self.assertRaisesRegex(ValueError, "RSA-SHA1 verification failed"):
            self.m.verify_apk_bytes(apk, spec, other, self.signature_member)


class EmbeddedInventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = load_helper()

    def test_parses_crate_markers_sorted_unique(self):
        comps = self.m.scan_embedded_components({"a": CRATE_BLOB, "b": CRATE_BLOB + b"registry/src/x/rustls-0.23.1/"})
        self.assertEqual(
            comps,
            [
                {"name": "rustls", "version": "0.23.1"},
                {"name": "serde_json", "version": "1.0.140"},
                {"name": "zip", "version": "0.6.6-beta.1+x"},
            ],
        )

    def test_empty_components_flags_inconclusive(self):
        def f(c):
            return {"type": "file", "uid": 0, "gid": 0, "mode": 0o755, "content": c}
        fs = {"usr/lib/libclamav.so.12.0.1": f(b"none"), "usr/bin/clamscan": f(b"a"), "usr/bin/freshclam": f(b"b")}
        inv = self.m.build_embedded_inventory(fs)
        self.assertIs(inv["inventory_inconclusive"], True)
        fs["usr/lib/libclamav.so.12.0.1"] = f(CRATE_BLOB)
        self.assertIs(self.m.build_embedded_inventory(fs)["inventory_inconclusive"], False)

    def test_no_markers_gives_empty_list(self):
        self.assertEqual(self.m.scan_embedded_components({"a": b"nothing here registry/src/ no"}), [])

    def test_inventory_hashes_and_note(self):
        def f(content):
            return {"type": "file", "uid": 0, "gid": 0, "mode": 0o755, "content": content}
        fs = {
            "usr/lib/libclamav.so.12.0.1": f(CRATE_BLOB),
            "usr/lib/libclamav.so.12": {"type": "symlink", "linkname": "libclamav.so.12.0.1", "uid": 0, "gid": 0, "mode": 0o777},
            "usr/bin/clamscan": f(b"scan"),
            "usr/bin/freshclam": f(b"fresh"),
            "usr/bin/sigtool": f(b"sig"),
            "usr/bin/clamdscan": f(b"cds"),
            "usr/bin/other": f(b"nope"),
        }
        inv = self.m.build_embedded_inventory(fs)
        self.assertTrue(inv["heuristic"])
        self.assertIn("Heuristic", inv["note"])
        self.assertEqual(inv["file_sha256"]["usr/bin/sigtool"], sha256_hex(b"sig"))
        self.assertEqual(inv["file_sha256"]["usr/bin/clamdscan"], sha256_hex(b"cds"))
        self.assertNotIn("usr/bin/other", inv["file_sha256"])
        self.assertEqual(inv["symlinks"], {"usr/lib/libclamav.so.12": "libclamav.so.12.0.1"})
        self.assertEqual([s["path"] for s in inv["scanned_files"]], ["usr/bin/clamscan", "usr/bin/freshclam", "usr/lib/libclamav.so.12.0.1"])
        self.assertEqual(len(inv["components"]), 3)

    def test_inventory_fails_closed_when_binary_missing(self):
        with self.assertRaisesRegex(ValueError, "missing"):
            self.m.build_embedded_inventory({"usr/bin/clamscan": {"type": "file", "content": b"x"}})


class OciArchiveInspectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = load_helper()
        cls.real_manifest = json.loads((RECIPE_DIR / "manifest.json").read_text(encoding="utf-8"))

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.archive_path = self.root / "scanner-alpine.oci.tar"

    def _db(self, overrides=None, drop=(), extra=(), stale=False, parent_extra=()):
        overrides = overrides or {}
        blocks = ["P:musl\nV:1.2.5-r21\n\n", "P:ca-certificates-bundle\nV:20260101-r0\n\n"]
        blocks += [f"P:{n}\nV:{v}\n\n" for n, v in parent_extra]
        if stale:
            for n, v in self.real_manifest["parent"]["base_installed_stale"].items():
                extra_f = "F:etc\nR:securetty\n" if n == "busybox" else ""
                blocks.append(f"P:{n}\nV:{v}\n{extra_f}\n")
        else:
            for pkg in self.real_manifest["packages"]:
                if pkg["name"] in drop:
                    continue
                blocks.append(f"P:{pkg['name']}\nV:{overrides.get(pkg['name'], pkg['version'])}\n\n")
        blocks += [f"P:{n}\nV:{v}\n\n" for n, v in extra]
        return "".join(blocks).encode()

    def _build(self, *, run_entries=(), db_kwargs=None, user="65534:65534", onbuild=None, omit=(), parent_onbuild=None,
               parent_setid=False):
        db_kwargs = db_kwargs or {}
        busybox_mode = 0o4755 if parent_setid else 0o755
        parent_tar = make_tar_bytes([
            ("lib", "", "dir", 0o755), ("lib/apk", "", "dir", 0o755), ("lib/apk/db", "", "dir", 0o755),
            ("lib/apk/db/installed", self._db(stale=True), "file", 0o644),
            ("bin", "", "dir", 0o755),
            ("bin/busybox", b"old-busybox", "file", busybox_mode),
            ("bin/sh", "/bin/busybox", "symlink", 0o777),
            ("usr/lib/libcrypto.so.3", b"old", "file", 0o755),
            ("usr/lib/libssl.so.3", b"old", "file", 0o755),
            ("etc", "", "dir", 0o755),
            ("etc/securetty", b"tty", "file", 0o644),
            ("etc/passwd", b"root", "file", 0o644),
        ])
        parent_gz = gzip.compress(parent_tar, mtime=0)
        parent_config = {
            "architecture": "amd64", "os": "linux",
            "config": {"Cmd": ["/bin/sh"], "Env": ["PATH=/usr/bin"]},
            "rootfs": {"type": "layers", "diff_ids": ["sha256:" + sha256_hex(parent_tar)]},
        }
        if parent_onbuild is not None:
            parent_config["config"]["OnBuild"] = parent_onbuild
        parent_config_bytes = encoded_json(parent_config)
        parent_manifest = {
            "schemaVersion": 2,
            "config": descriptor(parent_config_bytes),
            "layers": [descriptor(parent_gz)],
        }
        manifest = copy.deepcopy(self.real_manifest)
        manifest["parent"]["config_digest"] = parent_manifest["config"]["digest"]
        manifest["parent"]["layer_digest"] = parent_manifest["layers"][0]["digest"]

        files = [
            ("bin/busybox", b"new-busybox", "file", busybox_mode),
            ("usr/lib/libcrypto.so.3", b"new", "file", 0o755),
            ("usr/lib/libssl.so.3", b"new", "file", 0o755),
            ("usr/lib/libclamav.so.12.0.1", CRATE_BLOB, "file", 0o755),
            ("usr/lib/libclamav.so.12", "libclamav.so.12.0.1", "symlink", 0o777),
            ("usr/bin/clamscan", b"clamscan-bytes", "file", 0o755),
            ("usr/bin/freshclam", b"freshclam-bytes", "file", 0o755),
            ("bin/sh", "/bin/busybox", "symlink", 0o777),
        ]
        files = [f for f in files if f[0] not in set(omit)]
        expected = {f[0] for f in files}
        run_tar = make_tar_bytes([
            ("lib/apk/db/installed", self._db(**db_kwargs), "file", 0o644),
            ("lib/apk/db/scripts.tar.gz", b"scripts", "file", 0o644),
            ("etc/apk/world", b"musl\n", "file", 0o644),
            ("var/log/apk.log", b"log\n", "file", 0o644),
            *files, *run_entries,
        ])
        run_gz = gzip.compress(run_tar, mtime=0)
        config = copy.deepcopy(parent_config)
        config["config"]["User"] = user
        if onbuild is not None:
            config["config"]["OnBuild"] = onbuild
        config["rootfs"]["diff_ids"].append("sha256:" + sha256_hex(run_tar))
        config_bytes = encoded_json(config)
        oci_manifest = {
            "schemaVersion": 2,
            "config": descriptor(config_bytes),
            "layers": [parent_manifest["layers"][0], descriptor(run_gz)],
        }
        manifest_bytes = encoded_json(oci_manifest)
        index = {"schemaVersion": 2, "manifests": [{**descriptor(manifest_bytes), "platform": {"os": "linux", "architecture": "amd64"}}]}
        members = {"oci-layout": encoded_json({"imageLayoutVersion": "1.0.0"}), "index.json": encoded_json(index)}
        for blob in (parent_gz, run_gz, config_bytes, manifest_bytes):
            members["blobs/sha256/" + sha256_hex(blob)] = blob
        with tarfile.open(self.archive_path, "w") as archive:
            for name, payload in members.items():
                info = tarfile.TarInfo(name)
                info.size = len(payload)
                archive.addfile(info, io.BytesIO(payload))
        return parent_manifest, parent_config, parent_gz, manifest, expected

    def _inspect(self, **kwargs):
        pm, pc, pl, manifest, expected = self._build(**kwargs)
        return self.m.inspect_oci_archive(self.archive_path, pm, pc, pl, manifest, expected)

    def test_valid_synthetic_image_passes(self):
        result = self._inspect()
        self.assertEqual(result["user"], "65534:65534")
        self.assertTrue(result["apk_layer_verified"])
        self.assertTrue(result["apk_log_verified"])
        self.assertEqual(result["total_packages"], 26)
        self.assertEqual(result["non_target_packages"], 2)
        self.assertIn("musl=1.2.5-r21", result["parent_unchanged_packages"])
        inv = result["embedded_components"]
        self.assertEqual(len(inv["components"]), 3)
        self.assertEqual(inv["file_sha256"]["usr/bin/clamscan"], sha256_hex(b"clamscan-bytes"))

    def test_extra_member_fails(self):
        with self.assertRaisesRegex(ValueError, r"unexpected non-directory members.*usr/bin/evil"):
            self._inspect(run_entries=[("usr/bin/evil", b"x", "file", 0o755)])

    def test_leftover_apk_fails(self):
        with self.assertRaisesRegex(ValueError, r"\.apk file"):
            self._inspect(run_entries=[("tmp/sebaverse-apks/x.apk", b"x", "file", 0o644)])

    def test_setuid_added_fails_but_inherited_allowed(self):
        with self.assertRaisesRegex(ValueError, "Setuid/setgid bit added"):
            self._inspect(run_entries=[("usr/bin/clamscan", b"x", "file", 0o4755)], omit=("usr/bin/clamscan",))
        self.assertTrue(self._inspect(parent_setid=True)["apk_layer_verified"])

    def test_special_file_fails(self):
        with self.assertRaisesRegex(ValueError, "Special file forbidden"):
            self._inspect(run_entries=[("usr/bin/fifo", "", "fifo", 0o644)])

    def test_symlink_escape_fails(self):
        with self.assertRaisesRegex(ValueError, "escapes filesystem root"):
            self._inspect(run_entries=[("usr/lib/libclamav.so.12", "../../../../etc/passwd", "symlink", 0o777)],
                          omit=("usr/lib/libclamav.so.12",))

    def test_write_through_symlinked_directory_fails(self):
        with self.assertRaisesRegex(ValueError, "symlinked directory"):
            self._inspect(run_entries=[("usr/lib/libclamav.so.12/evil", b"x", "file", 0o644)])

    def test_non_root_file_and_world_writable_fail(self):
        with self.assertRaisesRegex(ValueError, "uid/gid must be 0:0"):
            self._inspect(run_entries=[("usr/bin/clamscan", b"x", "file", 0o755, 1000, 1000)], omit=("usr/bin/clamscan",))
        with self.assertRaisesRegex(ValueError, "World-writable"):
            self._inspect(run_entries=[("usr/bin/clamscan", b"x", "file", 0o777)], omit=("usr/bin/clamscan",))

    def test_apk_log_rules(self):
        with self.assertRaisesRegex(ValueError, "apk.log"):
            self._inspect(run_entries=[("var/log/apk.log", b"x" * 70000, "file", 0o644)])
        with self.assertRaisesRegex(ValueError, "apk.log"):
            self._inspect(run_entries=[("var/log/apk.log", "/etc/passwd", "symlink", 0o777)])

    def test_stale_package_left_fails(self):
        for name, ver in self.real_manifest["parent"]["base_installed_stale"].items():
            with self.subTest(name=name):
                with self.assertRaisesRegex(ValueError, "Target package|Stale"):
                    self._inspect(db_kwargs={"overrides": {name: ver}})

    def test_missing_and_extra_package_fail(self):
        with self.assertRaisesRegex(ValueError, "Target package clamav-libs mismatch"):
            self._inspect(db_kwargs={"drop": ("clamav-libs",)})
        with self.assertRaisesRegex(ValueError, "Non-manifest packages changed"):
            self._inspect(db_kwargs={"extra": [("evil-pkg", "1.0-r0")]})

    def test_parent_package_altered_fails(self):
        pm, pc, pl, manifest, expected = self._build()
        # Rebuild with a different musl version in the final DB only.
        original = self._db
        self._db = lambda **kw: original(**kw).replace(b"1.2.5-r21", b"1.2.6-r0") if not kw.get("stale") else original(**kw)
        try:
            with self.assertRaisesRegex(ValueError, "Non-manifest packages changed"):
                self._inspect()
        finally:
            del self._db

    def test_missing_busybox_symlink_fails(self):
        with self.assertRaisesRegex(ValueError, "(?i)busybox"):
            self._inspect(run_entries=[("bin/sh", "/usr/bin/other", "symlink", 0o777)])

    def test_wrong_user_and_onbuild_fail(self):
        with self.assertRaisesRegex(ValueError, "User must be"):
            self._inspect(user="root")
        with self.assertRaisesRegex(ValueError, "OnBuild"):
            self._inspect(onbuild=["RUN id"])

    def test_wrong_parent_layer_digest_fails(self):
        pm, pc, pl, manifest, expected = self._build()
        manifest["parent"]["layer_digest"] = "sha256:" + "b" * 64
        with self.assertRaisesRegex(ValueError, "recipe manifest"):
            self.m.inspect_oci_archive(self.archive_path, pm, pc, pl, manifest, expected)

    def test_helpers_whiteout_directory_coverage(self):
        files = {"bin/busybox"}
        self.assertTrue(self.m._whiteout_allowed("bin", {"bin/busybox": {}}, files, {"bin"}))
        self.assertFalse(self.m._whiteout_allowed("bin", {"bin/busybox": {}, "bin/other": {}}, files, {"bin"}))

    def test_whiteout_of_stale_package_file_accepted(self):
        result = self._inspect(run_entries=[("etc/.wh.securetty", b"", "file", 0o644)])
        self.assertEqual(result["apk_layer_whiteouts"], ["etc/securetty"])

    def test_whiteout_of_etc_passwd_rejected(self):
        with self.assertRaisesRegex(ValueError, "Whiteout of path absent|not covered"):
            self._inspect(run_entries=[("etc/.wh.passwd", b"", "file", 0o644)])

    def test_opaque_whiteout_rejected(self):
        with self.assertRaisesRegex(ValueError, "Opaque whiteout forbidden"):
            self._inspect(run_entries=[("usr/lib/.wh..wh..opq", b"", "file", 0o644)])

    def test_missing_clamscan_fails(self):
        with self.assertRaisesRegex(ValueError, "missing regular file: usr/bin/clamscan"):
            self._inspect(omit=("usr/bin/clamscan",))


class FetchParentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = load_helper()
        cls.manifest = json.loads((RECIPE_DIR / "manifest.json").read_text(encoding="utf-8"))

    def _serve(self, parent, layer=b"layer", config=None, manifest_override=None):
        config = config or {"os": "linux", "architecture": "amd64", "config": {}, "rootfs": {"diff_ids": ["sha256:" + "1" * 64]}}
        config_bytes = encoded_json(config)
        pm = manifest_override or {"config": {"digest": parent["config_digest"]}, "layers": [{"digest": parent["layer_digest"]}]}
        pm_bytes = encoded_json(pm)
        parent = dict(parent, platform_manifest_digest="sha256:" + sha256_hex(pm_bytes))
        blobs = {parent["config_digest"]: config_bytes, parent["layer_digest"]: layer}

        def fake(url, max_bytes, timeout=30, headers=None):
            if "auth.docker.io" in url:
                return b'{"token":"t"}'
            if "/manifests/" in url:
                return pm_bytes
            return blobs[url.rsplit("/", 1)[1]]
        return parent, fake, config_bytes

    def test_digest_mismatch_and_recipe_mismatch_fail(self):
        parent = dict(self.manifest["parent"])
        layer = b"layer"
        parent["layer_digest"] = "sha256:" + sha256_hex(layer)
        parent["config_digest"] = "sha256:" + sha256_hex(encoded_json({"os": "linux", "architecture": "amd64", "config": {}, "rootfs": {"diff_ids": ["sha256:" + "1" * 64]}}))
        p, fake, _ = self._serve(parent, layer)
        with mock.patch.object(self.m, "_https_get", side_effect=fake):
            manifest, config, got = self.m._fetch_parent(p)
        self.assertEqual(got, layer)
        p2, fake2, _ = self._serve(parent, b"tampered-layer-bytes")
        with mock.patch.object(self.m, "_https_get", side_effect=fake2):
            with self.assertRaisesRegex(ValueError, "layer digest mismatch"):
                self.m._fetch_parent(p2)
        p3, fake3, _ = self._serve(parent, layer, manifest_override={"config": {"digest": "sha256:" + "c" * 64}, "layers": [{"digest": parent["layer_digest"]}]})
        with mock.patch.object(self.m, "_https_get", side_effect=fake3):
            with self.assertRaisesRegex(ValueError, "config digest differs"):
                self.m._fetch_parent(p3)


class ScanSummaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = load_helper()
        cls.manifest = json.loads((RECIPE_DIR / "manifest.json").read_text(encoding="utf-8"))

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.sbom = self.root / "image-sbom.json"
        self.cves = self.root / "image-cves.json"
        self.inspection = self.root / "inspection.json"
        self.out = self.root / "scan-summary.json"
        self._sbom()
        self.inspection.write_text(json.dumps({"apk_layer_verified": True, "merged_permissions_verified": True}), encoding="utf-8")

    def _sbom(self, names=None):
        names = names if names is not None else [p["name"] for p in self.manifest["packages"]] + ["musl"]
        self.sbom.write_text(json.dumps({"artifacts": [{"name": n, "version": "1", "type": "apk"} for n in names]}), encoding="utf-8")

    def _cves(self, matches, descriptor_name="grype"):
        self.cves.write_text(json.dumps({"matches": matches, "descriptor": {"name": descriptor_name}}), encoding="utf-8")

    def _match(self, cve, sev, pkg="clamav-libs", related=()):
        return {
            "vulnerability": {"id": cve, "severity": sev, "fix": {"state": "unknown", "versions": []}},
            "artifact": {"name": pkg, "version": "1"},
            "relatedVulnerabilities": [{"id": r} for r in related],
        }

    def _clean_kev(self):
        # KEV artifacts are write-once; tests that summarize repeatedly in one directory reset them.
        for name in ("kev.json", "kev.provenance.json"):
            (self.root / name).unlink(missing_ok=True)

    def _run(self, kev=frozenset()):
        self._clean_kev()
        return self.m.summarize_scan(self.sbom, self.cves, self.out, **synthetic_kev(kev), inspection_path=self.inspection)

    def test_zero_findings(self):
        self._cves([self._match("CVE-1", "Low"), self._match("CVE-2", "Negligible"), self._match("CVE-2026-0003", "Medium")])
        s = self._run()
        self.assertEqual(s["pipeline_verdict"], "VERIFIED_PASS")
        self.assertEqual(s["security_clearance_verdict"], "CANDIDATE_ZERO_HIGH_CRITICAL_UNKNOWN_KEV")
        self.assertEqual(s["by_severity"], {"critical": 0, "high": 0, "medium": 1, "low": 1, "negligible": 1, "unknown": 0})
        self.assertIs(s["scanner_qualified"], False)
        self.assertEqual(json.loads(self.out.read_text()), s)

    def test_clean_empty_matches(self):
        self._cves([])
        self.assertEqual(self._run()["security_clearance_verdict"], "CANDIDATE_ZERO_HIGH_CRITICAL_UNKNOWN_KEV")

    def test_high_critical_unknown_kev_block(self):
        for sev, label in (("High", "HIGH"), ("Critical", "CRITICAL"), ("Unknown", "UNKNOWN"), ("Weird", "UNKNOWN")):
            with self.subTest(sev=sev):
                self._cves([self._match("CVE-9", sev)])
                s = self._run()
                self.assertEqual(s["security_clearance_verdict"], "NOT_CLEARED_BLOCKED_" + label)
                self.assertEqual(s["pipeline_verdict"], "VERIFIED_PASS")
                self.assertEqual(len(s["remaining_actionable"]), 1)
        self._cves([self._match("GHSA-x", "Low", related=("CVE-2026-0077",))])
        s = self._run(kev={"CVE-2026-0077"})
        self.assertEqual(s["kev_matches"], 1)
        self.assertEqual(s["security_clearance_verdict"], "NOT_CLEARED_BLOCKED_KEV")
        self.assertTrue(s["remaining_actionable"][0]["kev"])

    def test_combined_reasons_ordered(self):
        self._cves([self._match("CVE-1", "Critical"), self._match("CVE-2", "High"), self._match("CVE-2026-0003", "Medium")])
        s = self._run(kev={"CVE-2026-0003"})
        self.assertEqual(s["security_clearance_verdict"], "NOT_CLEARED_BLOCKED_CRITICAL_HIGH_KEV")

    def test_malformed_and_missing_inputs_fail_closed(self):
        self._cves([])
        self.cves.write_text("{not json", encoding="utf-8")
        with self.assertRaises(ValueError):
            self._run()
        self.cves.write_text("[]", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "JSON object"):
            self._run()
        self.cves.write_text(json.dumps({"descriptor": {"name": "grype"}}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "matches"):
            self._run()
        self._cves(["bad"])
        with self.assertRaisesRegex(ValueError, "Malformed Grype match"):
            self._run()
        self._cves([], descriptor_name="other")
        with self.assertRaisesRegex(ValueError, "descriptor"):
            self._run()
        self._cves([])
        self.cves.unlink()
        with self.assertRaisesRegex(ValueError, "Missing"):
            self._run()
        self._cves([])
        self.sbom.unlink()
        with self.assertRaisesRegex(ValueError, "Missing"):
            self._run()
        self.assertFalse(self.out.exists())

    def test_pipeline_not_verified_cases(self):
        self._cves([])
        self._clean_kev()
        s = self.m.summarize_scan(self.sbom, self.cves, self.out, **synthetic_kev(), inspection_path=None)
        self.assertEqual(s["pipeline_verdict"], "PIPELINE_NOT_VERIFIED")
        self.assertEqual(s["security_clearance_verdict"], "NOT_CLEARED_PIPELINE_NOT_VERIFIED")
        self._sbom(names=["musl"])
        s = self._run()
        self.assertEqual(s["pipeline_verdict"], "PIPELINE_NOT_VERIFIED")
        self.assertTrue(any("missing manifest packages" in p for p in s["pipeline_problems"]))
        self._sbom()
        self.inspection.write_text(json.dumps({"apk_layer_verified": False}), encoding="utf-8")
        self.assertEqual(self._run()["pipeline_verdict"], "PIPELINE_NOT_VERIFIED")
        self.inspection.unlink()
        with self.assertRaisesRegex(ValueError, "Missing"):
            self._run()

    def test_ignored_matches_fail_closed(self):
        self.cves.write_text(json.dumps({"matches": [], "ignoredMatches": [{"vulnerability": {"id": "CVE-1"}}],
                                         "descriptor": {"name": "grype"}}), encoding="utf-8")
        s = self._run()
        self.assertEqual(s["security_clearance_verdict"], "NOT_CLEARED_BLOCKED_IGNORED_MATCHES")
        self.assertEqual(s["ignored_matches"], 1)

    def test_inconclusive_inventory_surfaced_not_failed(self):
        self._cves([])
        emb = self.root / "embedded-components.json"
        emb.write_text(json.dumps({"inventory_inconclusive": True, "components": []}), encoding="utf-8")
        s = self.m.summarize_scan(self.sbom, self.cves, self.out, **synthetic_kev(), inspection_path=self.inspection, embedded_path=emb)
        self.assertIs(s["embedded_inventory_inconclusive"], True)
        self.assertEqual(s["pipeline_verdict"], "VERIFIED_PASS")

    def test_summary_carries_verified_kev_provenance_and_saved_artifact(self):
        self._cves([self._match("GHSA-x", "Low", related=("CVE-2026-0077",))])
        s = self._run(kev={"CVE-2026-0077"})
        record = json.loads((self.root / "kev.provenance.json").read_text(encoding="utf-8"))
        self.assertEqual(record, s["kev_provenance"])
        pin = kev_fx.synthetic_pin((self.root / "kev.json").read_bytes())
        ids = self.m.kp.verify_kev_provenance(record, self.root / "kev.json", max_age_days=self.m.KEV_MAX_AGE_DAYS, pin=pin)
        self.assertIn("CVE-2026-0077", ids)
        self.assertEqual(s["kev_matches"], 1)
        self.assertRegex(s["kev_pin_sha256"], "^[0-9a-f]{64}$")

    def test_summary_refuses_without_kev_pin(self):
        self._cves([])
        kev = synthetic_kev()
        del kev["kev_pin"]
        with no_network():
            for kw in (kev, {}):
                with self.subTest(kw=sorted(kw)), self.assertRaisesRegex(ValueError, "kev_pin_missing"):
                    self.m.summarize_scan(self.sbom, self.cves, self.out, inspection_path=self.inspection, **kw)
            with self.assertRaisesRegex(ValueError, "kev_pin_missing"):
                self.m.main(["summarize-scan", "--out-dir", str(self.root)])
            pin_path = kev_fx.write_pin(self.root / "pin.json", synthetic_kev()["kev_pin"])
            with self.assertRaisesRegex(ValueError, "kev_bytes_missing"):
                self.m.main(["summarize-scan", "--out-dir", str(self.root), "--kev-pin", str(pin_path)])
        self.assertFalse(self.out.exists())
        self.assertFalse((self.root / "kev.json").exists())
        old = synthetic_kev(released_days_ago=4)  # every catalog-age limit passes; only expiry can fail
        expired = kev_fx.synthetic_pin(old["kev_bytes"], now=datetime.now(timezone.utc) - timedelta(days=3))
        with no_network(), self.assertRaisesRegex(ValueError, "kev_pin_expired"):
            self.m.summarize_scan(self.sbom, self.cves, self.out, inspection_path=self.inspection, kev_pin=expired,
                                  kev_bytes=old["kev_bytes"])
        self.assertFalse(self.out.exists())

    def test_match_id_groups_keeps_related_cves_and_rejects_malformed_related(self):
        v = {"vulnerability": {"id": "GHSA-aaaa-bbbb-cccc"}}
        self.assertEqual(self.m.match_id_groups([{**v, "relatedVulnerabilities": [{"id": "CVE-2026-1234"}]}]),
                         [{"GHSA-aaaa-bbbb-cccc", "CVE-2026-1234"}])
        self.assertEqual(self.m.match_id_groups([v]), [{"GHSA-aaaa-bbbb-cccc"}])
        for related in ({"id": "CVE-2026-1234"}, ["CVE-2026-1234"], [{"id": 5}], [{"id": ""}], [{}], None):
            with self.subTest(repr(related)), self.assertRaises(Exception) as ctx:
                self.m.match_id_groups([{**v, "relatedVulnerabilities": related}])
            self.assertIn("Malformed Grype", str(ctx.exception))

    def test_summary_cannot_be_produced_without_verified_kev(self):
        self._cves([])
        with self.assertRaises(TypeError):  # the unverified kev_ids path no longer exists
            self.m.summarize_scan(self.sbom, self.cves, self.out, kev_ids=set(), inspection_path=self.inspection)
        good = synthetic_kev()
        now = datetime.now(timezone.utc)
        ago = kev_fx.synthetic_pin  # pin built 8.5 d ago (1-day expiry): fetched_at stale fires before expiry
        old_doc = synthetic_kev(released_days_ago=9)
        fetched_stale = {"kev_bytes": old_doc["kev_bytes"],
                         "kev_pin": ago(old_doc["kev_bytes"], now=now - timedelta(days=8, hours=12))}
        for label, kw in {
            "kev_pin_missing": {"kev_bytes": good["kev_bytes"]},
            "dateReleased is stale": synthetic_kev(released_days_ago=40),
            "fetched_at is stale": fetched_stale,
            "below min_count": synthetic_kev(n=10),
            "kev_digest_mismatch": {"kev_bytes": b"not json", "kev_pin": good["kev_pin"]},
        }.items():
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, label):
                self.m.summarize_scan(self.sbom, self.cves, self.out, inspection_path=self.inspection, **kw)
            self.assertFalse(self.out.exists())
            self.assertFalse((self.root / "kev.json").exists())

    def test_cli_defaults_and_kev_fetch(self):
        self._cves([self._match("CVE-2026-0005", "High")])
        stdout = io.StringIO()
        kev = synthetic_kev(("CVE-2026-0005",))
        pin_path = kev_fx.write_pin(self.root / "synthetic-kev-pin.json", kev["kev_pin"])
        kev_file = self.root / "committed-kev.json"
        kev_file.write_bytes(kev["kev_bytes"])
        with no_network(), mock.patch.object(sys, "stdout", stdout):
            rc = self.m.main(["summarize-scan", "--out-dir", str(self.root), "--kev-pin", str(pin_path),
                              "--kev-json", str(kev_file)])
        self.assertEqual(rc, 0)
        self.assertFalse(hasattr(self.m, "_fetch_kev_bytes"))
        s = json.loads(self.out.read_text())
        self.assertEqual(s["kev_matches"], 1)
        self.assertEqual(s["security_clearance_verdict"], "NOT_CLEARED_BLOCKED_HIGH_KEV")
        self.assertNotIn("qualified\": true", self.out.read_text().lower())


if __name__ == "__main__":
    unittest.main()
