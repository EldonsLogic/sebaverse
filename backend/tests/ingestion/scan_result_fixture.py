"""Synthetic controller-result signing for broker/bridge tests (DEV-010 P3, AUTH-048 S1). Synthetic keys only.

Stands in for `ScannerController.attest_scan_run` output where a test needs a valid v3 result envelope for a known
dispatch without running the controller. Key material is generated in-process at import (`secrets.token_bytes`), never
committed or persisted. The keyring is granted by monkeypatching `service.SCAN_RESULT_KEYS` and
`service.SCAN_RESULT_KEY_ENVIRONMENT`, never passed to the broker.
"""
import secrets
import time
from types import MappingProxyType

from modules.ingestion.keyring import ALG_HMAC_SHA256, KeyEntry, key_fingerprint
from workers.parser.scan_result_envelope import SCHEMA, binaries_digest, sign_scan_result

RESULT_KEY_MATERIAL = secrets.token_bytes(32)
OTHER_RESULT_KEY_MATERIAL = secrets.token_bytes(32)
# Compatibility names for existing callers: raw synthetic material, not a KeyEntry.
RESULT_KEY = RESULT_KEY_MATERIAL
OTHER_RESULT_KEY = OTHER_RESULT_KEY_MATERIAL
ENVIRONMENT = 'synthetic'
NOT_AFTER = 2**40  # far future; tests that exercise not_after pass their own
DEFINITIONS = 'd' * 64
SCAN_ARGS = 'e' * 64
# AUTH-042 P1 (schema v2): synthetic pinned scanner image and binary digests.
IMAGE_ID = 'sha256:' + '7' * 64
BINARIES = {'usr/bin/clamscan': '8' * 64, 'usr/lib/libclamav.so.12.0.3': '9' * 64}
BINARIES_SHA256 = binaries_digest(BINARIES)
POSITIVE_CONTROL = True
V1_SCHEMA = 'sebaverse.scan-result.v1'
V2_SCHEMA = 'sebaverse.scan-result.v2'


def image_row_fields(*, image_id=IMAGE_ID, binaries_sha256=BINARIES_SHA256, positive_control=POSITIVE_CONTROL):
    """Registry row fields a v2/v3 result envelope is verified against."""
    return {'image_id': image_id, 'binaries_sha256': binaries_sha256, 'positive_control': positive_control}


def result_entry(scanner_id, *, status='active', environment=ENVIRONMENT, not_after=NOT_AFTER,
                 material=RESULT_KEY_MATERIAL, alg=ALG_HMAC_SHA256):
    """A synthetic keyring entry whose key_id is the material's fingerprint."""
    return KeyEntry(scanner_id=scanner_id, key_id=key_fingerprint(alg, material), alg=alg, status=status,
                    environment=environment, not_after=not_after, material=material)


def keyring(*entries):
    return MappingProxyType({(e.scanner_id, e.key_id): e for e in entries})


def _material(key):
    return key.material if type(key) is KeyEntry else key


def _entry(scanner_id, key):
    """An entry from raw material, or the given KeyEntry when it belongs to scanner_id (never rebound silently)."""
    if type(key) is KeyEntry:
        if key.scanner_id != scanner_id:
            raise AssertionError('fixture KeyEntry belongs to another scanner')
        return key
    return result_entry(scanner_id, material=key)


def payload_for(binding, scanner_id, *, definitions=DEFINITIONS, scan_args=SCAN_ARGS, invocation_id=None,
                expires_in=60, now=None, image_id=IMAGE_ID, binaries_sha256=BINARIES_SHA256,
                positive_control=POSITIVE_CONTROL, key=RESULT_KEY, key_id=None, environment=None):
    current = int(time.time() if now is None else now)
    entry = _entry(scanner_id, key) if key_id is None or environment is None else None
    return {
        'schema': SCHEMA,
        'dispatch_id': binding['dispatch_id'],
        'source_sha256': binding['source_sha256'],
        'byte_count': binding['byte_count'],
        'invocation_id': secrets.token_hex(16) if invocation_id is None else invocation_id,
        'scanner_id': scanner_id,
        'definitions_sha256': definitions,
        'scan_args_sha256': scan_args,
        'image_id': image_id,
        'binaries_sha256': binaries_sha256,
        'positive_control': positive_control,
        'status': 'clean',
        'expires_at': current + expires_in,
        'key_id': entry.key_id if key_id is None else key_id,
        'environment': entry.environment if environment is None else environment,
    }


