"""Unit tests for the controller-signed scan result envelope (DEV-010 P3, AUTH-048 S1 v3). In-process synthetic keys."""
import hashlib
import hmac
import secrets
import traceback
from types import MappingProxyType

import pytest

from modules.ingestion.contracts import canonical, sign_manifest
from modules.ingestion.keyring import ALG_ED25519, KeyEntry, key_fingerprint
from tests.ingestion import scan_result_fixture as fx
from workers.parser import scan_result_envelope as envelope_module
from workers.parser.scan_result_envelope import (
    EXPECTED_FIELDS, FIELDS, MAX_TTL_SECONDS, REASON_CODES, SCHEMA, ScanResultEnvelopeError, sign_scan_result,
    verify_scan_result,
)

NOW = 1_800_000_000
ENV = 'synthetic'
BINDING = {'dispatch_id': '11111111-1111-4111-8111-111111111111', 'source_sha256': 'a' * 64, 'byte_count': 10}
SCANNER = 'fixture-scanner.v1'
OTHER_SCANNER = 'other-scanner.v1'
MATERIAL = fx.RESULT_KEY_MATERIAL
ENTRY = fx.result_entry(SCANNER)
RING = fx.keyring(ENTRY)
SECRETS = (MATERIAL, fx.OTHER_RESULT_KEY_MATERIAL)


def _expected(**over):
    base = {**BINDING, 'scanner_id': SCANNER, 'definitions_sha256': fx.DEFINITIONS, 'scan_args_sha256': fx.SCAN_ARGS,
            **fx.image_row_fields()}
    base.update(over)
    return base


def _payload(entry=ENTRY, **over):
    payload = fx.payload_for(BINDING, entry.scanner_id, invocation_id='0' * 32, now=NOW, key=entry)
    payload.update(over)
    return payload


def _sign(payload=None, entry=ENTRY, now=NOW):
    return sign_scan_result(_payload(entry) if payload is None else payload, entry, now=now)


_DEFAULT = object()


def _assert_content_free(error):
    assert type(error) is ScanResultEnvelopeError and error.code in REASON_CODES and str(error) == error.code
    assert error.__cause__ is None and error.__context__ is None
    rendered = ''.join(traceback.format_exception(error)) + repr(error) + repr(error.args)
    for material in SECRETS:
        assert material.hex() not in rendered and repr(material) not in rendered
    assert fx.DEFINITIONS not in rendered and BINDING['dispatch_id'] not in rendered


def _code(envelope, keys=RING, expected=_DEFAULT, now=NOW, environment=ENV):
    with pytest.raises(ScanResultEnvelopeError) as caught:
        verify_scan_result(envelope, keys, expected=_expected() if expected is _DEFAULT else expected,
                           environment=environment, now=now)
    _assert_content_free(caught.value)
    return caught.value.code


def _sign_code(payload, entry, now=NOW):
    with pytest.raises(ScanResultEnvelopeError) as caught:
        sign_scan_result(payload, entry, now=now)
    _assert_content_free(caught.value)
    return caught.value.code


def _verify(envelope, keys=RING, now=NOW, environment=ENV):
    return verify_scan_result(envelope, keys, expected=_expected(), environment=environment, now=now)


def test_constants_and_round_trip():
    assert SCHEMA == 'sebaverse.scan-result.v3'
    assert EXPECTED_FIELDS >= {'image_id', 'binaries_sha256', 'positive_control'}
    assert FIELDS == EXPECTED_FIELDS | {'schema', 'invocation_id', 'status', 'expires_at', 'key_id', 'environment'}
    assert REASON_CODES == {'invalid_key', 'malformed', 'signature_mismatch', 'binding_mismatch', 'expired',
                            'unknown_key', 'key_revoked', 'key_expired', 'environment_mismatch'}
    assert MAX_TTL_SECONDS == 120
    signed = _sign()
    assert set(signed) == {'payload', 'signature'}
    assert signed['payload']['key_id'] == ENTRY.key_id == key_fingerprint('hmac-sha256', MATERIAL)
    assert signed['payload']['environment'] == ENV
    assert signed['signature'] == hmac.new(MATERIAL, canonical(_payload()), hashlib.sha256).hexdigest()
    verified = _verify(signed)
    assert verified == _payload() and verified is not signed['payload']
    verified['status'] = 'infected'
    assert signed['payload']['status'] == 'clean'
    assert _verify(signed, now=float(NOW) + 0.5) == _payload()


