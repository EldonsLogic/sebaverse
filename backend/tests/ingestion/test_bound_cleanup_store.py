"""Command composition uses real local closure guards, without database work."""
from io import StringIO
import os
from uuid import UUID, uuid4

import pytest
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError

from modules.ingestion.storage import PrivateObjects, WriterClosureUnavailable
from .test_cleanup_command import COMMAND, PRIVATE_MARKER, configured
from .test_manifest_storage import staged, bound_path


@pytest.fixture
def protected(configured, monkeypatch):
    plain, _, batch = configured
    store = PrivateObjects(plain.root, writer_recovery=True)
    monkeypatch.setattr(settings, 'CONSENT_CLEANUP_STORE', store)
    monkeypatch.setattr(settings, 'CONSENT_CLEANUP_PROTECTED_STORE_ENABLED', True, raising=False)
    return store, batch


@pytest.mark.parametrize('value', [False, 1, 'yes', None])
def test_protected_command_requires_exact_opt_in(protected, monkeypatch, value):
    store, batch = protected
    monkeypatch.setattr(settings, 'CONSENT_CLEANUP_PROTECTED_STORE_ENABLED', value)
    before = {entry.name: (entry.stat().st_ino, entry.read_bytes()) for entry in store.root.iterdir()}
    with pytest.raises(CommandError):
        call_command(COMMAND)
    assert {entry.name: (entry.stat().st_ino, entry.read_bytes()) for entry in store.root.iterdir()} == before
    batch.assert_not_called()


def test_protected_opt_in_does_not_upgrade_plain_store(configured, monkeypatch):
    store, _, batch = configured
    monkeypatch.setattr(settings, 'CONSENT_CLEANUP_PROTECTED_STORE_ENABLED', True, raising=False)
    with pytest.raises(CommandError):
        call_command(COMMAND)
    assert list(store.root.iterdir()) == []
    batch.assert_not_called()


@pytest.mark.parametrize('fault', ['missing', 'empty', 'nonce', 'symlink', 'open-mode'])
def test_namespace_preflight_never_repairs_invalid_state(protected, fault):
    store, batch = protected
    marker = store.root / '.source-writer-v1'
    if fault in ('missing', 'symlink'):
        marker.unlink()
        if fault == 'symlink':
            marker.symlink_to(store.root / 'missing-marker-target')
    elif fault == 'empty':
        marker.write_bytes(b'')
    elif fault == 'nonce':
        marker.write_text(str(uuid4()))
    else:
        marker.chmod(0o644)
    before = {entry.name: (entry.lstat().st_ino, entry.lstat().st_mode) for entry in store.root.iterdir()}
    with pytest.raises(CommandError) as rejected:
        call_command(COMMAND)
    assert PRIVATE_MARKER not in str(rejected.value)
    assert {entry.name: (entry.lstat().st_ino, entry.lstat().st_mode) for entry in store.root.iterdir()} == before
    batch.assert_not_called()


@pytest.mark.parametrize('kind', ['source', 'manifest', 'unbound'])
def test_command_closures_keep_borrowed_directory_and_replacement_untouched(protected, kind):
    store, batch = protected
    key = str(uuid4())
    source = store.path(key)
    source.write_bytes(b'old source')
    if kind == 'manifest':
        binding = staged(store, key=key)
        manifest = bound_path(store, binding)
    else:
        with store.source_writer(key) as writer:
            binding = writer.binding(1, uuid4())
        manifest = store.path(key, 'manifest')
        manifest.write_bytes(b'old legacy manifest')
    original = store.root.with_name('captured-protected-root')

    def run(adapter, *, limit):
        assert adapter.writer_recovery is True
        assert all(not hasattr(adapter, method) for method in ('read', 'put', 'source_writer', 'manifest_writer'))
        store.root.rename(original)
        store.root.mkdir(mode=0o700)
        source.write_bytes(b'replacement source')
        manifest.write_bytes(b'replacement manifest')
        if kind == 'unbound':
            assert adapter.purge_confirmed(key) is True
            assert adapter.purge_confirmed(key) is True
        else:
            close = adapter.closed_manifest_writer if kind == 'manifest' else adapter.closed_writer
            with close(key, binding) as guard:
                assert guard.purge_confirmed() is True
            # A guard must not close the descriptor borrowed by the next operation.
            with close(key, binding) as guard:
                assert guard.purge_confirmed() is True
        return None

    batch.side_effect = run
    output = StringIO()
    call_command(COMMAND, stdout=output)
    assert not os.path.lexists(original / source.name)
    assert not os.path.lexists(original / manifest.name)
    assert source.read_bytes() == b'replacement source'
    assert manifest.read_bytes() == b'replacement manifest'
    assert PRIVATE_MARKER not in output.getvalue() and key not in output.getvalue()


