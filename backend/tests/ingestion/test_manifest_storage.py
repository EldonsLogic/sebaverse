"""Authored local storage closure cases; these are not native worker tests."""
import os
import stat
from copy import deepcopy
from uuid import uuid4

import pytest

from modules.ingestion.storage import PrivateObjects, WriterClosureUnavailable
from .test_cleanup_consumer import MANIFEST, scenario


def staged(store, key=None, data=b'authored manifest'):
    key = key or str(uuid4())
    with store.manifest_writer(key) as writer:
        binding = writer.binding(3, uuid4())
        writer.put(data)
    return binding


def bound_path(store, binding):
    return store.root / f"{binding['object']}.{binding['generation']}.{binding['dispatch']}.manifest"


def test_exact_immutable_bound_name_and_legacy_names_remain_separate(tmp_path):
    store = PrivateObjects(tmp_path / 'private')
    binding = staged(store)
    path = bound_path(store, binding)
    assert path.read_bytes() == store.read_bound_manifest(binding) == b'authored manifest'
    assert path.stat().st_mode & 0o777 == 0o600
    assert not store.path(binding['object'], 'manifest').exists()
    with store.manifest_writer(binding['object']) as writer:
        assert writer.binding(3, binding['dispatch']) == binding
        with pytest.raises(FileExistsError):
            writer.put(b'replacement')
    assert path.read_bytes() == b'authored manifest'
    assert not store.writer_recovery
    with pytest.raises(WriterClosureUnavailable), store.source_writer(binding['object']):
        pass


@pytest.mark.parametrize('mutation', [
    {'generation': True}, {'generation': 0}, {'dispatch': '../bad'},
    {'protocol': 'other'}, {'object': str(uuid4()).upper()}, {'root': [True, 1]},
    {'extra': 'filename'}, {'namespace': str(uuid4())}, {'stripe': [0, 0]},
])
def test_malformed_or_drifted_binding_never_reads_or_purges(tmp_path, mutation):
    store = PrivateObjects(tmp_path / 'private')
    binding = staged(store)
    changed = {**deepcopy(binding), **mutation}
    with pytest.raises((OSError, ValueError)):
        store.read_bound_manifest(changed)
    with pytest.raises((OSError, ValueError)), store.closed_manifest_writer(binding['object'], changed):
        pass
    assert bound_path(store, binding).exists()


def test_read_and_closure_never_provision_missing_namespace(tmp_path):
    original = PrivateObjects(tmp_path / 'original')
    binding = staged(original)
    empty = PrivateObjects(tmp_path / 'empty')
    assert list(empty.root.iterdir()) == []
    with pytest.raises(OSError):
        empty.read_bound_manifest(binding)
    with pytest.raises(WriterClosureUnavailable), empty.closed_manifest_writer(binding['object'], binding):
        pass
    assert list(empty.root.iterdir()) == []


def test_writer_guard_blocks_closure_until_finalization_and_guard_is_single_use(tmp_path):
    store = PrivateObjects(tmp_path / 'private')
    key = str(uuid4())
    with store.manifest_writer(key) as writer:
        binding = writer.binding(1, uuid4())
        with pytest.raises(WriterClosureUnavailable), store.closed_manifest_writer(key, binding):
            pass
        writer.put(b'fixture')
        with pytest.raises(RuntimeError):
            writer.put(b'again')
        with pytest.raises(WriterClosureUnavailable), store.closed_manifest_writer(key, binding):
            pass
    with store.closed_manifest_writer(key, binding) as closure:
        assert closure.purge_confirmed() is True
    with pytest.raises(RuntimeError):
        writer.put(b'closed')


def test_bound_symlink_read_is_denied_and_closed_purge_does_not_follow_it(tmp_path):
    store = PrivateObjects(tmp_path / 'private')
    binding = staged(store)
    victim = tmp_path / 'victim'
    victim.write_bytes(b'unrelated')
    path = bound_path(store, binding)
    path.unlink()
    path.symlink_to(victim)
    with pytest.raises(OSError):
        store.read_bound_manifest(binding)
    with store.closed_manifest_writer(binding['object'], binding) as closure:
        assert closure.purge_confirmed() is True
    assert victim.read_bytes() == b'unrelated'


