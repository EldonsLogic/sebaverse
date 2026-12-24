"""DB-free fail-closed tests for owner-qualified synthetic persistence."""
import uuid
import pytest
from teaching_alpha.owned_progress import OwnedProgressStore


def test_selector_is_stable_and_uuid_qualified():
    key = uuid.uuid4()
    a = OwnedProgressStore(1, 'session', progress_id=key)
    b = OwnedProgressStore(2, 'other', progress_id=key)
    assert a.handle == b.handle
    assert len(a.handle) == 64
    assert a.progress_id == key


@pytest.mark.parametrize('actor,key', [(True, 'session'), (0, 'session'), (1, ''), ('1', 'session')])
def test_invalid_identity_rejected(actor, key):
    with pytest.raises(ValueError):
        OwnedProgressStore(actor, key, resource_id=uuid.uuid4())


def test_missing_anchor_rejected():
    with pytest.raises(ValueError):
        OwnedProgressStore(1, 'session')


def test_scope_requires_active_owned_operation():
    store = OwnedProgressStore(1, 'session', resource_id=uuid.uuid4())
    with pytest.raises(ValueError):
        store.scope('session', None)


def test_delete_forbidden():
    store = OwnedProgressStore(1, 'session', resource_id=uuid.uuid4())
    with pytest.raises(ValueError):
        store.delete(store.handle)


def test_wrong_handle_rejected_before_storage(monkeypatch):
    store = OwnedProgressStore(1, 'session', resource_id=uuid.uuid4())
    monkeypatch.setattr(store, '_owned_check', lambda: None)
    with pytest.raises(ValueError, match='selector'):
        store.get('0' * 64)


def test_terminal_prune_does_not_delete(monkeypatch):
    store = OwnedProgressStore(1, 'session', resource_id=uuid.uuid4())
    monkeypatch.setattr(store, '_owned_check', lambda: None)
    assert store.prune(10**12) is None


def test_snapshot_binding_includes_every_owner_boundary():
    from types import SimpleNamespace
    from datetime import datetime, timezone
    store = OwnedProgressStore(1, 'session', resource_id=uuid.uuid4())
    store.learner = SimpleNamespace(pk=uuid.uuid4(), authorization_generation=0)
    store.resource = SimpleNamespace(pk=uuid.uuid4())
    store.lesson = SimpleNamespace(lesson_id='lesson', version=1)
    store.row = SimpleNamespace(core_session_id='session', expires_at=datetime.now(timezone.utc))
    original = store._binding()
    for obj, name, value in ((store.learner, 'pk', uuid.uuid4()),
                            (store.learner, 'authorization_generation', 1),
                            (store.resource, 'pk', uuid.uuid4()),
                            (store.lesson, 'version', 2),
                            (store.row, 'core_session_id', 'other')):
        previous = getattr(obj, name)
        setattr(obj, name, value)
        assert store._binding() != original
        setattr(obj, name, previous)
