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


def _row(**over):
    row = {'kind': 'scanner', 'id': 's.v1', 'reviewed': True, 'scope': 'authored_fixture_only',
           'source_hashes': ['a' * 64], 'definitions_sha256': 'd' * 64, 'scan_args_sha256': 'e' * 64}
    row.update(over)
    return row


def test_scanner_digests_require_one_reviewed_matching_row():
    ok = service.RuntimeAssets((_row(),))
    assert ok.scanner_digests('s.v1', 'a' * 64) == ('d' * 64, 'e' * 64)
    assert service.RuntimeAssets().scanner_digests('s.v1', 'a' * 64) is None
    assert ok.scanner_digests('x.v1', 'a' * 64) is None
    assert ok.scanner_digests('s.v1', 'b' * 64) is None
    for row in (_row(definitions_sha256=None), _row(scan_args_sha256='x'), _row(scan_args_sha256='E' * 64),
                _row(reviewed=False), _row(scope='production'), _row(kind='parser'),
                {k: v for k, v in _row().items() if k != 'definitions_sha256'}):
        assert service.RuntimeAssets((row,)).scanner_digests('s.v1', 'a' * 64) is None
    # Two reviewed rows that disagree on digests are ambiguous: neither is trusted.
    assert service.RuntimeAssets((_row(), _row(definitions_sha256='1' * 64))).scanner_digests('s.v1', 'a' * 64) is None
    assert service.RuntimeAssets((_row(), _row())).scanner_digests('s.v1', 'a' * 64) == ('d' * 64, 'e' * 64)


def test_verdict_acceptance_is_gone_and_result_keys_are_empty_server_state():
    assert not hasattr(service.RuntimeAssets, 'accepts_verdict')
    assert dict(service.SCAN_RESULT_KEYS) == {}
    with pytest.raises(TypeError):
        service.SCAN_RESULT_KEYS['s.v1'] = b'k' * 32
    for fn in (authority_bridge.SyntheticAuthorityBridge.record_clean_scan, service._process,
               service.verified_scan_result):
        assert not any('key' in name for name in inspect.signature(fn).parameters), fn