def test_sign_copies_payload_and_refuses_malformed_or_non_clean():
    payload = _payload()
    signed = _sign(payload)
    payload['byte_count'] = 11
    assert signed['payload']['byte_count'] == 10
    for bad in (_payload(status='infected'), _payload(extra=1), {k: v for k, v in _payload().items() if k != 'schema'},
                _payload(byte_count=True), _payload(expires_at=0), _payload(schema='x'), None, [],
                _payload(key_id=ENTRY.key_id.upper()), _payload(environment='Synthetic'),
                {k: v for k, v in _payload().items() if k != 'key_id'}):
        assert _sign_code(bad, ENTRY) == 'malformed'


def _ed25519_entry(scanner_id=SCANNER, status='active'):
    material = secrets.token_bytes(32)
    return KeyEntry(scanner_id=scanner_id, key_id=key_fingerprint(ALG_ED25519, material), alg=ALG_ED25519,
                    status=status, environment=ENV, not_after=fx.NOT_AFTER, material=material)


@pytest.mark.parametrize('key', [MATERIAL, bytearray(MATERIAL), 'k' * 32, None, {'material': MATERIAL},
                                 fx.result_entry(SCANNER, status='verify_only'),
                                 fx.result_entry(SCANNER, status='revoked'),
                                 fx.result_entry(SCANNER, not_after=NOW),
                                 _ed25519_entry()], ids=repr)
def test_only_an_active_usable_keyentry_signs(key):
    payload = _payload(key) if type(key) is KeyEntry else _payload()
    assert _sign_code(payload, key) == 'invalid_key'


@pytest.mark.parametrize('now', [None, True, '1', float('nan'), float('inf')], ids=repr)
def test_sign_now_must_be_a_finite_number(now):
    assert _sign_code(_payload(), ENTRY, now=now) == 'invalid_key'


def test_sign_binds_payload_to_the_signing_entry():
    other_env = fx.result_entry(SCANNER, environment='staging-x')
    assert _sign_code(_payload(key_id=fx.result_entry(SCANNER, material=fx.OTHER_RESULT_KEY).key_id), ENTRY) \
        == 'binding_mismatch'
    assert _sign_code(_payload(environment='staging-x'), ENTRY) == 'binding_mismatch'
    assert _sign_code(_payload(other_env), ENTRY) == 'binding_mismatch'
    assert _sign_code(_payload(scanner_id=OTHER_SCANNER), ENTRY) == 'binding_mismatch'
    near = fx.result_entry(SCANNER, not_after=NOW + 30)
    assert _sign_code(_payload(near, expires_at=NOW + 31), near) == 'binding_mismatch'
    assert _sign(_payload(near, expires_at=NOW + 30), near)['payload']['expires_at'] == NOW + 30


@pytest.mark.parametrize('keys', [dict(RING), fx.DictSub(RING), None, MATERIAL, {(SCANNER, ENTRY.key_id): ENTRY}.items(),
                                  MappingProxyType({SCANNER: MATERIAL}).items()], ids=repr)
def test_keyring_must_be_an_exact_mappingproxy(keys):
    assert _code(_sign(), keys=keys) == 'invalid_key'


