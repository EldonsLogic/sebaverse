"""Static (AST) guard, runnable without Django: no caller-supplied asset registry on the process entry points."""
import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def references(source):
    refs = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            refs += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            refs += [node.module or ""] + [a.name for a in node.names]
        elif isinstance(node, ast.Name):
            refs.append(node.id)
        elif isinstance(node, ast.Attribute):
            refs.append(node.attr)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            refs.append(node.value)
    return refs


def violations(rel, source):
    """References production code may not make: the test-only runner, or the ungated orchestration seam."""
    refs = references(source)
    found = [r for r in refs if "legacy_runner" in r]
    if rel != "backend/modules/ingestion/service.py":
        found += [r for r in refs if "_legacy_process_transition" in r]
    if rel not in ("backend/modules/ingestion/service.py", "backend/modules/ingestion/authority_bridge.py"):
        found += [r for r in refs if r == "_process"]
    return found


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

    def test_legacy_runner_and_private_process_are_not_used_by_production_code(self):
        files = [p for top in ("backend", "workers", "tools", "infra") for p in (ROOT / top).rglob("*.py")]
        for path in files:
            rel = path.relative_to(ROOT).as_posix()
            if rel.startswith(("backend/tests/", "tools/tests/")) or "/.venv/" in rel or "/node_modules/" in rel:
                continue
            self.assertEqual(violations(rel, path.read_text()), [], rel)

    def test_guard_detects_violations(self):
        for source in ("from tests.ingestion.legacy_runner import legacy_process",
                       "import importlib\nimportlib.import_module('tests.ingestion.legacy_runner')",
                       "x = service._legacy_process_transition",
                       "getattr(service, '_legacy_process_transition')",
                       "from modules.ingestion.service import _process",
                       "service._process(1, None, None, None, runner)",
                       "run = getattr(service, '_process')"):
            with self.subTest(source=source):
                self.assertTrue(violations("backend/modules/other/x.py", source), source)
        self.assertEqual(violations("backend/modules/ingestion/authority_bridge.py",
                                    "from .service import _process\n_process(1)"), [])
        self.assertEqual(violations("backend/modules/ingestion/service.py",
                                    "def _process(): pass\npartial(_legacy_process_transition, 1)"), [])
        self.assertEqual(violations("backend/modules/other/x.py", "def process_upload(): pass"), [])

    def test_process_consumes_controller_signed_result_only(self):
        # AUTH-042 P3: broker and bridge accept only a controller-signed result envelope, never a raw ScanVerdict.
        src = (ROOT / "backend/modules/ingestion/service.py").read_text()
        self.assertIn("verified_scan_result(envelope,scanner_id,str(dispatch),upload.source_sha256,", src)
        self.assertNotIn("accepts_verdict", src)
        self.assertNotIn("set(scan)", src)
        self.assertNotIn("scan['asset_id']", src)
        bridge = (ROOT / "backend/modules/ingestion/authority_bridge.py").read_text()
        self.assertIn("_service.verified_scan_result(", bridge)
        # AUTH-048 S1: the verifier gets the whole keyring plus the configured environment, never a bare key.
        self.assertIn("verify_scan_result(envelope,keyring,expected=expected,environment=environment,now=time.time())",
                      src)
        self.assertNotIn("accepts_verdict", bridge)
        self.assertNotIn("type(verdict) is not ScanVerdict", bridge)

    def test_no_production_code_assigns_runtime_assets(self):
        # Server-owned registry and result-key map: only service.py's single module-level assignment of each is
        # allowed. Nested assignments, setattr(..., NAME) and __dict__/vars()/globals() subscript writes are refused.
        # AUTH-048 S1: the configured key environment is guarded like the keyring.
        guarded = {"RUNTIME_ASSETS", "SCAN_RESULT_KEYS", "SCAN_RESULT_KEY_ENVIRONMENT"}
        service = "backend/modules/ingestion/service.py"
        seen = {name: [] for name in guarded}
        for path in (ROOT / "backend").rglob("*.py"):
            rel = path.relative_to(ROOT).as_posix()
            if rel.startswith("backend/tests/") or "/migrations/" in rel or "/.venv/" in rel:
                continue
            tree = ast.parse(path.read_text())
            top_level = {id(n) for n in tree.body}
            for node in ast.walk(tree):
                targets = []
                if isinstance(node, ast.Assign):
                    targets = node.targets
                elif isinstance(node, (ast.AugAssign, ast.AnnAssign)):
                    targets = [node.target]
                for t in targets:
                    name = t.id if isinstance(t, ast.Name) else getattr(t, "attr", None)
                    if isinstance(t, ast.Subscript) and isinstance(t.slice, ast.Constant):
                        name = t.slice.value
                    if name in guarded:
                        self.assertEqual(rel, service, f"{name} assigned in {rel}:{node.lineno}")
                        self.assertIn(id(node), top_level, f"{name} assigned below module level at {node.lineno}")
                        self.assertNotIsInstance(node, ast.AugAssign)
                        seen[name].append(node.lineno)
                if isinstance(node, ast.Call):
                    fname = getattr(node.func, "id", getattr(node.func, "attr", None))
                    if fname in {"setattr", "delattr"}:
                        for arg in node.args[1:2]:
                            self.assertFalse(isinstance(arg, ast.Constant) and arg.value in guarded,
                                             f"setattr of guarded name in {rel}:{node.lineno}")
                    # Bulk namespace writes and dynamic code can set any module global; refuse them outright.
                    self.assertNotIn(fname, {"exec"}, f"exec in production code {rel}:{node.lineno}")
                    if fname == "update" and isinstance(node.func, ast.Attribute):
                        owner = node.func.value
                        owner_name = getattr(owner, "attr", None) or getattr(getattr(owner, "func", None), "id", None)
                        self.assertNotIn(owner_name, {"__dict__", "vars", "globals"},
                                         f"namespace update in {rel}:{node.lineno}")
        for name, lines in seen.items():
            self.assertEqual(len(lines), 1, f"{name} must be assigned exactly once in {service}: {lines}")


if __name__ == "__main__":
    unittest.main()
