"""Source delivery is bounded, exact, and cannot execute upstream code."""
import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location('busybox_bundle', Path(__file__).resolve().parents[1] / 'proofs/busybox_source_bundle.py')
m = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(m)


class SourceBundleTests(unittest.TestCase):
    def row(self):
        return {'name': 'sample.patch', 'url': m.BASE + 'sample.patch', 'size': 4,
                'sha256': hashlib.sha256(b'data').hexdigest(),
                'sha512': hashlib.sha512(b'data').hexdigest()}

    def test_cached_bytes_verified_without_network(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(m.urllib.request, 'urlopen', side_effect=AssertionError('network')):
            (Path(tmp) / 'sample.patch').write_bytes(b'data')
            self.assertEqual(m.verified_bytes(self.row(), tmp), ('sample.patch', b'data'))

    def test_changed_source_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'sample.patch').write_bytes(b'evil')
            with self.assertRaises(ValueError):
                m.verified_bytes(self.row(), tmp)

    def test_sha512_and_size_enforced(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'sample.patch').write_bytes(b'data')
            for field, value in [('sha512', '0' * 128), ('size', 5)]:
                row = self.row(); row[field] = value
                with self.assertRaises(ValueError):
                    m.verified_bytes(row, tmp)

    def test_unexpected_host_and_traversal_refused_before_fetch(self):
        with patch.object(m.urllib.request, 'urlopen', side_effect=AssertionError('network')):
            for field, value in [('url', 'https://example.com/sample.patch'), ('name', '../sample.patch')]:
                row = self.row(); row[field] = value
                with self.assertRaises(ValueError):
                    m.verified_bytes(row)

    def test_symlink_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'target').write_bytes(b'data')
            (Path(tmp) / 'sample.patch').symlink_to('target')
            with self.assertRaises(ValueError):
                m.verified_bytes(self.row(), tmp)


if __name__ == '__main__':
    unittest.main()
