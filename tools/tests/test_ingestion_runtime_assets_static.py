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
        for path, name in (("backend/modules/ingestion/service.py", "process"),
                           ("backend/modules/ingestion/service.py", "_process"),
                           ("backend/modules/ingestion/authority_bridge.py", "process_upload")):
            with self.subTest(name=name):
                self.assertFalse([p for p in params(path, name) if "asset" in p.lower()], params(path, name))

    def test_registry_is_module_state_and_default_name_removed(self):
        src = (ROOT / "backend/modules/ingestion/service.py").read_text()
        self.assertIn("RUNTIME_ASSETS=RuntimeAssets()", src)
        self.assertNotIn("DEFAULT_ASSETS", src)
        self.assertNotIn("DEFAULT_ASSETS", (ROOT / "backend/modules/ingestion/authority_bridge.py").read_text())

    def test_default_registry_is_empty_in_source(self):
        self.assertEqual(src_line("backend/modules/ingestion/service.py", "RUNTIME_ASSETS="), "RUNTIME_ASSETS=RuntimeAssets()")


def src_line(path, prefix):
    return next(l for l in (ROOT / path).read_text().splitlines() if l.startswith(prefix))


if __name__ == "__main__":
    unittest.main()
