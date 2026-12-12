"""Dependency evidence fails closed on drift, unreviewed sources and advisories."""
from pathlib import Path
import hashlib
import importlib.util
import json
import shutil
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('dependencies', ROOT / 'tools/check_dependencies.py')
dependencies = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dependencies)


class DependencyEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        snapshot='third-party/dependency-snapshot.json' if (ROOT/'third-party/dependency-snapshot.json').is_file() else 'development/evidence/f1-dependency-snapshot.json'
        manifest = json.loads((ROOT / snapshot).read_text())
        self.snapshot = snapshot
        self.backend_audit = manifest.get('backend_audit', dependencies.LEGACY_BACKEND_AUDIT)
        paths = list(manifest['sha256']) + [snapshot, 'development/dependency-scope.json']
        for file in paths:
            p = self.root / file
            p.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / file, p)

    def tearDown(self):
        self.temp.cleanup()

    def change(self, file, mutate):
        p = self.root / file
        data = json.loads(p.read_text())
        mutate(data)
        p.write_text(json.dumps(data))

    def errors(self):
        return dependencies.check_snapshot(self.root)

    def test_actual_snapshot_valid(self):
        self.assertEqual([], self.errors())

    def test_lock_drift_invalidates_evidence(self):
        p = self.root / 'backend/uv.lock'
        p.write_text(p.read_text() + '\n# unexpected drift\n')
        self.assertTrue(any('drift' in e for e in self.errors()))

    def test_web_unpinned_range_rejected(self):
        self.change('web/package.json', lambda d: d['dependencies'].update(react='^19.3.1'))
        self.assertTrue(any('Unpinned' in e for e in self.errors()))

    def test_untrusted_registry_rejected(self):
        def mutate(d):
            next(v for k,v in d['packages'].items() if k)['resolved'] = 'https://untrusted.invalid/package.tgz'
        self.change('web/package-lock.json', mutate)
        self.assertTrue(any('Unexpected web artifact' in e for e in self.errors()))

    def test_python_advisory_blocks_gate(self):
        self.change(self.backend_audit, lambda d: d['dependencies'][0].update(vulns=[{'id':'TEST-ADVISORY'}]))
        self.assertTrue(any('Unresolved backend advisory' in e for e in self.errors()))

    def test_incomplete_audit_coverage_rejected(self):
        self.change(self.backend_audit, lambda d: d['dependencies'].pop())
        digest = hashlib.sha256((self.root / self.backend_audit).read_bytes()).hexdigest()
        self.change(self.snapshot, lambda d: d['sha256'].update({self.backend_audit: digest}))
        self.assertIn('Backend audit does not cover the exact locked graph', self.errors())

    def test_explicit_audit_selected_without_rewriting_historical_report(self):
        alternate = 'development/evidence/alternate-backend-audit.json'
        current = (self.root / self.backend_audit).read_bytes()
        (self.root / alternate).write_bytes(current)
        self.change(self.backend_audit, lambda d: d['dependencies'].pop())
        historical_hash = hashlib.sha256((self.root / self.backend_audit).read_bytes()).hexdigest()

        def select(d):
            d['backend_audit'] = alternate
            d['sha256'][alternate] = hashlib.sha256(current).hexdigest()
            d['sha256'][self.backend_audit] = historical_hash

        self.change(self.snapshot, select)
        self.assertEqual([], self.errors())

    def test_missing_selected_audit_rejected(self):
        (self.root / self.backend_audit).unlink()
        self.assertTrue(any('evidence unavailable' in e for e in self.errors()))

    def test_unpinned_audit_path_rejected(self):
        self.change(self.snapshot, lambda d: d.update(backend_audit='development/evidence/unpinned.json'))
        self.assertTrue(any('missing from the evidence hashes' in e for e in self.errors()))

    def test_outside_audit_path_rejected_even_when_pinned(self):
        for path in ('../outside.json', str(self.root / 'absolute.json')):
            with self.subTest(path=path):
                def select(d):
                    d['backend_audit'] = path
                    d['sha256'][path] = '0' * 64

                self.change(self.snapshot, select)
                self.assertEqual(['Backend audit path is outside the dependency snapshot'], self.errors())

    def test_npm_advisory_blocks_gate(self):
        self.change('development/evidence/f1-web-audit.json', lambda d: d['metadata']['vulnerabilities'].update(total=1))
        self.assertTrue(any('web audit result' in e for e in self.errors()))

    def test_ungated_model_asset_rejected(self):
        self.change('development/dependency-scope.json', lambda d: d.update(model_assets_used=['unexpected-weights']))
        self.assertTrue(any('Unexpected enabled model' in e for e in self.errors()))


if __name__ == '__main__':
    unittest.main()
