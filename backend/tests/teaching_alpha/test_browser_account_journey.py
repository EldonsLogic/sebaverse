"""Offline protocol and ownership negatives; no browser/database/provider launched."""
import importlib.util
import io
import json
import os
from pathlib import Path
import runpy
import signal
import sys
from unittest.mock import patch

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import browser_account_journey as journey
import browser_process_owner as owner


def test_client_environment_excludes_database_keys_and_injection():
    with patch.dict(os.environ, {'POSTGRES_PASSWORD': 'synthetic', 'DJANGO_SECRET_KEY': 'synthetic',
                                'ANTHROPIC_API_KEY': 'synthetic', 'NODE_OPTIONS': '--inspect',
                                'LD_PRELOAD': 'synthetic', 'DEBUG': '*'}):
        assert journey.client_environment('/owned/home') == {
            'HOME': '/owned/home', 'PATH': os.defpath, 'LANG': 'C.UTF-8', 'LC_ALL': 'C.UTF-8'}


@pytest.mark.parametrize('wire', [b'[]\n', b'invalid\n', b'x'*4097+b'\n', b'', b'{"type":"ready"}'])
def test_frames_reject_bad_oversized_partial_or_closed_input(wire):
    read_fd, write_fd = os.pipe()
    os.write(write_fd, wire)
    os.close(write_fd)
    import time
    with os.fdopen(read_fd, 'rb') as stream:
        frames = journey.Frames(stream)
        try:
            with pytest.raises((ValueError, AssertionError)):
                frames.read(time.monotonic()+0.1)
        finally:
            frames.close()


def test_frames_retains_only_bounded_following_frame():
    import time
    read_fd, write_fd = os.pipe()
    os.write(write_fd, b'{"type":"ready","browser_pid":42}\n{"type":"restart"}\n')
    os.close(write_fd)
    with os.fdopen(read_fd, 'rb') as stream:
        frames = journey.Frames(stream)
        try:
            assert frames.read(time.monotonic()+1) == {'type':'ready', 'browser_pid':42}
            assert frames.read(time.monotonic()+1) == {'type':'restart'}
        finally:
            frames.close()


def test_frames_stall_times_out():
    import time
    read_fd, write_fd = os.pipe()
    with os.fdopen(read_fd, 'rb') as stream:
        frames = journey.Frames(stream)
        try:
            with pytest.raises(ValueError):
                frames.read(time.monotonic()+0.01)
        finally:
            frames.close()
            os.close(write_fd)


def test_identity_parses_start_time_after_space_containing_process_name(tmp_path):
    directory = tmp_path / '42'
    directory.mkdir()
    fields = ['S', '20', '42', '42'] + ['0']*15 + ['123456'] + ['0']*3
    (directory / 'stat').write_text('42 (name with spaces) '+ ' '.join(fields))
    got = owner.identity(42, tmp_path)
    assert got == {'pid':42, 'parent':20, 'group':42, 'session':42,
                   'start':123456, 'uid':os.getuid(), 'state':'S'}


def record(pid=42):
    return {'pid':pid, 'group':pid, 'session':pid, 'start':123, 'uid':os.getuid()}


def test_wrong_ancestry_never_registers_or_signals(tmp_path):
    tmp_path.chmod(0o700)
    info = dict(record(), parent=17, state='S')
    with patch.object(owner, 'identity', return_value=info), patch.object(owner, 'descendant', return_value=False), patch.object(owner.os, 'killpg') as kill:
        with pytest.raises(ValueError, match='unowned'):
            owner.register_group(tmp_path, 42, ancestor=99)
        kill.assert_not_called()
    assert list(tmp_path.iterdir()) == []


def test_registry_refuses_reused_or_nonleader_identity(tmp_path):
    tmp_path.chmod(0o700)
    info = dict(record(), parent=17, state='S')
    changed = dict(info, start=124)
    with patch.object(owner, 'identity', side_effect=[info,changed]):
        with pytest.raises(ValueError, match='identity changed'):
            owner.register_group(tmp_path, 42)
    with patch.object(owner, 'identity', return_value=dict(info, group=17)):
        with pytest.raises(ValueError, match='unowned'):
            owner.register_group(tmp_path, 42)


def save_record(directory):
    directory.chmod(0o700)
    target = directory / '42.json'
    target.write_text(json.dumps(record()))
    target.chmod(0o600)
    return target


def test_cleanup_signals_registered_group_even_after_leader_has_exited(tmp_path):
    save_record(tmp_path)
    child = dict(record(pid=43), group=42, session=42)
    # Leader absent; validated group member keeps group identity alive.
    with patch.object(owner, 'group_members', side_effect=[[child], [], [], [], []]), patch.object(owner.os, 'killpg') as kill:
        owner.cleanup_registry(tmp_path, grace=0)
        kill.assert_called_once_with(42, signal.SIGTERM)


