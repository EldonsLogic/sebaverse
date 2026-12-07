"""The reviewed asset registry is server-owned module state, not a caller argument (DEV-010 audit finding 1)."""
import inspect

import pytest

from modules.ingestion import authority_bridge, service


def test_process_entry_points_take_no_registry_or_assets():
    for fn in (authority_bridge.SyntheticAuthorityBridge.process_upload, service._process):
        params = inspect.signature(fn).parameters
        assert not any('asset' in name for name in params), fn
    assert list(inspect.signature(authority_bridge.SyntheticAuthorityBridge.process_upload).parameters) == [
        'self', 'upload_id', 'store', 'scanner', 'parser']


def test_extra_registry_argument_is_refused():
    with pytest.raises(TypeError):
        authority_bridge.SyntheticAuthorityBridge.process_upload(None, 1, None, None, None, service.RuntimeAssets())
    from tests.ingestion.legacy_runner import legacy_process
    with pytest.raises(TypeError):
        legacy_process(1, None, None, None, service.RuntimeAssets())


def test_no_public_ungated_process_entry_point_exists():
    assert not hasattr(service, 'process') and not hasattr(authority_bridge, 'process')


def test_server_registry_is_empty_by_default_and_old_default_name_is_gone():
    assert service.RUNTIME_ASSETS == service.RuntimeAssets() and service.RUNTIME_ASSETS.records == ()
    assert not hasattr(service, 'DEFAULT_ASSETS') and not hasattr(authority_bridge, 'DEFAULT_ASSETS')
    assert not service.RUNTIME_ASSETS.permits('scanner', 'fixture-scanner.v1', 'a' * 64)


from tests.ingestion import scan_result_fixture as _fx  # noqa: E402


def _row(**over):
    row = {'kind': 'scanner', 'id': 's.v1', 'reviewed': True, 'scope': 'authored_fixture_only',
           'source_hashes': ['a' * 64], 'definitions_sha256': 'd' * 64, 'scan_args_sha256': 'e' * 64,
           **_fx.image_row_fields()}
    row.update(over)
    return row


def test_scanner_digests_require_one_reviewed_matching_row():
    ok = service.RuntimeAssets((_row(),))
    full = ('d' * 64, 'e' * 64, _fx.IMAGE_ID, _fx.BINARIES_SHA256, True)
    assert ok.scanner_digests('s.v1', 'a' * 64) == full
    assert service.RuntimeAssets().scanner_digests('s.v1', 'a' * 64) is None
    assert ok.scanner_digests('x.v1', 'a' * 64) is None
    assert ok.scanner_digests('s.v1', 'b' * 64) is None
    for row in (_row(definitions_sha256=None), _row(scan_args_sha256='x'), _row(scan_args_sha256='E' * 64),
                _row(reviewed=False), _row(scope='production'), _row(kind='parser'),
                {k: v for k, v in _row().items() if k != 'definitions_sha256'},
                # AUTH-042 P1: a row without the pinned image binding fails closed.
                *({k: v for k, v in _row().items() if k != field}
                  for field in ('image_id', 'binaries_sha256', 'positive_control')),
                _row(image_id='sebaverse-scanner-a3:candidate'), _row(image_id='7' * 64),
                _row(image_id=['sha256:' + '7' * 64]), _row(binaries_sha256='B' * 64), _row(positive_control=1),
                _row(positive_control='true'), _row(positive_control=None)):
        assert service.RuntimeAssets((row,)).scanner_digests('s.v1', 'a' * 64) is None
    # Two reviewed rows that disagree on digests are ambiguous: neither is trusted.
    assert service.RuntimeAssets((_row(), _row(definitions_sha256='1' * 64))).scanner_digests('s.v1', 'a' * 64) is None
    assert service.RuntimeAssets((_row(), _row())).scanner_digests('s.v1', 'a' * 64) == full
    assert service.RuntimeAssets((_row(), _row(positive_control=False))).scanner_digests('s.v1', 'a' * 64) is None


def test_verdict_acceptance_is_gone_and_result_keys_are_empty_server_state():
    from types import MappingProxyType
    assert not hasattr(service.RuntimeAssets, 'accepts_verdict')
    assert type(service.SCAN_RESULT_KEYS) is MappingProxyType and dict(service.SCAN_RESULT_KEYS) == {}
    with pytest.raises(TypeError):
        service.SCAN_RESULT_KEYS['s.v1'] = b'k' * 32
    for fn in (authority_bridge.SyntheticAuthorityBridge.record_clean_scan, service._process,
               service.verified_scan_result):
        assert not any('key' in name for name in inspect.signature(fn).parameters), fn


class _BytesSub(bytes):
    pass


def test_result_keyring_must_be_read_only_keyentries_with_a_configured_environment(monkeypatch):
    """Positive control first, then every malformed keyring, entry or environment refuses a correctly signed envelope."""
    from types import MappingProxyType
    from tests.ingestion import scan_result_fixture as fx
    binding = {'dispatch_id': '11111111-1111-4111-8111-111111111111', 'source_sha256': 'a' * 64, 'byte_count': 10}
    assert service.SCAN_RESULT_KEY_ENVIRONMENT is None
    monkeypatch.setattr(service, 'RUNTIME_ASSETS', service.RuntimeAssets((_row(),)))
    entry = fx.result_entry('s.v1')
    good = fx.signed_result(binding, 's.v1')

    def verify(keys, environment='synthetic', envelope=good, scanner_id='s.v1'):
        monkeypatch.setattr(service, 'SCAN_RESULT_KEYS', keys)
        monkeypatch.setattr(service, 'SCAN_RESULT_KEY_ENVIRONMENT', environment)
        return service.verified_scan_result(envelope, scanner_id, binding['dispatch_id'], 'a' * 64, 10)

    ring = fx.keyring(entry)
    assert verify(ring) is not None
    # The server default (environment None) refuses even with a correct keyring.
    for environment in (None, 'staging-x', fx.StrSub('synthetic'), b'synthetic'):
        assert verify(ring, environment) is None, environment
    assert verify(dict(ring)) is None
    assert verify(fx.DictSub(ring)) is None
    # Legacy bare map {scanner_id: bytes}, or non-KeyEntry values, never verify.
    assert verify(MappingProxyType({'s.v1': fx.RESULT_KEY})) is None
    assert verify(MappingProxyType({('s.v1', entry.key_id): fx.RESULT_KEY})) is None
    # An entry filed under the wrong keyring slot is refused.
    assert verify(MappingProxyType({('s.v1', entry.key_id): fx.result_entry('other.v1')})) is None
    # A str-subclass scanner id never selects a key.
    assert verify(ring, scanner_id=fx.StrSub('s.v1')) is None


def test_process_uses_the_registry_snapshot_it_checked():
    import inspect
    src = inspect.getsource(service._process)
    assert 'assets=assets' in src