def test_manifest_write_uses_pinned_directory_and_restart_rejects_substituted_root(tmp_path):
    root = tmp_path / 'private'
    store = PrivateObjects(root)
    key = str(uuid4())
    with store.manifest_writer(key) as writer:
        binding = writer.binding(1, uuid4())
        moved = tmp_path / 'moved'
        root.rename(moved)
        root.mkdir(mode=0o700)
        writer.put(b'pinned fixture')
    assert not list(root.iterdir())
    assert (moved / bound_path(store, binding).name).read_bytes() == b'pinned fixture'
    with pytest.raises(OSError):
        store.read_bound_manifest(binding)
    with pytest.raises(WriterClosureUnavailable), PrivateObjects(root).closed_manifest_writer(key, binding):
        pass


def test_closure_snapshots_binding_and_checks_absence_after_directory_sync(tmp_path, monkeypatch):
    store = PrivateObjects(tmp_path / 'private')
    binding = staged(store)
    path = bound_path(store, binding)
    fsync = os.fsync
    with store.closed_manifest_writer(binding['object'], binding) as closure:
        binding['dispatch'] = str(uuid4())
        def recreate(fd):
            path.write_bytes(b'reappeared')
            fsync(fd)
        with monkeypatch.context() as fault:
            fault.setattr(os, 'fsync', recreate)
            with pytest.raises(OSError, match='remains after purge'):
                closure.purge_confirmed()
        assert path.read_bytes() == b'reappeared'
        assert closure.purge_confirmed() is True
    assert not path.exists()


def test_purge_removes_exact_binding_and_legacy_names_without_other_dispatch_or_objects(tmp_path):
    store = PrivateObjects(tmp_path / 'private')
    binding = staged(store)
    other_dispatch = staged(store, binding['object'], b'other dispatch')
    other = staged(store, data=b'other object')
    store.path(binding['object']).write_bytes(b'source')
    store.path(binding['object'], 'manifest').write_bytes(b'legacy')
    with store.closed_manifest_writer(binding['object'], binding) as closure:
        assert closure.purge_confirmed() is True
        assert closure.purge_confirmed() is True
    assert not bound_path(store, binding).exists()
    assert not store.path(binding['object']).exists()
    assert not store.path(binding['object'], 'manifest').exists()
    assert store.read_bound_manifest(other_dispatch) == b'other dispatch'
    assert store.read_bound_manifest(other) == b'other object'


def test_partial_file_and_failed_durable_purge_remain_recoverable(tmp_path, monkeypatch):
    store = PrivateObjects(tmp_path / 'private')
    key = str(uuid4())
    fsync = os.fsync
    with store.manifest_writer(key) as writer:
        binding = writer.binding(1, uuid4())

        def partial_sync(fd):
            os.ftruncate(fd, 3)
            raise OSError('authored file sync failure')

        with monkeypatch.context() as fault:
            fault.setattr(os, 'fsync', partial_sync)
            with pytest.raises(OSError, match='authored file sync failure'):
                writer.put(b'partial fixture')
    assert bound_path(store, binding).read_bytes() == b'par'
    with store.closed_manifest_writer(key, binding) as closure:
        with monkeypatch.context() as fault:
            fault.setattr(os, 'fsync', lambda fd: (_ for _ in ()).throw(OSError('durability unavailable')))
            with pytest.raises(OSError, match='durability unavailable'):
                closure.purge_confirmed()
        # Absence after a failed sync is insufficient; replay still syncs.
        calls = []
        def observe(fd):
            assert stat.S_ISDIR(os.fstat(fd).st_mode)
            calls.append(fd)
            fsync(fd)
        with monkeypatch.context() as observe_sync:
            observe_sync.setattr(os, 'fsync', observe)
            assert closure.purge_confirmed() is True
        assert len(calls) == 1