def test_keyring_values_must_be_keyentries_filed_under_their_own_slot():
    assert _code(_sign(), keys=MappingProxyType({(SCANNER, ENTRY.key_id): MATERIAL})) == 'invalid_key'
    misfiled = fx.result_entry(OTHER_SCANNER)
    assert _code(_sign(), keys=MappingProxyType({(SCANNER, ENTRY.key_id): misfiled})) == 'invalid_key'
    # Legacy v2-era bare map {scanner_id: bytes} never selects a key.
    assert _code(_sign(), keys=MappingProxyType({SCANNER: MATERIAL})) == 'unknown_key'
    assert _code(_sign(), keys=MappingProxyType({})) == 'unknown_key'


def test_unknown_key_id_is_refused_even_with_a_valid_mac():
    assert _code(fx.raw_signed(_payload(key_id='0' * 32))) == 'unknown_key'
    other = fx.result_entry(SCANNER, material=fx.OTHER_RESULT_KEY)
    assert _code(_sign(entry=other)) == 'unknown_key'


def test_wrong_material_under_a_known_key_id_is_a_signature_mismatch():
    cases = fx.bad_results(BINDING, SCANNER)
    envelope = cases['wrong_material_known_key_id']
    assert envelope['payload']['key_id'] == ENTRY.key_id
    assert _code(envelope, now=envelope['payload']['expires_at'] - 60) == 'signature_mismatch'


def test_fixture_refuses_to_rebind_a_keyentry_to_another_scanner():
    with pytest.raises(AssertionError):
        fx.signed_result(BINDING, OTHER_SCANNER, key=ENTRY)


def test_envelope_scanner_id_cannot_select_another_scanners_key():
    other = fx.result_entry(OTHER_SCANNER, material=fx.OTHER_RESULT_KEY)
    ring = fx.keyring(ENTRY, other)
    forged = _sign(entry=other)  # validly signed by the other scanner's own key
    assert _code(forged, keys=ring) == 'unknown_key'  # looked up under (expected scanner, key_id): absent
    # Same material under both scanners: the entry is found, the MAC holds, the payload scanner binding refuses.
    same = fx.result_entry(OTHER_SCANNER)
    assert _code(_sign(entry=same), keys=fx.keyring(ENTRY, same)) == 'binding_mismatch'


def test_revoked_key_is_refused():
    assert _code(_sign(), keys=fx.keyring(fx.result_entry(SCANNER, status='revoked'))) == 'key_revoked'


def test_verify_only_key_verifies_but_cannot_sign():
    verify_only = fx.result_entry(SCANNER, status='verify_only')
    assert _verify(_sign(), keys=fx.keyring(verify_only)) == _payload()
    assert _sign_code(_payload(verify_only), verify_only) == 'invalid_key'


def test_not_after_boundary():
    entry = fx.result_entry(SCANNER, not_after=NOW + 2)
    signed = _sign(_payload(entry, expires_at=NOW + 2), entry, now=NOW)
    ring = fx.keyring(entry)
    assert _verify(signed, keys=ring, now=NOW + 1) == signed['payload']  # not_after - 1 verifies
    assert _verify(signed, keys=ring, now=NOW + 1.999) == signed['payload']
    assert _code(signed, keys=ring, now=NOW + 2) == 'key_expired'  # at not_after refuses
    assert _code(signed, keys=ring, now=NOW + 3) == 'key_expired'
    assert _sign_code(_payload(entry, expires_at=NOW + 2), entry, now=NOW + 2) == 'invalid_key'


def test_unimplemented_algorithm_entry_is_refused():
    entry = _ed25519_entry()
    payload = _payload(key_id=entry.key_id)
    assert _code(fx.raw_signed(payload, key=entry.material), keys=fx.keyring(entry)) == 'invalid_key'


def test_environment_mismatch():
    staging = fx.result_entry(SCANNER, environment='staging-x')
    signed = _sign(entry=staging)
    # Entry environment differs from the configured one.
    assert _code(signed, keys=fx.keyring(staging)) == 'environment_mismatch'
    assert _verify(signed, keys=fx.keyring(staging), environment='staging-x') == signed['payload']
    # A staging entry's holder writes the configured environment into the payload: the entry check still refuses.
    forged = fx.raw_signed(_payload(key_id=staging.key_id, environment=ENV), key=staging.material)
    assert _code(forged, keys=fx.keyring(staging)) == 'environment_mismatch'
    # Payload environment differs from the configured one (entry matches, MAC valid).
    assert _code(fx.raw_signed(_payload(environment='staging-x'))) == 'environment_mismatch'
    # Same key bytes but another configured environment.
    assert _code(_sign(), environment='production') == 'environment_mismatch'


