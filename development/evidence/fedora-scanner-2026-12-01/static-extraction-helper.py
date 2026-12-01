#!/usr/bin/env python3
"""Limited static RPM-v4 extraction, NOT an RPM replacement or signature verifier.

Sources: https://rpm.org/docs/6.0.x/manual/format_header.html
https://rpm.org/docs/6.0.x/manual/format_v4.html
https://rpm.org/docs/4.20.x/manual/signatures_digests.html
Accept only a complete immutable main header, one RSA signature, and compressed
payload SHA256. Never unpack payloads, run scripts, or perform custom crypto.
The caller must verify signature.bin over header.bin with isolated gpgv and the
expected full Fedora fingerprint, and independently match the whole RPM pin.
"""
import argparse
import hashlib
import json
import re
import struct
from pathlib import Path

MAGIC = bytes.fromhex('8eade80100000000')
MAX_PACKAGE = 512 * 1024 * 1024
MAX_HEADER = 16 * 1024 * 1024


def require(condition, message):
    if not condition:
        raise ValueError(message)


def header(blob, start, region):
    require(start + 16 <= len(blob), 'truncated header intro')
    require(blob[start:start + 8] == MAGIC, 'unsupported header magic')
    n, size = struct.unpack_from('>II', blob, start + 8)
    require(1 <= n <= 4096 and size <= MAX_HEADER, 'header bounds exceeded')
    data_start = start + 16 + n * 16
    end = data_start + size
    require(end <= len(blob), 'truncated header')
    data = blob[data_start:end]
    entries = {}
    ordered = []
    for i in range(n):
        tag, typ, off, count = struct.unpack_from('>IIiI', blob, start + 16 + i * 16)
        require(tag not in entries and off >= 0 and off <= size, 'duplicate tag or invalid offset')
        require(1 <= count <= MAX_HEADER, 'unsupported entry count')
        if typ in (1, 2, 3, 4, 5, 7):
            width = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1}[typ]
            require(off % width == 0 and off + count * width <= size, 'numeric/binary bounds')
            value = data[off:off + count * width]
        elif typ in (6, 8, 9):
            require(typ != 6 or count == 1, 'invalid STRING count')
            require(count <= 65536, 'string count exceeded')
            pos = off
            value = []
            for _ in range(count):
                stop = data.find(b'\0', pos)
                require(stop >= pos, 'unterminated string')
                value.append(data[pos:stop])
                pos = stop + 1
        else:
            raise ValueError('unsupported header type')
        entries[tag] = (typ, off, count, value)
        ordered.append(tag)
    require(ordered[0] == region, 'missing leading immutable region')
    require(ordered[1:] == sorted(ordered[1:]), 'unsorted tags')
    typ, off, count, value = entries[region]
    require((typ, count) == (7, 16) and off + 16 == size, 'unsupported region/dribble layout')
    require(struct.unpack('>IIiI', value) == (region, 7, -n * 16, 16), 'invalid immutable region trailer')
    return entries, end, blob[start:end]


def get(entries, tag, typ, count):
    require(tag in entries, 'missing required tag ' + str(tag))
    t, _, c, value = entries[tag]
    require((t, c) == (typ, count), 'unsupported type/count for tag ' + str(tag))
    return value


def extract(package, out):
    require(package.is_file() and package.stat().st_size <= MAX_PACKAGE, 'package size/type bounds')
    blob = package.read_bytes()
    require(len(blob) >= 96 and blob[:4] == bytes.fromhex('edabeedb'), 'invalid RPM lead')
    require(blob[4:6] == b'\x03\x00', 'unsupported lead version')
    require(struct.unpack_from('>H', blob, 78)[0] == 5, 'unsupported signature layout')
    signatures, sig_end, _ = header(blob, 96, 62)
    # Explicit supported v4 signature tags. Reject v3 and v6 signature formats.
    require(set(signatures) <= {62, 268, 269, 273, 274, 275, 1000, 1004, 1007, 1008}, 'unsupported signature tag')
    signature = get(signatures, 268, 7, signatures.get(268, (None, None, 0))[2])
    require(64 <= len(signature) <= 16384, 'signature size bounds')
    main_start = (sig_end + 7) // 8 * 8
    require(blob[sig_end:main_start] == b'\0' * (main_start - sig_end), 'nonzero signature padding')
    entries, payload_start, main = header(blob, main_start, 63)
    require(5114 not in entries, 'explicit/new RPM format unsupported')
    require(payload_start < len(blob), 'missing payload')
    algorithm = struct.unpack('>I', get(entries, 5093, 4, 1))[0]
    require(algorithm == 8, 'only payload SHA256 supported')
    digest = get(entries, 5092, 8, 1)[0].decode('ascii')
    require(re.fullmatch('[0-9a-f]{64}', digest) is not None, 'invalid payload SHA256')
    actual = hashlib.sha256(blob[payload_start:]).hexdigest()
    require(actual == digest, 'compressed payload digest mismatch')
    # SHA256HEADER is 273 in actual v4 signature headers (not 272 in some docs).
    hd = get(signatures, 273, 6, 1)[0].decode('ascii')
    require(hd == hashlib.sha256(main).hexdigest(), 'main header SHA256 mismatch')
    receipt = {
        'status': 'EXTRACTED_ONLY_SIGNATURE_NOT_YET_VERIFIED',
        'package': str(package.resolve()), 'package_bytes': len(blob),
        'package_sha256': hashlib.sha256(blob).hexdigest(),
        'main_header_offset': main_start, 'main_header_bytes': len(main),
        'main_header_sha256': hd, 'signature_tag': 268,
        'payload_offset': payload_start, 'payload_bytes': len(blob) - payload_start,
        'payload_digest_algorithm': 'SHA256', 'payload_digest_declared': digest,
        'payload_digest_observed': actual,
        'required_next_step': 'gpgv verify signature.bin over header.bin; require exact expected VALIDSIG fingerprint and exit 0',
    }
    # No output exists before every static check succeeds. Never overwrite.
    out.mkdir(parents=False, exist_ok=False)
    for name, content in [('signature.bin', signature), ('header.bin', main),
                          ('receipt.json', (json.dumps(receipt, indent=2) + '\n').encode())]:
        with (out / name).open('xb') as target:
            target.write(content)
    print(json.dumps(receipt, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('package', type=Path)
    parser.add_argument('output_directory', type=Path)
    args = parser.parse_args()
    try:
        extract(args.package, args.output_directory)
    except (ValueError, OSError, UnicodeError, struct.error) as exc:
        parser.exit(1, 'Static extraction refused: ' + str(exc) + '\n')
