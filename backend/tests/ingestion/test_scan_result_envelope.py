"""Unit tests for the controller-signed scan result envelope (DEV-010 P3). Synthetic keys only."""
import hashlib
import hmac
import traceback

import pytest

from modules.ingestion.contracts import canonical, sign_manifest
from tests.ingestion import scan_result_fixture as fx
from workers.parser import scan_result_envelope as envelope_module
from workers.parser.scan_result_envelope import (
    EXPECTED_FIELDS, FIELDS, MAX_TTL_SECONDS, REASON_CODES, SCHEMA, ScanResultEnvelopeError, sign_scan_result,
    verify_scan_result,
)

KEY = fx.RESULT_KEY
NOW = 1_800_000_000
BINDING = {'dispatch_id': '11111111-1111-4111-8111-111111111111', 'source_sha256': 'a' * 64, 'byte_count': 10}
SCANNER = 'fixture-scanner.v1'


def _expected(**over):
    base = {**BINDING, 'scanner_id': SCANNER, 'definitions_sha256': fx.DEFINITIONS, 'scan_args_sha256': fx.SCAN_ARGS,
            **fx.image_row_fields()}
    base.update(over)
    return base


def _payload(**over):
    payload = fx.payload_for(BINDING, SCANNER, invocation_id='0' * 32, now=NOW)
    payload.update(over)
    return payload


_DEFAULT = object()


def _code(envelope, key=KEY, expected=_DEFAULT, now=NOW):
    with pytest.raises(ScanResultEnvelopeError) as caught:
        verify_scan_result(envelope, key, expected=_expected() if expected is _DEFAULT else expected, now=now)
    error = caught.value
    assert type(error) is ScanResultEnvelopeError and error.code in REASON_CODES and str(error) == error.code
    assert error.__cause__ is None and error.__context__ is None
    rendered = ''.join(traceback.format_exception(error))
    assert KEY.decode() not in rendered and fx.DEFINITIONS not in rendered
    return error.code


def test_constants_and_round_trip():
    assert SCHEMA == 'sebaverse.scan-result.v2'
    assert EXPECTED_FIELDS >= {'image_id', 'binaries_sha256', 'positive_control'}
    assert FIELDS == EXPECTED_FIELDS | {'schema', 'invocation_id', 'status', 'expires_at'}
    assert REASON_CODES == {'invalid_key', 'malformed', 'signature_mismatch', 'binding_mismatch', 'expired'}
    assert MAX_TTL_SECONDS == 120
    signed = sign_scan_result(_payload(), KEY)
    assert set(signed) == {'payload', 'signature'}
    assert signed['signature'] == hmac.new(KEY, canonical(_payload()), hashlib.sha256).hexdigest()
    verified = verify_scan_result(signed, KEY, expected=_expected(), now=NOW)
    assert verified == _payload() and verified is not signed['payload']
    verified['status'] = 'infected'
    assert signed['payload']['status'] == 'clean'
    assert verify_scan_result(signed, KEY, expected=_expected(), now=float(NOW) + 0.5) == _payload()


def test_sign_copies_payload_and_refuses_malformed_or_non_clean():
    payload = _payload()
    signed = sign_scan_result(payload, KEY)
    payload['byte_count'] = 11
    assert signed['payload']['byte_count'] == 10
    for bad in (_payload(status='infected'), _payload(extra=1), {k: v for k, v in _payload().items() if k != 'schema'},
                _payload(byte_count=True), _payload(expires_at=0), _payload(schema='x'), None, []):
        with pytest.raises(ScanResultEnvelopeError) as caught:
            sign_scan_result(bad, KEY)
        assert caught.value.code == 'malformed'


@pytest.mark.parametrize('key', [b'k' * 31, b'k' * 4097, bytearray(KEY), fx.StrSub('k' * 32), 'k' * 32, None,
                                 type('B', (bytes,), {})(KEY)])