@pytest.mark.parametrize('environment', [None, '', 'Synthetic', fx.StrSub(ENV), b'synthetic', 1], ids=repr)
def test_configured_environment_must_be_valid(environment):
    assert _code(_sign(), environment=environment) == 'malformed'


def test_rotation_boundary_and_removal():
    old_material, new_material = secrets.token_bytes(32), secrets.token_bytes(32)
    old_active = fx.result_entry(SCANNER, material=old_material)
    old_verify_only = fx.result_entry(SCANNER, status='verify_only', material=old_material)
    new_active = fx.result_entry(SCANNER, material=new_material)
    old_envelope = _sign(entry=old_active)  # signed before the old key moved to verify_only
    new_envelope = _sign(entry=new_active)
    overlap = fx.keyring(old_verify_only, new_active)
    assert _verify(old_envelope, keys=overlap) == old_envelope['payload']
    assert _verify(new_envelope, keys=overlap) == new_envelope['payload']
    assert _sign_code(_payload(old_verify_only), old_verify_only) == 'invalid_key'
    after = fx.keyring(new_active)
    assert _code(old_envelope, keys=after) == 'unknown_key'
    assert _verify(new_envelope, keys=after) == new_envelope['payload']


def test_wrong_key_scan_key_and_forged_signatures():
    good = _sign()
    assert _code(fx.raw_signed(_payload(), key=fx.OTHER_RESULT_KEY)) == 'signature_mismatch'
    assert _code(fx.raw_signed(_payload(), key=b'S' * 32)) == 'signature_mismatch'
    for signature in ('0' * 64, good['signature'][:-1] + ('0' if good['signature'][-1] != '0' else '1')):
        assert _code({'payload': _payload(), 'signature': signature}) == 'signature_mismatch'
    for signature in (good['signature'].upper(), good['signature'][:63], fx.StrSub(good['signature']), None,
                      good['signature'].encode()):
        assert _code({'payload': _payload(), 'signature': signature}) == 'malformed'


def test_launcher_scan_envelope_never_verifies_as_a_result():
    launcher_payload = {k: v for k, v in _payload().items() if k not in ('schema', 'invocation_id')}
    assert _code(sign_manifest(launcher_payload, MATERIAL)) == 'malformed'


@pytest.mark.parametrize('field', sorted(FIELDS))
def test_tampering_any_field_breaks_the_signature_or_shape(field):
    good = _sign()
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
    # key_id is the only pre-MAC field used (for lookup): a changed key_id finds no entry.
    allowed = {'status': {'malformed'}, 'schema': {'malformed'}, 'key_id': {'unknown_key'}}
    assert _code(tampered) in allowed.get(field, {'signature_mismatch'})


@pytest.mark.parametrize('field', sorted(FIELDS))
def test_missing_field_is_malformed_even_with_valid_mac(field):
    assert _code(fx.raw_signed({k: v for k, v in _payload().items() if k != field})) == 'malformed'


