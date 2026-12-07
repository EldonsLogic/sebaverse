"""AUTH-048 S1: ScanResultInvocation model, migration reverse guard and service keyring startup wiring. DB-free.

The real PostgreSQL behaviour (unique races, ambiguous commit, reverse guard on a live table) is in
postgres_probe.py stage `scan-invocation-spend` and runs only in CI; SQLite never substitutes.
"""
import base64
import importlib
import json
import logging
import os
from datetime import timedelta
from types import SimpleNamespace

import pytest
from django.utils import timezone

from modules.ingestion import keyring as keyring_module, service
from modules.ingestion.models import RESULT_CLOCK_SKEW_SECONDS, ScanResultInvocation

migration = importlib.import_module('modules.ingestion.migrations.0010_scan_result_invocation')


def test_model_shape_unique_ids_no_foreign_keys_and_checks():
    fields = {f.name: f for f in ScanResultInvocation._meta.fields}
    assert set(fields) == {'id', 'invocation_id', 'dispatch_id', 'scanner_id', 'key_id', 'expires_at', 'spent_at'}
    assert fields['invocation_id'].unique and fields['invocation_id'].max_length == 32
    assert fields['dispatch_id'].unique and fields['dispatch_id'].get_internal_type() == 'UUIDField'
    assert fields['scanner_id'].max_length == 96 and fields['key_id'].max_length == 32
    assert not any(f.is_relation for f in fields.values())
    names = {c.name for c in ScanResultInvocation._meta.constraints}
    assert names == {'ingestion_scan_invocation_id_hex', 'ingestion_scan_invocation_key_id_hex',
                     'ingestion_scan_invocation_scanner_id'}
    assert ScanResultInvocation._meta.db_table == 'ingestion_scan_result_invocation'


def test_migration_skew_matches_model_and_decision():
    assert migration.RESULT_CLOCK_SKEW_SECONDS == RESULT_CLOCK_SKEW_SECONDS == 60
    assert migration.Migration.dependencies == [('ingestion', '0009_dispatch_stage_claim')]
    run_python = migration.Migration.operations[-1]
    assert run_python.reverse_code is migration.refuse_unexpired_reverse


class _Editor:
    def __init__(self, rows, vendor='postgresql'):
        self.executed = []
        self.rows = rows
        self.connection = SimpleNamespace(vendor=vendor, alias='default')

    def quote_name(self, name):
        return '"' + name + '"'

    def execute(self, sql):
        self.executed.append(sql)


def _apps(rows, seen):
    class Query:
        def __init__(self, cutoff):
            self.cutoff = cutoff

        def exists(self):
            seen.append(self.cutoff)
            return any(expires_at > self.cutoff for expires_at in rows)

    manager = SimpleNamespace(using=lambda alias: SimpleNamespace(
        filter=lambda expires_at__gt: Query(expires_at__gt)))
    model = SimpleNamespace(_meta=SimpleNamespace(db_table='ingestion_scan_result_invocation'), objects=manager)
    return SimpleNamespace(get_model=lambda app, name: model)


@pytest.mark.parametrize('offset,refused', [
    (timedelta(seconds=30), True),                                      # not expired
    (-timedelta(seconds=RESULT_CLOCK_SKEW_SECONDS - 5), True),         # expired but inside skew
    (-timedelta(seconds=RESULT_CLOCK_SKEW_SECONDS + 5), False),        # past expiry + skew
])
def test_reverse_guard_refuses_unexpired_spends_and_locks_first(offset, refused):
    seen = []
    rows = [timezone.now() + offset]
    editor = _Editor(rows)
    if refused:
        with pytest.raises(RuntimeError):
            migration.refuse_unexpired_reverse(_apps(rows, seen), editor)
    else:
        migration.refuse_unexpired_reverse(_apps(rows, seen), editor)
    assert editor.executed == ['LOCK TABLE "ingestion_scan_result_invocation" IN ACCESS EXCLUSIVE MODE']
    assert len(seen) == 1


def test_reverse_guard_allows_empty_table():
    seen = []
    migration.refuse_unexpired_reverse(_apps([], seen), _Editor([]))
    assert len(seen) == 1


# --- Startup wiring (service.py module-level keyring definitions) ---
# service.py is not reloaded: the bridge and other modules hold references to its classes and functions, so a reload
# would split exception identities for later tests. Instead the exact wiring statements are taken from service.py's
# AST and executed in an isolated namespace with the real keyring module.
import ast
from pathlib import Path
from types import MappingProxyType

_WIRING = ('_KEYRING_FORBIDDEN_ROOTS', '_KEYRING_STATE', 'SCAN_RESULT_KEYS', 'SCAN_RESULT_KEY_ENVIRONMENT')


def _wiring_nodes():
    tree = ast.parse(Path(service.__file__).read_text())
    nodes = [n for n in tree.body if isinstance(n, ast.Assign) and len(n.targets) == 1
             and isinstance(n.targets[0], ast.Name) and n.targets[0].id in _WIRING]
    assert [n.targets[0].id for n in nodes] == list(_WIRING)
    return nodes