@pytest.mark.parametrize('kind', ['source', 'manifest', 'unbound'])
def test_command_cannot_bypass_real_held_writer_guard(protected, kind):
    store, batch = protected
    key = str(uuid4())
    source = store.path(key)
    source.write_bytes(b'held source')
    with store.manifest_writer(key) as writer:
        binding = writer.binding(1, uuid4())
        writer.put(b'held manifest')
    manifest = bound_path(store, binding)
    if kind == 'source':
        with store.source_writer(key) as writer:
            binding = writer.binding(1, uuid4())
    hold = store.manifest_writer if kind == 'manifest' else store.source_writer

    def run(adapter, *, limit):
        with hold(key):
            with pytest.raises(OSError):
                if kind == 'unbound':
                    adapter.purge_confirmed(key)
                else:
                    close = adapter.closed_manifest_writer if kind == 'manifest' else adapter.closed_writer
                    with close(key, binding) as guard:
                        guard.purge_confirmed()
        assert source.read_bytes() == b'held source'
        assert manifest.read_bytes() == b'held manifest'
        return None

    batch.side_effect = run
    call_command(COMMAND, stdout=StringIO())


@pytest.mark.parametrize('fault', ['stripe-missing', 'stripe-replaced', 'namespace-drift', 'binding-drift'])
@pytest.mark.parametrize('kind', ['source', 'manifest'])
def test_command_rechecks_lock_namespace_and_exact_binding(protected, fault, kind):
    store, batch = protected
    key = str(uuid4())
    store.path(key).write_bytes(b'retain source')
    if kind == 'manifest':
        binding = staged(store, key=key)
    else:
        with store.source_writer(key) as writer:
            binding = writer.binding(1, uuid4())
    before_source = store.path(key).read_bytes()

    def run(adapter, *, limit):
        if fault.startswith('stripe'):
            stripe = store.root / store._stripe(UUID(key).int % 64)
            stripe.rename(store.root / 'retained-original-stripe')
            if fault == 'stripe-replaced':
                stripe.touch(mode=0o600)
        elif fault == 'namespace-drift':
            (store.root / '.source-writer-v1').write_text(str(uuid4()))
        else:
            binding['object'] = str(uuid4())
        close = adapter.closed_manifest_writer if kind == 'manifest' else adapter.closed_writer
        with pytest.raises(WriterClosureUnavailable), close(key, binding):
            pass
        return None

    batch.side_effect = run
    call_command(COMMAND, stdout=StringIO())
    assert store.path(key).read_bytes() == before_source


@pytest.mark.parametrize('kind', ['source', 'manifest', 'unbound'])
def test_command_never_turns_failed_directory_sync_into_confirmation(protected, monkeypatch, kind):
    store, batch = protected
    key = str(uuid4())
    store.path(key).write_bytes(b'authored source')
    if kind == 'manifest':
        binding = staged(store, key=key)
    else:
        with store.source_writer(key) as writer:
            binding = writer.binding(1, uuid4())

    def run(adapter, *, limit):
        with monkeypatch.context() as fault:
            def fail_sync(_fd):
                raise OSError(PRIVATE_MARKER)
            fault.setattr(os, 'fsync', fail_sync)
            with pytest.raises(OSError):
                if kind == 'unbound':
                    adapter.purge_confirmed(key)
                else:
                    close = adapter.closed_manifest_writer if kind == 'manifest' else adapter.closed_writer
                    with close(key, binding) as guard:
                        guard.purge_confirmed()
        # An absence-only replay still needs, and now obtains, durable confirmation.
        if kind == 'unbound':
            assert adapter.purge_confirmed(key) is True
        else:
            close = adapter.closed_manifest_writer if kind == 'manifest' else adapter.closed_writer
            with close(key, binding) as guard:
                assert guard.purge_confirmed() is True
        return None

    batch.side_effect = run
    call_command(COMMAND, stdout=StringIO())


@pytest.mark.parametrize('fault', ['missing-cached-identity', 'root-replaced'])
def test_protected_preflight_requires_original_initialized_root(protected, fault):
    store, batch = protected
    if fault == 'missing-cached-identity':
        del store._writer_namespace
    else:
        old_root = store.root.with_name('before-preflight-root')
        store.root.rename(old_root)
        store.root.mkdir(mode=0o700)
    before = {entry.name: entry.lstat().st_ino for entry in store.root.iterdir()}
    with pytest.raises(CommandError):
        call_command(COMMAND)
    assert {entry.name: entry.lstat().st_ino for entry in store.root.iterdir()} == before
    batch.assert_not_called()


def test_unbound_purge_rechecks_namespace_after_preflight(protected):
    store, batch = protected
    key = str(uuid4())
    source = store.path(key)
    source.write_bytes(b'retain unbound source')

    def run(adapter, *, limit):
        (store.root / '.source-writer-v1').write_text(str(uuid4()))
        with pytest.raises(WriterClosureUnavailable):
            adapter.purge_confirmed(key)
        return None

    batch.side_effect = run
    call_command(COMMAND, stdout=StringIO())
    assert source.read_bytes() == b'retain unbound source'