def test_bound_read_is_regular_bounded_and_old_namespace_fails_closed(tmp_path):
    store = PrivateObjects(tmp_path / 'private')
    binding = staged(store)
    with pytest.raises(ValueError):
        store.read_bound_manifest(binding, 2)
    marker = store.root / '.source-writer-v1'
    marker.write_text(str(uuid4()))
    with pytest.raises(WriterClosureUnavailable):
        store.read_bound_manifest(binding)
    restarted = PrivateObjects(store.root)
    with pytest.raises(WriterClosureUnavailable), restarted.closed_manifest_writer(binding['object'], binding):
        pass
    assert bound_path(store, binding).exists()


def manifest_row(scenario, *, pending):
    row = scenario.add_upload()
    row.id = row.pk
    scenario.store.path(str(row.pk), 'manifest').unlink()
    with scenario.store.manifest_writer(str(row.pk)) as writer:
        row.dispatch_id = uuid4()
        row.manifest_binding = writer.binding(row.generation, row.dispatch_id)
        writer.put(MANIFEST)
    row.manifest_writer_active = pending
    row.manifest_reserved_bytes = len(MANIFEST) if pending else 0
    if pending:
        scenario.quota.used_bytes -= row.manifest_bytes
        row.manifest_bytes = 0
        scenario.quota.reserved_bytes += row.manifest_reserved_bytes
    return row


@pytest.mark.parametrize('pending', [True, False])
def test_cleanup_requires_bound_closure_for_pending_and_settled_output_and_refunds_once(scenario, pending):
    row = manifest_row(scenario, pending=pending)
    binding = deepcopy(row.manifest_binding)
    with scenario.store.manifest_writer(str(row.pk)):
        scenario.run()
    assert row.status == 'withdrawn' and row.manifest_binding == binding
    assert not row.purge_confirmed and bound_path(scenario.store, binding).exists()
    assert scenario.quota.used_bytes + scenario.quota.reserved_bytes > 0
    scenario.clock.now = scenario.intent.due_at
    scenario.run()
    assert row.status == 'deleted' and row.purge_confirmed
    assert row.manifest_binding is None and not row.manifest_writer_active
    assert row.manifest_reserved_bytes == 0
    assert scenario.quota.used_bytes == scenario.quota.reserved_bytes == 0
    assert not bound_path(scenario.store, binding).exists()
    scenario.quota.save.assert_called_once()
    scenario.run()
    scenario.quota.save.assert_called_once()


def test_cleanup_sync_failure_holds_output_reservation_even_after_file_absence(scenario, monkeypatch):
    row = manifest_row(scenario, pending=True)
    binding = deepcopy(row.manifest_binding)
    with monkeypatch.context() as fault:
        fault.setattr(os, 'fsync', lambda fd: (_ for _ in ()).throw(OSError('sync failure')))
        scenario.run()
    assert not bound_path(scenario.store, binding).exists()
    assert row.manifest_binding == binding and row.manifest_reserved_bytes == len(MANIFEST)
    assert scenario.quota.reserved_bytes == len(MANIFEST) and not row.purge_confirmed
    scenario.clock.now = scenario.intent.due_at
    scenario.run()
    assert row.purge_confirmed and scenario.quota.reserved_bytes == 0


def test_cleanup_source_writer_and_manifest_binding_inconsistency_never_purges(scenario):
    row = manifest_row(scenario, pending=True)
    row.writer_active = True
    binding = deepcopy(row.manifest_binding)
    scenario.run()
    assert scenario.intent.failure_code == 'integrity_error'
    assert bound_path(scenario.store, binding).exists()
    assert scenario.store.path(str(row.pk)).exists()
    assert row.manifest_reserved_bytes == scenario.quota.reserved_bytes == len(MANIFEST)
    scenario.quota.save.assert_not_called()
