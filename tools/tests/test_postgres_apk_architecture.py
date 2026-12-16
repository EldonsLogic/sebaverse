"""Exercise the signed APK architecture policy with synthetic package bytes."""

import gzip
import hashlib
import io
from pathlib import Path
import subprocess
import tarfile
import unittest
from unittest.mock import patch

from tools.proofs import postgres_option_c


SIGNATURE_MEMBER = ".SIGN.RSA.synthetic.rsa.pub"


def gzip_tar(name: str, content: bytes) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        member = tarfile.TarInfo(name)
        member.size = len(content)
        archive.addfile(member, io.BytesIO(content))
    return gzip.compress(buffer.getvalue(), mtime=0)


class ApkArchitectureTests(unittest.TestCase):
    def verify_package(self, arch_lines: str, *, check_architecture: bool = True) -> dict:
        control = gzip_tar(
            ".PKGINFO",
            ("pkgname = synthetic-lib\npkgver = 1.0-r0\nlicense = MIT\n" + arch_lines).encode(),
        )
        apk_bytes = (
            gzip_tar(SIGNATURE_MEMBER, b"synthetic signature")
            + control
            + gzip_tar("usr/share/synthetic.txt", b"synthetic payload")
        )
        spec = {
            "name": "synthetic-lib",
            "version": "1.0-r0",
            "license": "MIT",
            "size": len(apk_bytes),
            "sha256": hashlib.sha256(apk_bytes).hexdigest(),
            "allowed_depends": [],
            "allowed_control_scripts": [],
            "expected_data_entries": 1,
        }
        if check_architecture:
            spec["architecture"] = "x86_64"

        def verify_signature(args, **kwargs):
            self.assertEqual(args[:5], ["openssl", "dgst", "-sha1", "-verify", "synthetic.rsa.pub"])
            self.assertEqual(Path(args[-1]).read_bytes(), control)
            return subprocess.CompletedProcess(args, 0, "Verified OK", "")

        with patch.object(postgres_option_c.subprocess, "run", side_effect=verify_signature):
            return postgres_option_c.verify_apk_bytes(apk_bytes, spec, Path("synthetic.rsa.pub"), SIGNATURE_MEMBER)

    def test_signed_architecture_matches(self):
        self.assertEqual(self.verify_package("arch = x86_64\n")["name"], "synthetic-lib")

    def test_signed_architecture_mismatch(self):
        with self.assertRaisesRegex(ValueError, "arch mismatch"):
            self.verify_package("arch = aarch64\n")

    def test_missing_signed_architecture(self):
        with self.assertRaisesRegex(ValueError, "arch mismatch"):
            self.verify_package("")

    def test_duplicate_signed_architecture(self):
        with self.assertRaisesRegex(ValueError, "arch mismatch"):
            self.verify_package("arch = x86_64\narch = x86_64\n")

    def test_legacy_spec_allows_missing_architecture(self):
        self.assertEqual(self.verify_package("", check_architecture=False)["name"], "synthetic-lib")
