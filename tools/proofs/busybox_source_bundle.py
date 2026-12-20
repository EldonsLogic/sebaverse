"""Assemble pinned BusyBox source as data; never execute package/source code."""
import argparse
import concurrent.futures
import hashlib
import json
from pathlib import Path
import re
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / 'development/evidence/durable-journey-2026-12-19/busybox-source-recovery'
COMMIT = '6886ccb041fe43c9cf0f1a76ad3d9a1f2a24785c'
BASE = f'https://raw.githubusercontent.com/alpinelinux/aports/{COMMIT}/main/busybox/'
MAX_BYTES = 32 * 1024 * 1024


def verified_bytes(row, cache=None):
    name = row['name']
    if not re.fullmatch(r'[A-Za-z0-9_.+-]+', name) or name in ('.', '..'):
        raise ValueError('unsafe source name')
    expected_url = ('https://busybox.net/downloads/' + name
                    if name == 'busybox-1.37.0.tar.bz2' else BASE + name)
    if row['url'] != expected_url or not 0 < row['size'] <= MAX_BYTES:
        raise ValueError('unexpected source URL or size')
    if cache is not None:
        path = Path(cache) / name
        if path.is_symlink() or not path.is_file():
            raise ValueError('missing cached source')
        data = path.read_bytes()
    else:
        with urllib.request.urlopen(row['url'], timeout=30) as response:
            data = response.read(MAX_BYTES + 1)
    if len(data) != row['size'] or hashlib.sha256(data).hexdigest() != row['sha256']:
        raise ValueError('source size/hash mismatch: ' + name)
    if 'sha512' in row and hashlib.sha512(data).hexdigest() != row['sha512']:
        raise ValueError('source SHA512 mismatch: ' + name)
    return name, data


def assemble(output, cache=None, evidence=EVIDENCE):
    manifest_bytes = (evidence / 'manifest.json').read_bytes()
    manifest = json.loads(manifest_bytes)
    rows = list(manifest['files'])
    if manifest['commit'] != COMMIT or len(rows) != 84 or len({r['name'] for r in rows}) != 84:
        raise ValueError('unexpected source manifest')
    recipe_size = json.loads((evidence / 'bundle-inputs.json').read_text())['apkbuild_size']
    rows.append({'name': 'APKBUILD', 'url': BASE + 'APKBUILD',
                 'size': recipe_size, 'sha256': manifest['apkbuild_sha256']})
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        files = dict(pool.map(lambda row: verified_bytes(row, cache), rows))
    recipe_entries = dict((name, digest) for digest, name in
                          re.findall(rb'^([a-f0-9]{128})  ([^\s]+)$', files['APKBUILD'], re.M))
    declared = {r['name'].encode(): r['sha512'].encode() for r in manifest['files'] if 'sha512' in r}
    if len(recipe_entries) != 81 or recipe_entries != declared:
        raise ValueError('recipe source set mismatch')
    license_bytes = (evidence / 'LICENSE.busybox').read_bytes()
    if hashlib.sha256(license_bytes).hexdigest() != manifest['license_sha256']:
        raise ValueError('license hash mismatch')
    files.update({'LICENSE': license_bytes, 'manifest.json': manifest_bytes})
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix('.partial')
    try:
        with zipfile.ZipFile(temporary, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
            for name, data in sorted(files.items()):
                info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o100644 << 16
                archive.writestr(info, data)
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)
    return {'sha256': hashlib.sha256(output.read_bytes()).hexdigest(), 'entries': len(files),
            'execution': False, 'commit': COMMIT}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path)
    parser.add_argument('--output', type=Path, default=ROOT / 'work/f2-security/busybox-corresponding-build-inputs.zip')
    args = parser.parse_args()
    receipt = assemble(args.output, args.cache)
    args.output.with_suffix('.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps(receipt))
