"""Static (AST) guard, runnable without Django: no caller-supplied asset registry on the process entry points."""
import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def params(path, name):
    tree = ast.parse((ROOT / path).read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            a = node.args
            return [x.arg for x in a.posonlyargs + a.args + a.kwonlyargs] + [x.arg for x in (a.vararg, a.kwarg) if x]
    raise AssertionError(f"{name} not found in {path}")


class RuntimeAssetsStaticTests(unittest.TestCase):
    def test_entry_points_have_no_asset_parameter(self):
        for path, name in (("backend/modules/ingestion/service.py", "_process"),
                           ("backend/modules/ingestion/authority_bridge.py", "process_upload")):
            with self.subTest(name=name):
                self.assertFalse([p for p in params(path, name) if "asset" in p.lower()], params(path, name))

    def test_registry_is_module_state_and_default_name_removed(self):
        src = (ROOT / "backend/modules/ingestion/service.py").read_text()
        self.assertIn("RUNTIME_ASSETS=RuntimeAssets()", src)
        self.assertNotIn("DEFAULT_ASSETS", src)
        self.assertNotIn("DEFAULT_ASSETS", (ROOT / "backend/modules/ingestion/authority_bridge.py").read_text())

    def test_no_public_ungated_process_function(self):
        for rel in ("backend/modules/ingestion/service.py", "backend/modules/ingestion/authority_bridge.py"):
            tree = ast.parse((ROOT / rel).read_text())
            top = [n.name for n in tree.body if isinstance(n, ast.FunctionDef)]
            self.assertNotIn("process", top, rel)

    def test_legacy_runner_is_imported_only_by_tests(self):
        for path in list((ROOT / "backend").rglob("*.py")) + list((ROOT / "workers").rglob("*.py")):
            rel = path.relative_to(ROOT).as_posix()
            if rel.startswith("backend/tests/") or "/.venv/" in rel:
                continue
            tree = ast.parse(path.read_text())
            refs = []
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    refs += [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom):
                    refs += [node.module or ""] + [a.name for a in node.names]
                elif isinstance(node, ast.Name):
                    refs.append(node.id)
                elif isinstance(node, ast.Attribute):
                    refs.append(node.attr)
            self.assertFalse([r for r in refs if "legacy_runner" in r], rel)
            if rel != "backend/modules/ingestion/service.py":
                self.assertNotIn("_legacy_process_transition", refs, rel)

    def test_guard_detects_a_violation(self):
        tree = ast.parse("from tests.ingestion.legacy_runner import legacy_process\nx = service._legacy_process_transition")
        refs = []
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                refs += [node.module or ""] + [a.name for a in node.names]
            elif isinstance(node, ast.Attribute):
                refs.append(node.attr)
        self.assertTrue([r for r in refs if "legacy_runner" in r])
        self.assertIn("_legacy_process_transition", refs)

    def test_process_consumes_typed_verdict_only(self):
        src = (ROOT / "backend/modules/ingestion/service.py").read_text()
        self.assertIn("assets.accepts_verdict(scan,upload.source_sha256)", src)
        self.assertNotIn("set(scan)", src)
        self.assertNotIn("scan['asset_id']", src)
        bridge = (ROOT / "backend/modules/ingestion/authority_bridge.py").read_text()
        self.assertIn("_service.RUNTIME_ASSETS.accepts_verdict(verdict, registration.expected['source_sha256'])", bridge)

    def test_no_production_code_assigns_runtime_assets(self):
        for path in (ROOT / "backend").rglob("*.py"):
            rel = path.relative_to(ROOT).as_posix()
            if rel.startswith("backend/tests/") or "/migrations/" in rel or "/.venv/" in rel:
                continue
            for node in ast.walk(ast.parse(path.read_text())):
                targets = []
                if isinstance(node, ast.Assign):
                    targets = node.targets
                elif isinstance(node, (ast.AugAssign, ast.AnnAssign)):
                    targets = [node.target]
                for t in targets:
                    name = t.id if isinstance(t, ast.Name) else getattr(t, "attr", None)
                    if name == "RUNTIME_ASSETS":
                        self.assertEqual((rel, node.lineno), ("backend/modules/ingestion/service.py", node.lineno), rel)
                        self.assertEqual(rel, "backend/modules/ingestion/service.py")


if __name__ == "__main__":
    unittest.main()
