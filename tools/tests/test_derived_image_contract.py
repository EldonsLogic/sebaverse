"""Complete synthetic OCI authority/replay/import fixtures; never execute an image."""
import base64
import copy
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


contract = load('derived_contract_tests', ROOT / 'tools/security/derived_image_contract.py')
builder = load('derived_fixture_builder', ROOT / 'tools/security/build_postgres_candidate.py')
runner = load('derived_fixture_runner', ROOT / 'tools/run_postgres_smoke.py')


def encoded(value):
    return json.dumps(value, sort_keys=True).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def desc(data):
    return {'digest': 'sha256:' + sha(data), 'size': len(data)}


def make_layer(entries):
    result = io.BytesIO()
    with tarfile.open(fileobj=result, mode='w') as archive:
        for entry in entries:
            info = tarfile.TarInfo(entry['name'])
            info.uid = entry.get('uid', 0)
            info.gid = entry.get('gid', 0)
            info.mode = entry.get('mode', 0o755)
            kind = entry.get('type', 'file')
            if kind == 'symlink':
                info.type = tarfile.SYMTYPE
                info.linkname = entry['linkname']
                archive.addfile(info)
            elif kind == 'dir':
                info.type = tarfile.DIRTYPE
                archive.addfile(info)
            else:
                data = entry['data']
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))
    return result.getvalue()


def layer(name, data, mode=0o755):
    return make_layer([{'name': name, 'data': data, 'mode': mode}])


class DerivedContractTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.directory = self.root / 'work/f2-security'
        self.directory.mkdir(parents=True)
        context = self.root / 'infra/local/postgres'
        context.mkdir(parents=True)
        tools = self.root / 'tools/security'
        tools.mkdir(parents=True)
        for name in ['derived_image_contract.py', 'build_postgres_candidate.py', 'inspect_postgres_files.py']:
            shutil.copyfile(ROOT / 'tools/security' / name, tools / name)
        proofs = self.root / 'tools/proofs'
        proofs.mkdir(parents=True)
        shutil.copyfile(ROOT / 'tools/proofs/postgres_option_c.py', proofs / 'postgres_option_c.py')
        self.tools = tools

        parent_installed = (
            'P:musl\nV:1.2.5-r10\n\n'
            'P:busybox\nV:1.37.0-r31\n\n'
            'P:busybox-binsh\nV:1.37.0-r31\n\n'
            'P:libcrypto3\nV:3.5.9-r0\n\n'
        ).encode()
        self.parent_layer = make_layer([
            {'name': 'usr/local/bin/docker-entrypoint.sh', 'data': b'synthetic source, never executed', 'mode': 0o755},
            {'name': 'bin/busybox', 'data': b'parent busybox binary', 'mode': 0o755},
            {'name': 'bin/sh', 'type': 'symlink', 'linkname': '/bin/busybox'},
            {'name': 'bin/ls', 'type': 'symlink', 'linkname': 'busybox'},
            {'name': 'bin/cat', 'type': 'symlink', 'linkname': 'busybox'},
            {'name': 'bin/mkdir', 'type': 'symlink', 'linkname': 'busybox'},
            {'name': 'bin/rm', 'type': 'symlink', 'linkname': 'busybox'},
            {'name': 'bin/chmod', 'type': 'symlink', 'linkname': 'busybox'},
            {'name': 'bin/chown', 'type': 'symlink', 'linkname': 'busybox'},
            {'name': 'usr/bin/env', 'type': 'symlink', 'linkname': '../../bin/busybox'},
            {'name': 'lib/apk/db/installed', 'data': parent_installed, 'mode': 0o644},
        ])
        self.parent_config = {'architecture': 'amd64', 'os': 'linux', 'config': {
            'Entrypoint': ['docker-entrypoint.sh'], 'Cmd': ['postgres']},
            'rootfs': {'type': 'layers', 'diff_ids': ['sha256:' + sha(self.parent_layer)]}}
        parent_config_bytes = encoded(self.parent_config)
        self.parent = {'schemaVersion': 2, 'config': desc(parent_config_bytes), 'layers': [desc(self.parent_layer)]}
        parent_bytes = encoded(self.parent)
        parent_id = desc(parent_bytes)['digest']

        stub = b'authored synthetic replacement, never executed'
        signing_key = b'-----BEGIN PUBLIC KEY-----\nsynthetic-alpine-6165ee59-test-key\n-----END PUBLIC KEY-----\n'
        packages = [
            {'name': 'libcrypto3', 'version': '3.5.10-r0', 'filename': 'libcrypto3-3.5.10-r0.apk', 'sha256': 'a' * 64},
            {'name': 'busybox', 'version': '1.37.0-r32', 'filename': 'busybox-1.37.0-r32.apk', 'sha256': 'b' * 64},
            {'name': 'busybox-binsh', 'version': '1.37.0-r32', 'filename': 'busybox-binsh-1.37.0-r32.apk', 'sha256': 'c' * 64},
        ]
        apk_args = ['/tmp/sebaverse-apks/' + pkg['filename'] for pkg in packages]
        run_line = (
            'RUN --mount=type=bind,source=apks,target=/tmp/sebaverse-apks,readonly '
            + json.dumps(['/sbin/apk', 'add', '--no-network', '--no-scripts', '--no-cache', '--upgrade', *apk_args])
        )
        dockerfile = (
            'FROM docker.io/library/postgres@' + parent_id + '\n'
            + run_line + '\n'
            + 'COPY --chmod=0755 gosu-disabled.sh /usr/local/bin/gosu\n'
            + 'USER postgres\n'
        ).encode()
        (context / 'Dockerfile').write_bytes(dockerfile)
        (context / 'gosu-disabled.sh').write_bytes(stub)
        (context / 'alpine-6165ee59.rsa.pub').write_bytes(signing_key)
        (context / 'README.md').write_text('# Synthetic Option C Postgres Context\n')

        pin = {'index_digest': 'sha256:' + '1' * 64, 'platforms': [
            {'platform': {'os': 'linux', 'architecture': 'amd64'}, 'digest': parent_id}]}
        self.write(self.root / 'infra/images.lock.json', {'postgres': pin})

        manifest_doc = {
            'schema_version': 1,
            'authority': 'AUTH-033',
            'founder_source': 'U49',
            'parent': {
                'index_digest': pin['index_digest'],
                'platform_manifest_digest': parent_id,
                'platform': {'os': 'linux', 'architecture': 'amd64'},
            },
            'alpine_signing_key': {
                'filename': 'alpine-6165ee59.rsa.pub',
                'signature_member': '.SIGN.RSA.alpine-devel@lists.alpinelinux.org-6165ee59.rsa.pub',
                'sha256': sha(signing_key),
            },
            'gosu_stub': {
                'source_path': 'infra/local/postgres/gosu-disabled.sh',
                'target_path': 'usr/local/bin/gosu',
                'sha256': sha(stub),
                'mode': 0o755,
            },
            'packages': packages,
            'required_busybox_symlinks': [
                'bin/sh', 'bin/ls', 'bin/cat', 'bin/mkdir', 'bin/rm', 'bin/chmod', 'bin/chown', 'usr/bin/env',
            ],
        }
        self.write(context / 'manifest.json', manifest_doc)
        manifest_sha = builder.digest(context / 'manifest.json')

        proposal = {
            'platform': 'linux/amd64',
            'parent_platform_manifest': parent_id,
            'recipe_sha256': sha(dockerfile),
            'manifest_sha256': manifest_sha,
            'alpine_signing_key_sha256': sha(signing_key),
            'authored_replacement_sha256': sha(stub),
        }
        self.write(context / 'proposal.json', proposal)
        policy = {
            'schema_version': 1,
            'type': 'derived-oci',
            'platform': {'os': 'linux', 'architecture': 'amd64'},
            'user': 'postgres',
            **{k: proposal[k] for k in contract.BOUND_FIELDS},
            **contract.PATHS,
        }
        self.write(context / 'runtime-source.json', policy)

        apk_data_entries = {
            'libcrypto3': ['usr/lib/libcrypto.so.3'],
            'busybox': ['bin/busybox'],
            'busybox-binsh': ['bin/sh'],
        }
        apk_receipt = {
            'schema_version': 1,
            'authority': 'AUTH-033',
            'founder_source': 'U49',
            'manifest_sha256': manifest_sha,
            'alpine_signing_key_sha256': sha(signing_key),
            'packages': [
                {
                    'name': pkg['name'],
                    'version': pkg['version'],
                    'sha256': pkg['sha256'],
                    'signature_verified': True,
                    'data_entries': apk_data_entries[pkg['name']],
                }
                for pkg in packages
            ],
        }
        self.write(self.directory / 'postgres-option-c-apks.json', apk_receipt)

        self.upgraded_installed = (
            'P:musl\nV:1.2.5-r10\n\n'
            'P:libcrypto3\nV:3.5.10-r0\n\n'
            'P:busybox\nV:1.37.0-r32\n\n'
            'P:busybox-binsh\nV:1.37.0-r32\n\n'
        ).encode()
        self.valid_apk_entries = [
            {'name': 'usr/lib/libcrypto.so.3', 'data': b'upgraded libcrypto3', 'mode': 0o755},
            {'name': 'bin/busybox', 'data': b'upgraded busybox binary', 'mode': 0o755},
            {'name': 'bin/sh', 'type': 'symlink', 'linkname': '/bin/busybox'},
            {'name': 'lib/apk/db/installed', 'data': self.upgraded_installed, 'mode': 0o644},
            {'name': 'etc/apk/world', 'data': b'musl\nbusybox\n', 'mode': 0o644},
            {'name': 'var/log/apk.log', 'data': b'Upgrading busybox (1.37.0-r31 -> 1.37.0-r32)\n', 'mode': 0o644},
        ]
        self.replacement_layer = layer('usr/local/bin/gosu', stub)
        self.archive = self.directory / 'postgres-derived.oci.tar'
        (self.directory / 'postgres-parent-manifest.json').write_bytes(parent_bytes)
        (self.directory / 'postgres-parent-config.json').write_bytes(parent_config_bytes)
        self.proposal = proposal
        self.pin = pin
        self._write_archive_and_build_receipt(make_layer(self.valid_apk_entries))
        self._run_inspector(write=True)

    def _write_archive_and_build_receipt(self, apk_layer_bytes):
        config = copy.deepcopy(self.parent_config)
        config['config']['User'] = 'postgres'
        config['rootfs']['diff_ids'].append('sha256:' + sha(apk_layer_bytes))
        config['rootfs']['diff_ids'].append('sha256:' + sha(self.replacement_layer))
        self.config_bytes = encoded(config)
        manifest = {
            'schemaVersion': 2,
            'config': desc(self.config_bytes),
            'layers': [*self.parent['layers'], desc(apk_layer_bytes), desc(self.replacement_layer)],
        }
        self.manifest_bytes = encoded(manifest)
        descriptor = {**desc(self.manifest_bytes), 'platform': {'os': 'linux', 'architecture': 'amd64'}}
        members = {
            'oci-layout': encoded({'imageLayoutVersion': '1.0.0'}),
            'index.json': encoded({'schemaVersion': 2, 'manifests': [descriptor]}),
        }
        for blob in [self.parent_layer, apk_layer_bytes, self.replacement_layer, self.config_bytes, self.manifest_bytes]:
            members['blobs/sha256/' + sha(blob)] = blob
        with tarfile.open(self.archive, 'w') as archive:
            for name, data in members.items():
                info = tarfile.TarInfo(name)
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))
        receipt = builder.inspect_archive(self.archive, self.parent, self.parent_config)
        inputs = [
            'infra/local/postgres/Dockerfile',
            'infra/local/postgres/gosu-disabled.sh',
            'infra/local/postgres/manifest.json',
            'infra/local/postgres/alpine-6165ee59.rsa.pub',
            'infra/local/postgres/proposal.json',
            'infra/images.lock.json',
        ]
        apk_receipt_path = self.directory / 'postgres-option-c-apks.json'
        receipt.update(
            schema_version=1,
            status='built_option_c_not_cleared',
            archive_path=contract.PATHS['archive'],
            archive_sha256=builder.digest(self.archive),
            apk_receipt_path=contract.PATHS['apk_receipt'],
            apk_receipt_sha256=builder.digest(apk_receipt_path),
            input_hashes={n: builder.digest(self.root / n) for n in inputs},
            **{k: self.proposal[k] for k in contract.BOUND_FIELDS},
            parent_index_digest=self.pin['index_digest'],
            parent_config_digest=self.parent['config']['digest'],
            parent_manifest_path=contract.PATHS['parent_manifest'],
            parent_config_path=contract.PATHS['parent_config'],
        )
        self.write(self.directory / 'postgres-derived-build.json', receipt)

    def _run_inspector(self, write=False):
        with patch.object(sys, 'path', [str(self.tools), *sys.path]):
            inspector = load('fixture_inspector', self.tools / 'inspect_postgres_files.py')
            return inspector.inspect_artifact(self.directory, write=write)

    def write(self, path, value):
        path.write_text(json.dumps(value))

    def bind(self, path, expected=None):
        actual = builder.digest(path)
        if expected is not None and actual != expected:
            raise ValueError('Bound byte hash differs')
        return actual

    def validate(self):
        return contract.validate(self.root, self.directory, self.bind)

    def metadata(self, runtime):
        return {'manifestDigest': runtime['platform_manifest_digest'], 'imageID': runtime['config_digest'],
                'os': 'linux', 'architecture': 'amd64', 'userInput': runtime['reference'],
                'manifest': base64.b64encode(self.manifest_bytes).decode(),
                'config': base64.b64encode(self.config_bytes).decode()}

    def test_complete_offline_authority_replay_and_scanner_identity(self):
        before = (self.directory / 'postgres-derived-files.json').read_bytes()
        runtime = self.validate()
        contract.validate_source(self.metadata(runtime), runtime, self.root)
        self.assertEqual((self.directory / 'postgres-derived-files.json').read_bytes(), before)
        self.assertTrue(runtime['reference'].startswith('oci-archive:'))

    def test_archive_or_parent_bytes_changed(self):
        for path in [self.archive, self.directory / 'postgres-parent-manifest.json']:
            data = path.read_bytes()
            path.write_bytes(data + b'x')
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.validate()
            path.write_bytes(data)

    def test_forged_files_receipt_or_entrypoint_rejected(self):
        for name in ['postgres-derived-files.json', 'postgres-entrypoint-source.txt']:
            path = self.directory / name
            original = path.read_bytes()
            if name.endswith('.json'):
                value = json.loads(original)
                value['initdb_inputs'] = ['unreviewed.sql']
                self.write(path, value)
            else:
                path.write_bytes(b'changed source')
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.validate()
            path.write_bytes(original)

    def test_runtime_user_or_recipe_changes_fail(self):
        path = self.root / contract.POLICY_PATH
        data = path.read_bytes()
        value = json.loads(data)
        value['user'] = 'root'
        self.write(path, value)
        with self.assertRaisesRegex(ValueError, 'User'):
            self.validate()
        path.write_bytes(data)
        (self.root / 'infra/local/postgres/gosu-disabled.sh').write_bytes(b'changed stub')
        with self.assertRaisesRegex(ValueError, 'hashes'):
            self.validate()

    def test_scanner_source_or_raw_config_substitution(self):
        runtime = self.validate()
        for field, value in [('userInput', 'docker.io/library/postgres:17'), ('imageID', 'sha256:' + 'f' * 64),
                             ('config', base64.b64encode(b'changed').decode()), ('architecture', 'arm64')]:
            metadata = self.metadata(runtime)
            metadata[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                contract.validate_source(metadata, runtime, self.root)

    def test_client_environment_drops_ambient_services_and_plugins(self):
        ambient = {'PGSERVICE': 'untrusted', 'PGOPTIONS': 'untrusted', 'KRB5_CONFIG': 'untrusted',
                   'LDAPURI': 'untrusted', 'PYTHONPATH': 'untrusted', 'OPENSSL_CONF': 'untrusted'}
        with patch.dict(os.environ, ambient):
            env = runner.client_environment(self.root, 'abc1234567', 'synthetic-only', 5432)
        self.assertNotIn('PGSERVICE', env)
        self.assertNotIn('PGOPTIONS', env)
        self.assertNotIn('LDAPURI', env)
        self.assertNotIn('PYTHONPATH', env)
        self.assertEqual(env['OPENSSL_CONF'], '/dev/null')
        self.assertEqual(env['KRB5_CONFIG'], '/dev/null')
        self.assertEqual(env['LDAPNOINIT'], '1')
        self.assertEqual(env['POSTGRES_HOST'], '127.0.0.1')
        self.assertTrue(Path(env['HOME']).is_relative_to(self.root))
        with self.assertRaises(ValueError):
            runner.client_environment(self.root, '../escape', 'synthetic-only', 5432)

    def test_static_import_rejects_wrong_manifest_config_link_before_docker(self):
        runtime = self.validate()
        runtime['config_digest'] = 'sha256:' + 'f' * 64
        with self.assertRaisesRegex(ValueError, 'linkage'):
            runner.load_derived_image(runtime, self.root,
                lambda *args, **kwargs: self.fail('Docker must not run before identity proof'))

    def test_static_docker_import_verifies_exact_config_and_rootfs(self):
        runtime = self.validate()
        commands = []
        class Result:
            stdout = ''
        def execute(command, **kwargs):
            commands.append(command)
            result = Result()
            if command[2] == 'inspect':
                result.stdout = json.dumps({'Id': command[3], 'Descriptor': {'digest': command[3]}, 'Os': 'linux', 'Architecture': 'amd64',
                    'Config': {'User': 'postgres'}, 'RootFS': {'Layers': runtime['rootfs_diff_ids']}})
            return result
        self.assertEqual(runner.load_derived_image(runtime, self.root, execute), runtime['platform_manifest_digest'])
        self.assertEqual(len(commands), 2)
        self.assertTrue(all('run' not in command for command in commands))
        def wrong(command, **kwargs):
            result = Result()
            result.stdout = '{}'
            return result
        with self.assertRaisesRegex(ValueError, 'imported'):
            runner.load_derived_image(runtime, self.root, wrong)

    def test_tampered_apk_receipt_or_manifest_fails_validate(self):
        apk_receipt_path = self.directory / 'postgres-option-c-apks.json'
        build_receipt_path = self.directory / 'postgres-derived-build.json'
        original_apk = apk_receipt_path.read_bytes()
        original_build = build_receipt_path.read_bytes()

        tampered_apk = json.loads(original_apk)
        tampered_apk['packages'][0]['signature_verified'] = False
        self.write(apk_receipt_path, tampered_apk)
        with self.assertRaisesRegex(ValueError, 'APK receipt'):
            self.validate()

        tampered_build = json.loads(original_build)
        tampered_build['apk_receipt_sha256'] = builder.digest(apk_receipt_path)
        self.write(build_receipt_path, tampered_build)
        with self.assertRaisesRegex(ValueError, 'packages differ from manifest'):
            self.validate()

        apk_receipt_path.write_bytes(original_apk)
        build_receipt_path.write_bytes(original_build)

        manifest_path = self.root / 'infra/local/postgres/manifest.json'
        original_manifest = manifest_path.read_bytes()
        tampered_manifest = json.loads(original_manifest)
        tampered_manifest['packages'][0]['sha256'] = 'f' * 64
        self.write(manifest_path, tampered_manifest)
        with self.assertRaisesRegex(ValueError, 'hashes'):
            self.validate()
        manifest_path.write_bytes(original_manifest)

    def test_tampered_apk_log_fails_replay(self):
        base_entries = [e for e in self.valid_apk_entries if e['name'] != 'var/log/apk.log']
        cases = [
            ('symlink', {'name': 'var/log/apk.log', 'type': 'symlink', 'linkname': '/etc/passwd'}, 'regular file'),
            ('oversized', {'name': 'var/log/apk.log', 'data': b'x' * 65537, 'mode': 0o644}, 'exceeds'),
            ('nonroot_uid', {'name': 'var/log/apk.log', 'data': b'ok\n', 'mode': 0o644, 'uid': 1000}, 'uid/gid'),
            ('bad_mode', {'name': 'var/log/apk.log', 'data': b'ok\n', 'mode': 0o777}, 'mode'),
        ]
        for label, log_entry, pattern in cases:
            with self.subTest(case=label):
                self._write_archive_and_build_receipt(make_layer([*base_entries, log_entry]))
                with self.assertRaisesRegex(ValueError, pattern):
                    self._run_inspector(write=False)

    def test_unexpected_or_leftover_file_in_apk_layer_fails_replay(self):
        cases = [
            ('unexpected_file', {'name': 'usr/local/bin/unreviewed', 'data': b'nope', 'mode': 0o755}, 'unexpected non-directory members'),
            ('leftover_apk', {'name': 'tmp/leftover.apk', 'data': b'apk-bytes', 'mode': 0o644}, 'leftover .apk files'),
        ]
        for label, extra_entry, pattern in cases:
            with self.subTest(case=label):
                self._write_archive_and_build_receipt(make_layer([*self.valid_apk_entries, extra_entry]))
                with self.assertRaisesRegex(ValueError, pattern):
                    self._run_inspector(write=False)
