"""Read-only proof of the Option C APK + COPY layers and retained entrypoint bytes."""
from pathlib import Path, PurePosixPath
import hashlib
import io
import json
import tarfile

from build_postgres_candidate import archive_member, digest, load_manifest, load_option_c, require

ROOT = Path(__file__).resolve().parents[2]
GOSU = 'usr/local/bin/gosu'
ENTRYPOINT = 'usr/local/bin/docker-entrypoint.sh'
MAX_LAYER_CONTENT = 1024 * 1024 * 1024
MAX_SOURCE = 128 * 1024
REQUIRED_BUSYBOX_SYMLINKS = (
    'bin/sh',
    'bin/ls',
    'bin/cat',
    'bin/mkdir',
    'bin/rm',
    'bin/chmod',
    'bin/chown',
    'usr/bin/env',
)


def inspect_layer(stream, final, expected_stub, observed=None):
    """Never extract or execute foreign files. Retain only the one target source."""
    entrypoint = None
    seen = set()
    stub_found = False
    total = 0
    with tarfile.open(fileobj=stream, mode='r|*') as layer:
        for member in layer:
            name = member.name.removeprefix('./').rstrip('/')
            require(not PurePosixPath(name).is_absolute() and '..' not in PurePosixPath(name).parts,
                    'Unsafe filesystem-layer path')
            total += member.size
            require(0 <= member.size and total <= MAX_LAYER_CONTENT, 'Expanded layer exceeds bound')
            if final:
                require(name not in seen, 'Duplicate authored-layer path')
                seen.add(name)
                if member.isdir():
                    require(name in {'usr', 'usr/local', 'usr/local/bin'}, 'Unexpected authored-layer directory')
                else:
                    require(name == GOSU and member.isfile(), 'Only the authored regular gosu stub may change')
                    require(member.size <= MAX_SOURCE and member.mode & 0o7777 == 0o755, 'Stub size/mode mismatch')
                    data = layer.extractfile(member).read()
                    require(hashlib.sha256(data).hexdigest() == expected_stub, 'Effective stub differs from authored bytes')
                    stub_found = True
            if observed is not None:
                observed.setdefault('initdb_inputs', set())
                observed.setdefault('debian_wrappers', set())
                if name == 'docker-entrypoint-initdb.d':
                    require(member.isdir(), 'Initdb input directory must not be replaced by a link/file')
                if name.startswith('docker-entrypoint-initdb.d/'):
                    leaf = PurePosixPath(name).name
                    if leaf == '.wh..wh..opq':
                        observed['initdb_inputs'].clear()
                    elif leaf.startswith('.wh.'):
                        observed['initdb_inputs'].discard(str(PurePosixPath(name).with_name(leaf[4:])))
                    elif not member.isdir():
                        observed['initdb_inputs'].add(name)
                if PurePosixPath(name).name in {'pg_ctlcluster', 'pg_createcluster', 'pg_upgradecluster'} and not member.isdir():
                    observed['debian_wrappers'].add(name)
            if name in {'usr/.wh..wh..opq', 'usr/local/.wh..wh..opq',
                        'usr/local/bin/.wh..wh..opq', 'usr/local/bin/.wh.docker-entrypoint.sh'}:
                entrypoint = b''
            if name == ENTRYPOINT:
                require(member.isfile() and member.size <= MAX_SOURCE, 'Entrypoint must be a bounded regular source file')
                entrypoint = layer.extractfile(member).read()
    if final:
        require(stub_found, 'Authored stub missing from COPY layer')
    return entrypoint


def _resolve_symlink(link_path, link_target):
    if link_target.startswith('/'):
        raw_parts = PurePosixPath(link_target).parts[1:]
    else:
        raw_parts = (*PurePosixPath(link_path).parent.parts, *PurePosixPath(link_target).parts)
    resolved = []
    for part in raw_parts:
        if part in {'', '.'}:
            continue
        if part == '..':
            require(bool(resolved), f'Symlink target escapes rootfs: {link_path} -> {link_target}')
            resolved.pop()
        else:
            resolved.append(part)
    require(bool(resolved), f'Symlink target resolves to empty path: {link_path} -> {link_target}')
    return '/'.join(resolved)