def signed_result(binding, scanner_id, *, key=RESULT_KEY, **overrides):
    """Sign with the entry for (scanner_id, key); `key` is raw synthetic material or a KeyEntry for that scanner."""
    entry = _entry(scanner_id, key)
    payload = payload_for(binding, scanner_id, key=entry, **overrides)
    return sign_scan_result(payload, entry, now=int(time.time() if overrides.get('now') is None else overrides['now']))


def grant_result_key(monkeypatch, service, scanner_id, key=RESULT_KEY):
    """Install a keyring holding one active synthetic entry for scanner_id and configure the key environment."""
    entry = _entry(scanner_id, key)
    monkeypatch.setattr(service, 'SCAN_RESULT_KEYS', keyring(entry))
    monkeypatch.setattr(service, 'SCAN_RESULT_KEY_ENVIRONMENT', entry.environment)
    return entry


def raw_signed(payload, key=RESULT_KEY):
    """Sign any payload (even malformed) with a valid HMAC, to prove structure checks do not rely on the MAC."""
    import hashlib
    import hmac
    from modules.ingestion.contracts import canonical
    return {'payload': payload,
            'signature': hmac.new(_material(key), canonical(payload), hashlib.sha256).hexdigest()}


class StrSub(str):
    pass


class DictSub(dict):
    pass


