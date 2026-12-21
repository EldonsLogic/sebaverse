"""Offline constraints for the CI-only network probe; never start a listener."""
import io
import json
from pathlib import Path
import runpy
from types import SimpleNamespace
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[3]
HELPER = ROOT / 'backend/tests/teaching_alpha/http_account_journey.py'


def load_helper():
    return runpy.run_path(str(HELPER))


@pytest.mark.parametrize('missing', ['SEBAVERSE_TEST_POSTGRES', 'PSYCOPG_IMPL', 'POSTGRES_PASSWORD'])
def test_network_probe_refuses_missing_parent_context_before_runtime(missing):
    helper = load_helper()
    environment = {'SEBAVERSE_TEST_POSTGRES': '1', 'SEBAVERSE_ENV': 'local',
                   'PSYCOPG_IMPL': 'python', 'POSTGRES_HOST': '127.0.0.1',
                   'POSTGRES_DB': 'fake', 'POSTGRES_USER': 'fake',
                   'POSTGRES_PASSWORD': 'fake', 'POSTGRES_PORT': '5432'}
    environment.pop(missing)
    with patch.dict('os.environ', environment, clear=True), patch('sys.platform', 'linux'):
        with pytest.raises(ValueError):
            helper['require_gated_test_context']()


def test_network_probe_blocks_mac_without_opening_socket_or_emitting_credentials(capsys):
    helper = load_helper()
    owner = {'username': 'synthetic-only', 'password': 'synthetic-private-value',
             'resource_id': '11111111-1111-4111-8111-111111111111'}
    stdin = SimpleNamespace(buffer=io.BytesIO(json.dumps({'a': owner, 'b': owner}).encode()))
    with patch('sys.platform', 'darwin'), patch('sys.stdin', stdin), patch(
            'subprocess.Popen', side_effect=AssertionError('must not launch')):
        assert helper['main']() == 1
    captured = capsys.readouterr()
    assert captured.out == ''
    assert captured.err == 'http_account_case:network-cookie-csrf\n'
    assert owner['password'] not in captured.out + captured.err


def test_network_server_cleanup_kills_only_its_recorded_child_after_timeout():
    helper = load_helper()
    import subprocess
    class Child:
        stdout = io.BytesIO()
        terminated = killed = False
        calls = 0
        def poll(self): return None
        def terminate(self): self.terminated = True
        def kill(self): self.killed = True
        def wait(self, timeout):
            self.calls += 1
            if self.calls == 1: raise subprocess.TimeoutExpired('owned child', timeout)
            return 0
    server = helper['Server']({})
    child = Child()
    server.process = child
    # Replace the socket-only port check; no real listener exists in this unit test.
    with patch.dict(helper['Server'].stop.__globals__, {'port_closed': lambda: None}):
        server.stop()
    assert child.terminated and child.killed and child.stdout.closed
    assert server.process is None


def test_outer_group_cleanup_escalates_even_when_probe_leader_has_exited():
    integration = runpy.run_path(str(ROOT / 'backend/tests/test_postgres_integration.py'))
    import signal
    signals = []
    class Leader:
        pid = 991122
        waited = False
        def poll(self): return 1
        def wait(self, timeout): self.waited = True; return 1
    leader = Leader()
    def killpg(group, signum):
        assert group == leader.pid
        signals.append(signum)
    # The group's existence (0 probe) survives its exited leader; escalation is mandatory.
    with patch('os.killpg', side_effect=killpg):
        integration['_stop_account_probe_group'](leader, grace=0)
    assert signal.SIGTERM in signals and signal.SIGKILL in signals and leader.waited


def test_stale_cookie_snapshot_copies_records_without_copying_jar_lock():
    helper = load_helper()
    import http.cookiejar
    jar = http.cookiejar.CookieJar()
    cookie = http.cookiejar.Cookie(
        version=0, name='account_session', value='synthetic-value', port=None,
        port_specified=False, domain='127.0.0.1', domain_specified=False,
        domain_initial_dot=False, path='/api/alpha-account', path_specified=True,
        secure=False, expires=None, discard=True, comment=None, comment_url=None,
        rest={'HttpOnly': None, 'SameSite': 'Strict'}, rfc2109=False)
    jar.set_cookie(cookie)
    retained = helper['snapshot_cookie_jar'](jar)
    clone = next(iter(retained))
    assert clone is not cookie and clone.value == cookie.value
    assert clone.path == cookie.path and clone.has_nonstandard_attr('HttpOnly')
    assert clone.get_nonstandard_attr('SameSite') == 'Strict'
    jar.clear()
    assert len(list(jar)) == 0 and len(list(retained)) == 1


def test_parent_fixture_cleanup_captures_ids_before_model_delete_clears_pk():
    probe = runpy.run_path(str(ROOT / 'backend/tests/teaching_alpha/postgres_account_probe.py'))
    actor = SimpleNamespace(pk=42)
    created = [(actor, None, None)]
    captured = probe['fixture_actor_ids'](created)
    actor.pk = None  # Django clears this field after deletion.
    assert captured == {'42'}
    with pytest.raises(ValueError):
        probe['fixture_actor_ids'](created)