def test_keys_must_be_exact_bytes_of_bounded_length(key):
    with pytest.raises(ScanResultEnvelopeError) as caught:
        sign_scan_result(_payload(), key)
    assert caught.value.code == 'invalid_key'
    assert _code(sign_scan_result(_payload(), KEY), key=key) == 'invalid_key'


def test_wrong_key_scan_key_and_forged_signatures():
    good = sign_scan_result(_payload(), KEY)
    assert _code(good, key=fx.OTHER_RESULT_KEY) == 'signature_mismatch'
    assert _code(sign_scan_result(_payload(), b'S' * 32)) == 'signature_mismatch'
    for signature in ('0' * 64, good['signature'][:-1] + ('0' if good['signature'][-1] != '0' else '1')):
        assert _code({'payload': _payload(), 'signature': signature}) == 'signature_mismatch'
    for signature in (good['signature'].upper(), good['signature'][:63], fx.StrSub(good['signature']), None,
                      good['signature'].encode()):
        assert _code({'payload': _payload(), 'signature': signature}) == 'malformed'


def test_launcher_scan_envelope_never_verifies_as_a_result():
    launcher_payload = {k: v for k, v in _payload().items() if k not in ('schema', 'invocation_id')}
    assert _code(sign_manifest(launcher_payload, KEY)) == 'malformed'


@pytest.mark.parametrize('field', sorted(FIELDS))
def test_tampering_any_field_breaks_the_signature_or_shape(field):
    good = sign_scan_result(_payload(), KEY)
    value = good['payload'][field]
    if type(value) is bool:
        changed = not value
    elif type(value) is int:
        changed = value + 1
    elif field == 'status':
        changed = 'infected'
    elif field == 'schema':
        changed = 'sebaverse.scan-result.v1'
    else:
        changed = value[:-1] + ('0' if value[-1] != '0' else '1')
    tampered = {'payload': {**good['payload'], field: changed}, 'signature': good['signature']}
    assert _code(tampered) in ({'malformed'} if field in ('status', 'schema') else {'signature_mismatch'})


@pytest.mark.parametrize('field', sorted(FIELDS))
def test_missing_field_is_malformed_even_with_valid_mac(field):
    assert _code(fx.raw_signed({k: v for k, v in _payload().items() if k != field})) == 'malformed'


@pytest.mark.parametrize('change', [
    {'extra': 'x'}, {'byte_count': True}, {'byte_count': 10.0}, {'byte_count': '10'}, {'byte_count': 0},
    {'expires_at': True}, {'expires_at': float(NOW + 30)}, {'dispatch_id': fx.StrSub(BINDING['dispatch_id'])},
    {'scanner_id': fx.StrSub(SCANNER)}, {'source_sha256': 'A' * 64}, {'definitions_sha256': 'd' * 63},
    {'invocation_id': 'a' * 31}, {'invocation_id': 'A' * 32}, {'scanner_id': 'has space'}, {'dispatch_id': ''},
    {'status': 'Clean'}, {'status': fx.StrSub('clean')}, {'schema': fx.StrSub(SCHEMA)},
], ids=repr)
def test_type_confusion_and_bad_values_are_malformed_even_with_valid_mac(change):
    assert _code(fx.raw_signed(_payload(**change))) == 'malformed'


@pytest.mark.parametrize('envelope', [
    None, 'x', fx.StrSub('x'), [], {'payload': _payload()}, {'signature': '0' * 64},
    {'payload': _payload(), 'signature': '0' * 64, 'extra': 1},
], ids=repr)
def test_envelope_shape(envelope):
    assert _code(envelope) == 'malformed'