def test_cleanup_escalates_stalled_registered_group(tmp_path):
    save_record(tmp_path)
    live = [dict(record(), state='S')]
    with patch.object(owner, 'group_members', side_effect=[live,live,live,[],[]]), patch.object(owner.os, 'killpg') as kill:
        owner.cleanup_registry(tmp_path, grace=0)
        assert kill.call_args_list[0].args == (42,signal.SIGTERM)
        assert kill.call_args_list[1].args == (42,signal.SIGKILL)


def test_unsafe_registry_and_symlink_refuse_without_signal(tmp_path):
    target = save_record(tmp_path)
    target.chmod(0o644)
    with patch.object(owner.os, 'killpg') as kill:
        with pytest.raises(ValueError):
            owner.cleanup_registry(tmp_path)
        kill.assert_not_called()
    target.unlink()
    (tmp_path / '42.json').symlink_to('/dev/null')
    with pytest.raises(ValueError):
        owner.cleanup_registry(tmp_path)


def test_cleanup_identity_failure_never_signals_arbitrary_group(tmp_path):
    save_record(tmp_path)
    with patch.object(owner, 'group_members', side_effect=ValueError('process group identity changed')), patch.object(owner.os, 'killpg') as kill:
        with pytest.raises(ValueError):
            owner.cleanup_registry(tmp_path)
        kill.assert_not_called()


def test_workflow_installs_browser_before_final_host_snapshot():
    root = HERE.parents[2]
    workflow = (root / '.github/workflows/skeleton.yml').read_text()
    browser = workflow.index('playwright/cli.js install --with-deps chromium')
    patch_step = workflow.index('Apply exact reviewed Ubuntu CI native patch')
    preuse = workflow.index('Real PostgreSQL migration, readiness and teardown smoke')
    assert browser < patch_step < preuse
    assert 'install --with-deps' not in workflow[preuse:]


def test_pending_launch_refuses_verified_cleanup_even_without_registered_browser(tmp_path):
    tmp_path.chmod(0o700)
    pending = tmp_path / 'launch-pending'
    pending.write_bytes(b'pending\n')
    pending.chmod(0o600)
    with pytest.raises(ValueError, match='unverifiable'):
        owner.cleanup_registry(tmp_path, grace=0)


def restart_fixture():
    from types import SimpleNamespace
    row = SimpleNamespace(learner=SimpleNamespace(actor_id=7),
        lesson_id='fractions-same-denominator', lesson_version=1,
        expires_at='fixed-expiry', payload=b'fixed-revision-and-replay',
        core_session_id='fixed', authorization_generation=1)
    row.refresh_from_db = lambda: None
    server = SimpleNamespace(process=SimpleNamespace(pid=42))
    server.stop = lambda: None
    server.start = lambda: setattr(server, 'process', SimpleNamespace(pid=43))
    return row, server


def test_restart_preserves_exact_payload_deadline_and_new_pid():
    row, server = restart_fixture()
    assert journey.restart_checkpoint(server, row, 7) == (
        'fixed-expiry', b'fixed-revision-and-replay', 'fixed', 1)


@pytest.mark.parametrize('changed', ['expiry', 'payload', 'session', 'generation', 'same_pid', 'startup_failure', 'owner', 'version'])
def test_restart_rejects_wrong_owner_drift_or_failed_start(changed):
    row, server = restart_fixture()
    if changed == 'owner': row.learner.actor_id = 8
    elif changed == 'version': row.lesson_version = 2
    elif changed == 'same_pid': server.start = lambda: None
    elif changed == 'startup_failure':
        def fail(): raise RuntimeError('synthetic start failure')
        server.start = fail
    else:
        key, value = {'expiry': ('expires_at', 'later'), 'payload': ('payload', b'different'),
            'session': ('core_session_id', 'different'), 'generation': ('authorization_generation', 2)}[changed]
        row.refresh_from_db = lambda: setattr(row, key, value)
    with pytest.raises((ValueError, RuntimeError)):
        journey.restart_checkpoint(server, row, 7)


def test_occupied_port_refuses_before_starting_server():
    import http_account_journey
    server = journey.Server({})
    with patch.object(http_account_journey, 'port_closed', side_effect=OSError('occupied')), patch.object(journey.subprocess, 'Popen') as start:
        with pytest.raises(OSError):
            server.start()
        start.assert_not_called()
    assert server.process is None


def test_browser_coordinator_refuses_mac_without_process_or_credential_output(capsys):
    with patch.object(journey, 'require_gated_test_context', side_effect=ValueError('unsupported')):
        with patch.object(journey, 'port_closed'), patch.object(journey.subprocess, 'Popen') as start:
            assert journey.main() == 1
            start.assert_not_called()
    captured = capsys.readouterr()
    assert captured.out == ''
    assert captured.err == 'combined_account_case:preflight:assertion_or_protocol\n'


def test_group_enumeration_skips_linux_init_before_identity_validation():
    from types import SimpleNamespace
    entries = [SimpleNamespace(name=name) for name in ('1', 'self', '42')]
    current = dict(record(), parent=17, state='S')
    with patch.object(owner.Path, 'iterdir', return_value=entries), patch.object(owner, 'identity', return_value=current) as inspect:
        assert owner.group_members(record()) == [current]
        inspect.assert_called_once_with(42)
