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


def _verdict(**over):
    from workers.parser.scan_verdict import ScanVerdict
    base = dict(scanner_id='s.v1', source_sha256='a' * 64, status='clean', definitions_sha256='d' * 64,
                scan_args_sha256='e' * 64)
    base.update(over)
    return ScanVerdict(**base)


def test_accepts_verdict_requires_matching_row_digests_and_clean_status():
    ok = service.RuntimeAssets((_row(),))
    assert ok.accepts_verdict(_verdict(), 'a' * 64)
    assert not service.RuntimeAssets().accepts_verdict(_verdict(), 'a' * 64)
    for bad in (_verdict(status='infected'), _verdict(scanner_id='x.v1'), _verdict(definitions_sha256='1' * 64),
                _verdict(scan_args_sha256='2' * 64), _verdict(source_sha256='b' * 64),
                {'asset_id': 's.v1', 'sha256': 'a' * 64, 'status': 'clean'}, None):
        assert not ok.accepts_verdict(bad, 'a' * 64)
    assert not ok.accepts_verdict(_verdict(), 'b' * 64)
    for row in (_row(definitions_sha256=None), _row(scan_args_sha256='x'), _row(reviewed=False),
                _row(scope='production'), _row(kind='parser'), {k: v for k, v in _row().items()
                                                                if k != 'definitions_sha256'}):
        assert not service.RuntimeAssets((row,)).accepts_verdict(_verdict(), 'a' * 64)