@pytest.mark.parametrize('field', sorted(EXPECTED_FIELDS))
def test_binding_mismatch_for_each_expected_field(field):
    value = _expected()[field]
    if type(value) is bool:
        other = not value
    else:
        other = value + 1 if type(value) is int else value[:-1] + ('0' if value[-1] != '0' else '1')
    assert _code(sign_scan_result(_payload(), KEY), expected=_expected(**{field: other})) == 'binding_mismatch'
    if type(value) is bool:
        # An int expected value (1/0) is not the same binding as the signed bool.
        assert _code(sign_scan_result(_payload(), KEY), expected=_expected(**{field: int(value)})) == 'binding_mismatch'
    if type(value) is str:
        # A str-subclass expected value is not the same binding.
        assert _code(sign_scan_result(_payload(), KEY),
                     expected=_expected(**{field: fx.StrSub(value)})) == 'binding_mismatch'


@pytest.mark.parametrize('expected', [None, {}, {**_expected(), 'invocation_id': '0' * 32},
                                      {k: v for k, v in _expected().items() if k != 'scan_args_sha256'}], ids=repr)
def test_expected_must_be_exact_field_set(expected):
    assert _code(sign_scan_result(_payload(), KEY), expected=expected) == 'malformed'


@pytest.mark.parametrize('now', [None, True, '1', float('nan'), float('inf')], ids=repr)
def test_now_must_be_a_finite_number(now):
    assert _code(sign_scan_result(_payload(), KEY), now=now) == 'malformed'


@pytest.mark.parametrize('expires_in,ok', [(-5, False), (0, False), (1, True), (MAX_TTL_SECONDS, True),
                                           (MAX_TTL_SECONDS + 1, False), (10**8, False)])
def test_expiry_window_matches_verify_manifest(expires_in, ok):
    signed = sign_scan_result(_payload(expires_at=NOW + expires_in), KEY)
    if ok:
        assert verify_scan_result(signed, KEY, expected=_expected(), now=NOW)['expires_at'] == NOW + expires_in
    else:
        assert _code(signed) == 'expired'


def test_module_is_standard_library_only():
    import ast
    tree = ast.parse(open(envelope_module.__file__).read())
    modules = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    modules |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert modules <= {'__future__', 'hashlib', 'hmac', 'math', 're', 'modules.ingestion.contracts'}


def test_v1_envelopes_are_refused():
    """AUTH-042 P1: a v1 payload (no image binding) never verifies, even with a valid MAC."""
    v1 = {k: v for k, v in _payload().items() if k not in ('image_id', 'binaries_sha256', 'positive_control')}
    v1['schema'] = 'sebaverse.scan-result.v1'
    assert _code(fx.raw_signed(v1)) == 'malformed'
    assert _code(fx.raw_signed({**_payload(), 'schema': 'sebaverse.scan-result.v1'})) == 'malformed'
    with pytest.raises(ScanResultEnvelopeError):
        sign_scan_result(v1, KEY)


@pytest.mark.parametrize('field,value', [
    ('image_id', 'sebaverse-scanner-a3:candidate'), ('image_id', '7' * 64), ('image_id', 'SHA256:' + '7' * 64),
    ('binaries_sha256', 'B' * 64), ('positive_control', 1), ('positive_control', 'true'), ('positive_control', None),
])
def test_image_fields_are_strictly_typed(field, value):
    assert _code(fx.raw_signed(_payload(**{field: value}))) == 'malformed'


def test_binaries_digest_is_canonical_and_strict():
    from workers.parser.scan_result_envelope import binaries_digest
    a = {'usr/bin/clamscan': '1' * 64, 'usr/lib/x.so': '2' * 64}
    assert binaries_digest(a) == binaries_digest(dict(reversed(list(a.items()))))
    assert binaries_digest(a) == hashlib.sha256(canonical(dict(sorted(a.items())))).hexdigest()
    assert binaries_digest(a) != binaries_digest({**a, 'usr/lib/x.so': '3' * 64})
    for bad in ({}, None, [('a', '1' * 64)], {'a': 'A' * 64}, {'/abs': '1' * 64}, {1: '1' * 64}, fx.DictSub(a)):
        with pytest.raises(ScanResultEnvelopeError):
            binaries_digest(bad)