@pytest.mark.parametrize('change', [
    {'extra': 'x'}, {'byte_count': True}, {'byte_count': 10.0}, {'byte_count': '10'}, {'byte_count': 0},
    {'expires_at': True}, {'expires_at': float(NOW + 30)}, {'dispatch_id': fx.StrSub(BINDING['dispatch_id'])},
    {'scanner_id': fx.StrSub(SCANNER)}, {'source_sha256': 'A' * 64}, {'definitions_sha256': 'd' * 63},
    {'invocation_id': 'a' * 31}, {'invocation_id': 'A' * 32}, {'scanner_id': 'has space'}, {'dispatch_id': ''},
    {'status': 'Clean'}, {'status': fx.StrSub('clean')}, {'schema': fx.StrSub(SCHEMA)},
    {'key_id': 'A' * 32}, {'key_id': 'a' * 31}, {'key_id': fx.StrSub('a' * 32)}, {'key_id': None},
    {'environment': 'Synthetic'}, {'environment': ''}, {'environment': fx.StrSub(ENV)}, {'environment': None},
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
    # The key is selected by the expected scanner id, so a different expected scanner finds no entry at all.
    code = 'unknown_key' if field == 'scanner_id' else 'binding_mismatch'
    if type(value) is bool:
        other = not value
    else:
        other = value + 1 if type(value) is int else value[:-1] + ('0' if value[-1] != '0' else '1')
    assert _code(_sign(), expected=_expected(**{field: other})) == code
    if type(value) is bool:
        # An int expected value (1/0) is not the same binding as the signed bool.
        assert _code(_sign(), expected=_expected(**{field: int(value)})) == code
    if type(value) is str:
        # A str-subclass expected value is not the same binding.
        assert _code(_sign(),
                     expected=_expected(**{field: fx.StrSub(value)})) == (
                         'malformed' if field == 'scanner_id' else code)


@pytest.mark.parametrize('expected', [None, {}, {**_expected(), 'invocation_id': '0' * 32},
                                      {k: v for k, v in _expected().items() if k != 'scan_args_sha256'}], ids=repr)
def test_expected_must_be_exact_field_set(expected):
    assert _code(_sign(), expected=expected) == 'malformed'


@pytest.mark.parametrize('now', [None, True, '1', float('nan'), float('inf')], ids=repr)
def test_now_must_be_a_finite_number(now):
    assert _code(_sign(), now=now) == 'malformed'


@pytest.mark.parametrize('expires_in,ok', [(-5, False), (0, False), (1, True), (MAX_TTL_SECONDS, True),
                                           (MAX_TTL_SECONDS + 1, False), (10**8, False)])
def test_expiry_window_matches_verify_manifest(expires_in, ok):
    signed = _sign(_payload(expires_at=NOW + expires_in))
    if ok:
        assert _verify(signed)['expires_at'] == NOW + expires_in
    else:
        assert _code(signed) == 'expired'


def test_module_is_standard_library_only():
    import ast
    tree = ast.parse(open(envelope_module.__file__).read())
    modules = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    modules |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert modules <= {'__future__', 'hashlib', 'hmac', 'math', 're', 'types', 'modules.ingestion.contracts',
                       'modules.ingestion.keyring'}


def test_v1_envelopes_are_refused():
    """AUTH-042 P1: a v1 payload (no image binding) never verifies, even with a valid MAC."""
    v1 = {k: v for k, v in _payload().items() if k not in ('image_id', 'binaries_sha256', 'positive_control')}
    v1['schema'] = 'sebaverse.scan-result.v1'
    assert _code(fx.raw_signed(v1)) == 'malformed'
    assert _code(fx.raw_signed({**_payload(), 'schema': 'sebaverse.scan-result.v1'})) == 'malformed'
    with pytest.raises(ScanResultEnvelopeError):
        _sign(v1)


def test_v2_envelopes_are_refused():
    """AUTH-048 S1: a v2 payload (no key_id/environment) never verifies, even with a valid MAC."""
    v2 = {k: v for k, v in _payload().items() if k not in ('key_id', 'environment')}
    v2['schema'] = 'sebaverse.scan-result.v2'
    assert _code(fx.raw_signed(v2)) == 'malformed'
    assert _code(fx.raw_signed({**_payload(), 'schema': 'sebaverse.scan-result.v2'})) == 'malformed'
    assert _code(fx.raw_signed({**v2, 'schema': SCHEMA})) == 'malformed'
    with pytest.raises(ScanResultEnvelopeError):
        _sign(v2)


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
