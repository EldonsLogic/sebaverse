"""Structure and binding checks; no real scanner or malware is involved."""

from dataclasses import FrozenInstanceError
import hashlib
import json
import re
import unittest

from infra.scanner.synthetic_fixtures import build_synthetic_fixture_bundle


class ScannerFixtureTests(unittest.TestCase):
    def setUp(self):
        self.bundle = build_synthetic_fixture_bundle()

    def test_pdf_structure_offsets_and_stream_lengths(self):
        for artifact in self.bundle.artifacts[:2]:
            with self.subTest(filename=artifact.filename):
                pdf = artifact.content
                self.assertTrue(pdf.startswith(b"%PDF-1.4\n"))
                self.assertTrue(pdf.endswith(b"%%EOF\n"))
                start = re.search(rb"startxref\n([0-9]+)\n%%EOF\n$", pdf)
                self.assertIsNotNone(start)
                xref = int(start.group(1))
                rows = pdf[xref:].splitlines()
                self.assertEqual(rows[:3], [b"xref", b"0 6", b"0000000000 65535 f "])
                actual_objects = list(re.finditer(rb"(?m)^([1-5]) 0 obj\n", pdf[:xref]))
                self.assertEqual([m.group(1) for m in actual_objects], [b"1", b"2", b"3", b"4", b"5"])
                for number, match in enumerate(actual_objects, start=1):
                    self.assertEqual(int(rows[number + 2][:10]), match.start())
                    self.assertEqual(rows[number + 2][10:], b" 00000 n ")
                stream = re.search(rb"/Length ([0-9]+) >>\nstream\n(.*?)endstream", pdf, re.S)
                self.assertIsNotNone(stream)
                self.assertEqual(int(stream.group(1)), len(stream.group(2)))
                self.assertIn(b"/Type /Catalog /Pages 2 0 R", pdf)
                self.assertIn(b"/Type /Pages /Kids [3 0 R] /Count 1", pdf)
                self.assertIn(b"/Parent 2 0 R", pdf)
                self.assertIn(b"/Contents 5 0 R", pdf)
                self.assertIn(b"/Size 6 /Root 1 0 R", pdf[xref:])

    def test_exact_test_hash_rule_matches_only_target(self):
        clean, target, rule = self.bundle.artifacts
        self.assertNotEqual(clean.content, target.content)
        fields = rule.content.decode("ascii").strip().split(":")
        self.assertEqual(len(fields), 3)
        digest, size, name = fields
        self.assertRegex(digest, r"^[0-9a-f]{32}$")
        self.assertEqual(name, "Sebaverse.TestOnly.AuthoredPDF")

        def matches(content):
            return len(content) == int(size) and hashlib.md5(content, usedforsecurity=False).hexdigest() == digest

        self.assertTrue(matches(target.content))
        self.assertFalse(matches(clean.content))
        self.assertFalse(matches(target.content + b"\n"))
        same_size_mutation = target.content.replace(b"distinct", b"DISTINCT", 1)
        self.assertEqual(len(same_size_mutation), len(target.content))
        self.assertFalse(matches(same_size_mutation))

    def test_manifest_binds_all_artifacts_without_verdict(self):
        parsed = json.loads(self.bundle.manifest)
        self.assertEqual(parsed["status"], "unscanned-test-inputs-no-verdict")
        self.assertEqual(parsed["schema"], "Sebaverse.TestOnly.ScannerFixtureBundle.v1")
        self.assertEqual(len(parsed["artifacts"]), 3)
        self.assertEqual(len({row["filename"] for row in parsed["artifacts"]}), 3)
        for artifact, row in zip(self.bundle.artifacts, parsed["artifacts"]):
            self.assertEqual(row["filename"], artifact.filename)
            self.assertEqual(row["size_bytes"], len(artifact.content))
            self.assertEqual(row["sha256"], hashlib.sha256(artifact.content).hexdigest())
            self.assertTrue(artifact.filename.startswith("Sebaverse.TestOnly."))
            artifact.content.decode("ascii")
        self.bundle.manifest.decode("ascii")

    def test_deterministic_immutable_bounded_bundle(self):
        self.assertEqual(self.bundle, build_synthetic_fixture_bundle())
        self.assertIsInstance(self.bundle.artifacts, tuple)
        self.assertIsInstance(self.bundle.manifest, bytes)
        for artifact in self.bundle.artifacts:
            self.assertIsInstance(artifact.content, bytes)
            with self.assertRaises(FrozenInstanceError):
                artifact.content = b"changed"
        with self.assertRaises(FrozenInstanceError):
            self.bundle.manifest = b"changed"
        with self.assertRaises(TypeError):
            self.bundle.artifacts[0] = self.bundle.artifacts[1]
        size = len(self.bundle.manifest) + sum(len(a.content) for a in self.bundle.artifacts)
        self.assertLess(size, 8192)


if __name__ == "__main__":
    unittest.main()
