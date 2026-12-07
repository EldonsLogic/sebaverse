"""Synthetic controller-result signing for broker/bridge tests (DEV-010 P3). Synthetic keys only.

Stands in for `ScannerController.attest_scan_run` output where a test needs a valid result envelope for a known
dispatch without running the controller. The key is a fixed synthetic test value granted by monkeypatching
`service.SCAN_RESULT_KEYS`, never passed to the broker.
"""
import secrets
import time
from types import MappingProxyType

from workers.parser.scan_result_envelope import SCHEMA, sign_scan_result

RESULT_KEY = b'synthetic-result-key-0123456789abcdef'
OTHER_RESULT_KEY = b'synthetic-other-result-key-0123456789'
DEFINITIONS = 'd' * 64
SCAN_ARGS = 'e' * 64


def payload_for(binding, scanner_id, *, definitions=DEFINITIONS, scan_args=SCAN_ARGS, invocation_id=None,
                expires_in=60, now=None):
    current = int(time.time() if now is None else now)
    return {
        'schema': SCHEMA,
        'dispatch_id': binding['dispatch_id'],
        'source_sha256': binding['source_sha256'],
        'byte_count': binding['byte_count'],
        'invocation_id': secrets.token_hex(16) if invocation_id is None else invocation_id,
        'scanner_id': scanner_id,
        'definitions_sha256': definitions,
        'scan_args_sha256': scan_args,
        'status': 'clean',
        'expires_at': current + expires_in,
    }


def signed_result(binding, scanner_id, *, key=RESULT_KEY, **overrides):
    return sign_scan_result(payload_for(binding, scanner_id, **overrides), key)


def grant_result_key(monkeypatch, service, scanner_id, key=RESULT_KEY):
    monkeypatch.setattr(service, 'SCAN_RESULT_KEYS', MappingProxyType({scanner_id: key}))


def raw_signed(payload, key=RESULT_KEY):
    """Sign any payload (even malformed) with a valid HMAC, to prove structure checks do not rely on the MAC."""
    import hashlib
    import hmac
    from modules.ingestion.contracts import canonical
    return {'payload': payload, 'signature': hmac.new(key, canonical(payload), hashlib.sha256).hexdigest()}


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
        'expired': signed_result(binding, scanner_id, expires_in=-5),
        'expires_now': signed_result(binding, scanner_id, expires_in=0),
        'far_future': signed_result(binding, scanner_id, expires_in=121),
        'very_far_future': signed_result(binding, scanner_id, expires_in=10**8),
    }
    for field in ('dispatch_id', 'source_sha256', 'invocation_id', 'scanner_id', 'definitions_sha256',
                  'scan_args_sha256'):
        value = p[field]
        cases['tamper_' + field] = tampered(field, value[:-1] + ('0' if value[-1] != '0' else '1'))
    cases['tamper_byte_count'] = tampered('byte_count', p['byte_count'] + 1)
    cases['tamper_expires_at'] = tampered('expires_at', p['expires_at'] + 1)
    cases['tamper_status'] = tampered('status', 'infected')
    cases['tamper_schema'] = tampered('schema', 'sebaverse.scan-result.v2')
    return cases


BAD_CASES = tuple(sorted(bad_results(
    {'dispatch_id': '11111111-1111-4111-8111-111111111111', 'source_sha256': 'a' * 64, 'byte_count': 10},
    'fixture-scanner.v1')))
