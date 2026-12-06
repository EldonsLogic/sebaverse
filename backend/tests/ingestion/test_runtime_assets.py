"""The reviewed asset registry is server-owned module state, not a caller argument (DEV-010 audit finding 1)."""
import inspect

import pytest

from modules.ingestion import authority_bridge, service


def test_process_entry_points_take_no_registry_or_assets():
    for fn in (service.process, authority_bridge.SyntheticAuthorityBridge.process_upload, service._process):
        params = inspect.signature(fn).parameters
        assert not any('asset' in name for name in params), fn
    assert list(inspect.signature(service.process).parameters) == ['upload_id', 'store', 'scanner', 'parser']


def test_extra_registry_argument_is_refused():
    with pytest.raises(TypeError):
        service.process(1, None, None, None, service.RuntimeAssets())
    with pytest.raises(TypeError):
        authority_bridge.SyntheticAuthorityBridge.process_upload(None, 1, None, None, None, service.RuntimeAssets())
    with pytest.raises(TypeError):
        service.process(1, None, None, None, assets=service.RuntimeAssets())


def test_server_registry_is_empty_by_default_and_old_default_name_is_gone():
    assert service.RUNTIME_ASSETS == service.RuntimeAssets() and service.RUNTIME_ASSETS.records == ()
    assert not hasattr(service, 'DEFAULT_ASSETS') and not hasattr(authority_bridge, 'DEFAULT_ASSETS')
    assert not service.RUNTIME_ASSETS.permits('scanner', 'fixture-scanner.v1', 'a' * 64)