def _verify_option_c_layers(option_c, oci_manifest_manifest, apk_receipt, apk_layer_records, fs):
    packages = oci_manifest_manifest.get('packages')
    require(isinstance(packages, list) and len(packages) > 0, 'Option C manifest packages missing')
    receipt_packages = apk_receipt.get('packages')
    require(isinstance(receipt_packages, list) and len(receipt_packages) == len(packages), 'APK receipt package count mismatch')
    expected_apk_paths = set()
    for expected, actual in zip(packages, receipt_packages):
        require(
            actual.get('name') == expected['name']
            and actual.get('version') == expected['version']
            and actual.get('sha256') == expected['sha256']
            and actual.get('signature_verified') is True,
            f"APK receipt record invalid for {expected['name']}",
        )
        entries = actual.get('data_entries')
        require(isinstance(entries, list) and all(isinstance(e, str) for e in entries), 'APK receipt data_entries malformed')
        expected_apk_paths.update(entries)

    normalized_expected_apk = {option_c._normalize_layer_path(p) for p in expected_apk_paths}
    allowed_apk_layer_files = normalized_expected_apk | option_c.APK_DB_ALLOWED_PATHS

    leftover_apks = sorted({norm for norm, _, _ in apk_layer_records if norm.endswith('.apk')})
    unexpected_members = []
    for norm, member, _ in apk_layer_records:
        require(
            member.isfile() or member.isdir() or member.issym() or member.islnk(),
            f'Special file forbidden in APK layer: {norm}',
        )
        if norm == option_c.APK_LOG_PATH:
            require(member.isfile(), f'Invalid {option_c.APK_LOG_PATH} in APK layer: must be a regular file')
            require(
                0 <= member.size <= option_c.MAX_APK_LOG_BYTES,
                f'Invalid {option_c.APK_LOG_PATH} in APK layer: size {member.size} exceeds {option_c.MAX_APK_LOG_BYTES}',
            )
            require(
                member.uid == 0 and member.gid == 0,
                f'Invalid {option_c.APK_LOG_PATH} in APK layer: uid/gid must be 0:0',
            )
            require(
                (member.mode & 0o6000) == 0,
                f'Invalid {option_c.APK_LOG_PATH} in APK layer: setuid/setgid bits forbidden',
            )
            require(
                (member.mode & 0o777) in option_c.ALLOWED_APK_LOG_MODES,
                f'Invalid {option_c.APK_LOG_PATH} in APK layer: mode {oct(member.mode & 0o777)} not allowed',
            )
            continue
        if member.isdir():
            continue
        if norm in option_c.APK_DB_ALLOWED_PATHS:
            require(member.isfile(), f'APK DB path must be a regular file: {norm}')
            continue
        if norm not in allowed_apk_layer_files:
            unexpected_members.append(norm)

    if leftover_apks or unexpected_members:
        details = []
        if leftover_apks:
            details.append(f'leftover .apk files: {leftover_apks}')
        if unexpected_members:
            details.append(f'unexpected non-directory members: {sorted(set(unexpected_members))}')
        raise ValueError('APK layer validation failed (' + '; '.join(details) + ')')

    installed_entry = fs.get('lib/apk/db/installed')
    require(
        installed_entry is not None and installed_entry.get('type') == 'file' and installed_entry.get('content') is not None,
        'Merged filesystem missing lib/apk/db/installed',
    )
    installed_pairs = option_c._parse_apk_installed(installed_entry['content'].decode('utf-8'))
    require(len({n for n, _ in installed_pairs}) == len(installed_pairs), 'Duplicate package entries in lib/apk/db/installed')
    installed_set = set(installed_pairs)
    for stale in option_c.STALE_PACKAGES:
        require(stale not in installed_set, f'Stale package still present in installed DB: {stale[0]}={stale[1]}')

    target_map = {pkg['name']: pkg['version'] for pkg in packages}
    for pkg_name, pkg_version in target_map.items():
        matching_versions = [v for n, v in installed_pairs if n == pkg_name]
        require(
            matching_versions == [pkg_version],
            f'Target package {pkg_name} mismatch in installed DB: {matching_versions} != [{pkg_version}]',
        )
    non_target_packages = sum(1 for n, _ in installed_pairs if n not in target_map)
    require(non_target_packages >= 1, 'Merged installed DB must preserve parent packages')

    required_symlinks = oci_manifest_manifest.get('required_busybox_symlinks')
    require(isinstance(required_symlinks, list) and len(required_symlinks) > 0, 'Manifest required_busybox_symlinks missing')
    normalized_required = [option_c._normalize_layer_path(s) for s in required_symlinks]
    require(set(REQUIRED_BUSYBOX_SYMLINKS) <= set(normalized_required), 'Manifest missing required BusyBox symlinks')
    for norm_sym in normalized_required:
        entry = fs.get(norm_sym)
        require(entry is not None and entry.get('type') == 'symlink', f'Missing required busybox symlink: {norm_sym}')
        target = entry.get('linkname', '')
        require(target in option_c.BUSYBOX_SYMLINK_TARGETS, f'Busybox symlink {norm_sym} has unexpected target: {target!r}')
        resolved = _resolve_symlink(norm_sym, target)
        target_entry = fs.get(resolved)
        require(target_entry is not None and target_entry.get('type') == 'file', f'Busybox symlink {norm_sym} target missing or non-regular: {resolved}')