def _run_wiring(environ, around_load=None):
    """Execute the wiring; `around_load` wraps only the keyring statements (not the static root computation)."""
    roots, *load = _wiring_nodes()
    namespace = {'__file__': service.__file__, 'Path': Path, 'os': SimpleNamespace(environ=environ),
                 '_keyring': keyring_module}
    exec(compile(ast.Module(body=[roots], type_ignores=[]), service.__file__, 'exec'), namespace)
    code = compile(ast.Module(body=load, type_ignores=[]), service.__file__, 'exec')
    if around_load is None:
        exec(code, namespace)
    else:
        around_load(lambda: exec(code, namespace))
    return namespace


def test_wiring_is_the_single_module_level_definition_and_default_is_empty():
    nodes = _wiring_nodes()
    assert 'configured_keyring' in ast.unparse(nodes[1])
    # The live module (imported with the keyring path unset in tests) holds the empty default.
    assert type(service.SCAN_RESULT_KEYS) is MappingProxyType
    if not os.environ.get(keyring_module.KEYRING_PATH_SETTING):
        assert dict(service.SCAN_RESULT_KEYS) == {} and service.SCAN_RESULT_KEY_ENVIRONMENT is None


def test_forbidden_roots_are_repository_and_backend():
    from django.conf import settings
    roots = _run_wiring({})['_KEYRING_FORBIDDEN_ROOTS']
    assert roots == (str(settings.BASE_DIR.parent), str(settings.BASE_DIR))


def test_unset_keyring_reads_nothing_and_is_empty(monkeypatch):
    touched = []
    originals = {name: getattr(os, name) for name in ('open', 'stat', 'lstat', 'fstat')}

    def recorder(name):
        def call(*args, **kwargs):
            touched.append(name)
            return originals[name](*args, **kwargs)
        return call

    def patched(load):
        # Patch only around the keyring load and restore at once, so pytest's own filesystem use is unaffected.
        try:
            for name in originals:
                setattr(os, name, recorder(name))
            load()
        finally:
            for name, original in originals.items():
                setattr(os, name, original)

    state = _run_wiring({keyring_module.KEY_ENVIRONMENT_SETTING: 'synthetic'}, patched)
    assert touched == []
    assert type(state['SCAN_RESULT_KEYS']) is MappingProxyType and dict(state['SCAN_RESULT_KEYS']) == {}
    assert state['SCAN_RESULT_KEY_ENVIRONMENT'] is None


def test_refused_keyring_is_empty_and_logs_only_the_code(tmp_path, caplog, monkeypatch):
    # Judge directories only up to tmp_path (private test seam): host temp ancestors such as a world-writable /tmp
    # would otherwise refuse earlier with keyring_parent, which is correct but host-dependent.
    monkeypatch.setattr(keyring_module, '_CONFIGURED_TRUST_ROOT', str(tmp_path))
    caplog.set_level(logging.DEBUG)
    state = _run_wiring({keyring_module.KEYRING_PATH_SETTING: str(tmp_path / 'missing.json'),
                         keyring_module.KEY_ENVIRONMENT_SETTING: 'synthetic', 'SEBAVERSE_ENV': 'local'})
    assert dict(state['SCAN_RESULT_KEYS']) == {} and state['SCAN_RESULT_KEY_ENVIRONMENT'] is None
    assert str(tmp_path) not in caplog.text
    assert [r.getMessage() for r in caplog.records] == ['scan_result_keyring_refused code=keyring_file']


def test_keyring_inside_repository_is_refused():
    from django.conf import settings
    state = _run_wiring({keyring_module.KEYRING_PATH_SETTING: str(settings.BASE_DIR / 'keyring.json'),
                         keyring_module.KEY_ENVIRONMENT_SETTING: 'synthetic', 'SEBAVERSE_ENV': 'local'})
    assert dict(state['SCAN_RESULT_KEYS']) == {} and state['SCAN_RESULT_KEY_ENVIRONMENT'] is None


def test_valid_keyring_installs_and_never_logs_material(tmp_path, caplog, monkeypatch):
    monkeypatch.setattr(keyring_module, '_CONFIGURED_TRUST_ROOT', str(tmp_path))
    material = os.urandom(32)
    key_id = keyring_module.key_fingerprint(keyring_module.ALG_HMAC_SHA256, material)
    directory = tmp_path / 'keys'
    directory.mkdir(mode=0o700)
    path = directory / 'keyring.json'
    path.write_text(json.dumps({'schema': keyring_module.KEYRING_SCHEMA, 'keys': [{
        'scanner_id': 'fixture-scanner.v1', 'key_id': key_id, 'alg': keyring_module.ALG_HMAC_SHA256,
        'status': 'active', 'environment': 'synthetic', 'not_after': 2**40,
        'material_b64': base64.b64encode(material).decode('ascii')}]}))
    path.chmod(0o600)
    caplog.set_level(logging.DEBUG)
    state = _run_wiring({keyring_module.KEYRING_PATH_SETTING: str(path),
                         keyring_module.KEY_ENVIRONMENT_SETTING: 'synthetic', 'SEBAVERSE_ENV': 'local'})
    assert state['SCAN_RESULT_KEYS'], 'valid keyring under a trusted tmp_path must load'
    assert set(state['SCAN_RESULT_KEYS']) == {('fixture-scanner.v1', key_id)}
    assert state['SCAN_RESULT_KEY_ENVIRONMENT'] == 'synthetic'
    for secret in (material.hex(), base64.b64encode(material).decode('ascii')):
        assert secret not in caplog.text