def bad_results(binding, scanner_id):
    """Every result the broker and bridge must refuse, keyed by case name. Built from the true binding."""
    from workers.parser.scan_verdict import ScanVerdict
    argv = ['--database=/sigs', '--max-filesize=1M', '--max-scansize=1M', '--max-scantime=5000',
            '--alert-exceeds-max=yes', '--stdout', '/in/clean.pdf']
    good = signed_result(binding, scanner_id)
    p = good['payload']

    def tampered(field, value):
        return {'payload': {**p, field: value}, 'signature': good['signature']}

    def resigned(**changes):
        return raw_signed({**p, **changes})

    def without(field):
        return raw_signed({k: v for k, v in p.items() if k != field})

    cases = {
        'raw_scan_verdict': ScanVerdict.from_run(scanner_id=scanner_id, source_sha256=binding['source_sha256'],
                                                  status='clean', definitions_sha256=DEFINITIONS, argv=argv),
        'unsigned_dict': dict(p),
        'none': None,
        'str_subclass': StrSub('clean'),
        'payload_only_envelope': {'payload': dict(p)},
        'forged_signature': {'payload': dict(p), 'signature': '0' * 64},
        'uppercase_signature': {'payload': dict(p), 'signature': good['signature'].upper()},
        'wrong_key': signed_result(binding, scanner_id, key=OTHER_RESULT_KEY),
        'scan_key_as_result_key': raw_signed(dict(p), key=b'S' * 32),
        'launcher_scan_envelope': raw_signed({k: v for k, v in p.items() if k not in ('schema', 'invocation_id')}),
        'extra_field': resigned(extra='x'),
        'extra_envelope_key': {**good, 'extra': 1},
        'dict_subclass_envelope': DictSub(good),
        'dict_subclass_payload': {'payload': DictSub(p), 'signature': good['signature']},
        'missing_schema': without('schema'),
        'missing_invocation': without('invocation_id'),
        'missing_expires': without('expires_at'),
        'wrong_schema': resigned(schema='sebaverse.scan-result.v0'),
        'status_infected': resigned(status='infected'),
        'bool_byte_count': resigned(byte_count=True),
        'float_byte_count': resigned(byte_count=float(p['byte_count'])),
        'str_byte_count': resigned(byte_count=str(p['byte_count'])),
        'bool_expires': resigned(expires_at=True),
        'str_subclass_dispatch': resigned(dispatch_id=StrSub(p['dispatch_id'])),
        'str_subclass_scanner': resigned(scanner_id=StrSub(p['scanner_id'])),
        'uppercase_source': resigned(source_sha256=p['source_sha256'].upper()),
        'short_invocation': resigned(invocation_id='a' * 31),
        'wrong_source': signed_result({**binding, 'source_sha256': 'f' * 64}, scanner_id),
        'wrong_byte_count': signed_result({**binding, 'byte_count': binding['byte_count'] + 1}, scanner_id),
        'wrong_dispatch': signed_result({**binding, 'dispatch_id': '99999999-9999-4999-8999-999999999999'},
                                        scanner_id),
        'wrong_scanner': signed_result(binding, 'other-scanner.v1'),
        'wrong_definitions': signed_result(binding, scanner_id, definitions='1' * 64),
        'wrong_scan_args': signed_result(binding, scanner_id, scan_args='2' * 64),
        'wrong_image_id': signed_result(binding, scanner_id, image_id='sha256:' + '6' * 64),
        'wrong_binaries': signed_result(binding, scanner_id, binaries_sha256='5' * 64),
        'positive_control_false': signed_result(binding, scanner_id, positive_control=False),
        'positive_control_int': resigned(positive_control=1),
        'image_tag_not_id': resigned(image_id='sebaverse-scanner-a3:candidate'),
        'missing_image_id': without('image_id'),
        'missing_binaries': without('binaries_sha256'),
        'missing_positive_control': without('positive_control'),
        'v1_envelope': raw_signed({**{k: v for k, v in p.items()
                                      if k not in ('image_id', 'binaries_sha256', 'positive_control')},
                                   'schema': V1_SCHEMA}),
        'v1_schema_with_v2_fields': resigned(schema=V1_SCHEMA),
        # AUTH-048 S1: v2 envelopes (no key_id/environment) and v2 schema with v3 fields never verify.
        'v2_envelope': raw_signed({**{k: v for k, v in p.items() if k not in ('key_id', 'environment')},
                                   'schema': V2_SCHEMA}),
        'v2_schema_with_v3_fields': resigned(schema=V2_SCHEMA),
        'unknown_key_id': raw_signed({**p, 'key_id': '0' * 32}),
        'missing_key_id': without('key_id'),
        # Known key_id, wrong material: the lookup succeeds and the MAC fails (signature_mismatch).
        'wrong_material_known_key_id': raw_signed(dict(p), key=OTHER_RESULT_KEY),
        'missing_environment': without('environment'),
        'other_environment': signed_result(binding, scanner_id,
                                           key=result_entry(scanner_id, environment='staging-other')),
        'expired': signed_result(binding, scanner_id, expires_in=-5),
        'expires_now': signed_result(binding, scanner_id, expires_in=0),
        'far_future': signed_result(binding, scanner_id, expires_in=121),
        'very_far_future': signed_result(binding, scanner_id, expires_in=10**8),
    }
    for field in ('dispatch_id', 'source_sha256', 'invocation_id', 'scanner_id', 'definitions_sha256',
                  'scan_args_sha256', 'image_id', 'binaries_sha256', 'key_id', 'environment'):
        value = p[field]
        cases['tamper_' + field] = tampered(field, value[:-1] + ('0' if value[-1] != '0' else '1'))
    cases['tamper_byte_count'] = tampered('byte_count', p['byte_count'] + 1)
    cases['tamper_expires_at'] = tampered('expires_at', p['expires_at'] + 1)
    cases['tamper_status'] = tampered('status', 'infected')
    cases['tamper_schema'] = tampered('schema', V1_SCHEMA)
    cases['tamper_positive_control'] = tampered('positive_control', not p['positive_control'])
    return cases


BAD_CASES = tuple(sorted(bad_results(
    {'dispatch_id': '11111111-1111-4111-8111-111111111111', 'source_sha256': 'a' * 64, 'byte_count': 10},
    'fixture-scanner.v1')))