def inspect_artifact(directory, write=True):
    directory = Path(directory).resolve()
    candidate_root = directory.parents[1] if len(directory.parents) >= 2 else ROOT
    root = candidate_root if (candidate_root / 'infra/local/postgres/manifest.json').is_file() else ROOT
    path = directory / 'postgres-derived.oci.tar'
    receipt = json.loads((directory / 'postgres-derived-build.json').read_text())
    require(digest(path) == receipt['archive_sha256'], 'Derived archive differs from inspected build')
    apk_receipt_path = directory / 'postgres-option-c-apks.json'
    require(apk_receipt_path.is_file() and not apk_receipt_path.is_symlink(), 'Option C APK receipt missing or symlink')
    require(digest(apk_receipt_path) == receipt.get('apk_receipt_sha256'), 'Option C APK receipt differs from build receipt')
    apk_receipt = json.loads(apk_receipt_path.read_text())
    option_c_manifest = load_manifest(root)
    require(digest(root / 'infra/local/postgres/manifest.json') == receipt.get('manifest_sha256'), 'Option C manifest differs from build receipt')
    option_c = load_option_c(root)
    manifest_name = 'blobs/sha256/' + receipt['platform_manifest_digest'].split(':')[1]
    manifest = json.loads(archive_member(path, manifest_name))
    layers = manifest.get('layers')
    require(isinstance(layers, list) and len(layers) >= 2, 'Option C derived image requires at least 2 layers (APK + COPY)')
    source = None
    observed = {}
    fs = {}
    track_paths = {'lib/apk/db/installed', GOSU}
    apk_layer_records = []
    with tarfile.open(path, 'r:*') as archive:
        for index, layer in enumerate(layers):
            name = 'blobs/sha256/' + layer['digest'].split(':')[1]
            extracted = archive.extractfile(name)
            require(extracted is not None, 'Cannot extract OCI layer blob: ' + name)
            layer_bytes = extracted.read()
            data = inspect_layer(io.BytesIO(layer_bytes), index == len(layers) - 1,
                                 receipt['authored_replacement_sha256'], observed)
            if data is not None:
                source = data
            records = option_c._apply_layer_to_fs(layer_bytes, fs, track_paths)
            if index == len(layers) - 2:
                apk_layer_records = records
    _verify_option_c_layers(option_c, option_c_manifest, apk_receipt, apk_layer_records, fs)
    require(bool(source), 'Retained entrypoint not found or removed')
    require(not observed['initdb_inputs'], 'Unexpected executable/source initdb inputs')
    require(not observed['debian_wrappers'], 'Debian helper wrappers require component applicability review')
    if write:
        (directory / 'postgres-entrypoint-source.txt').write_bytes(source)
    result = {
        'status': 'option_c_files_inspected_not_cleared',
        'archive_sha256': receipt['archive_sha256'],
        'platform_manifest_digest': receipt['platform_manifest_digest'],
        'copy_delta': 'only intended directories plus regular 0755 gosu stub; exact authored hash',
        'apk_layer_verified': True,
        'apk_log_verified': True,
        'installed_packages_verified': True,
        'busybox_symlinks_verified': True,
        'stub_sha256': receipt['authored_replacement_sha256'],
        'entrypoint_sha256': hashlib.sha256(source).hexdigest(),
        'entrypoint_source': 'postgres-entrypoint-source.txt',
        'initdb_inputs': sorted(observed['initdb_inputs']),
        'debian_wrappers': sorted(observed['debian_wrappers']),
        'limits': 'Source extracted for manual branch review; no shell/image/DB execution. Lower-layer bytes retained.',
    }
    if write:
        (directory / 'postgres-derived-files.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


if __name__ == '__main__':
    result = inspect_artifact(ROOT / 'work/f2-security')
    print(json.dumps(result, indent=2))
