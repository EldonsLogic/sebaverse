"""Gated synthetic browser/HTTP coordinator; stdout is a fixed receipt only."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import selectors
import signal
import subprocess
import sys
import time
from uuid import UUID

from http_account_journey import ROOT, Server, require, require_gated_test_context, port_closed
from browser_process_owner import register_group, cleanup_registry
from browser_diagnostics import Diagnostic, NODE_REASONS, line

NODE = Path('/opt/hostedtoolcache/node/24.22.3/x64/bin/node')
BROWSER = Path('/home/runner/.cache/ms-playwright/chromium_headless_shell-1234/chrome-headless-shell-linux64/chrome-headless-shell')
BROWSER_HASH = 'e11fc9ce65c96313476f7ee9844b6fb6a9220fb048693cfe9eee00acf4170a9f'
CHECKS = ['hint-before-checkpoint', 'same-view-after-checkpoint', 'summary-after-relogin', 'owner-denial', 'authorized-source-and-independent-denial']


def client_environment(home):
    # No inherited provider/database secrets, injection variables or debug logging.
    return {'PATH': os.defpath, 'HOME': str(home), 'LANG': 'C.UTF-8', 'LC_ALL': 'C.UTF-8'}


class Frames:
    def __init__(self, stream):
        self.stream = stream
        self.pending = b''
        self.selector = selectors.DefaultSelector()
        self.selector.register(stream, selectors.EVENT_READ)
        self.total = 0

    def read(self, deadline):
        while True:
            if b'\n' in self.pending:
                line, self.pending = self.pending.split(b'\n', 1)
                if len(line) > 4096:
                    raise Diagnostic('ipc_oversized')
                try:
                    value = json.loads(line)
                except (ValueError, UnicodeError):
                    raise Diagnostic('ipc_malformed') from None
                if type(value) is not dict:
                    raise Diagnostic('ipc_malformed')
                return value
            if len(self.pending) > 4096:
                raise Diagnostic('ipc_oversized')
            if time.monotonic() >= deadline:
                raise Diagnostic('ipc_timeout')
            if not self.selector.select(timeout=min(0.1, max(0, deadline-time.monotonic()))):
                continue
            block = os.read(self.stream.fileno(), 4097)
            if not block:
                raise Diagnostic('ipc_closed')
            self.total += len(block)
            if self.total > 12288:
                raise Diagnostic('ipc_oversized')
            self.pending += block

    def close(self):
        self.selector.close()


def message(frames, deadline):
    value = frames.read(deadline)
    if value.get('type') == 'error':
        if set(value) != {'type', 'reason', 'cleanup_failed'} or type(value['cleanup_failed']) is not bool:
            raise Diagnostic('ipc_malformed')
        reason = value['reason']
        if type(reason) is str and reason in NODE_REASONS:
            raise Diagnostic('node_' + reason, cleanup_failed=value['cleanup_failed'])
        raise Diagnostic('ipc_malformed')
    return value


def register_owned(directory, pid, *, ancestor, executable):
    try:
        register_group(directory, pid, ancestor=ancestor, executable=executable)
    except Exception:
        raise Diagnostic('process_registration') from None


def send(process, value):
    process.stdin.write((json.dumps(value, allow_nan=False) + '\n').encode())
    process.stdin.flush()


def restart_checkpoint(server, row, expected_actor):
    require(str(row.learner.actor_id) == str(expected_actor))
    require(row.lesson_id == 'fractions-same-denominator' and row.lesson_version == 1)
    before = (row.expires_at, bytes(row.payload), row.core_session_id, row.authorization_generation)
    old_pid = server.process.pid
    server.stop()
    server.start()
    require(server.process.pid != old_pid)
    row.refresh_from_db()
    require((row.expires_at, bytes(row.payload), row.core_session_id, row.authorization_generation) == before)
    return before


def main():
    server = process = frames = None
    success = False
    stage = 'preflight'
    reason = 'internal_failure'
    primary_failure = None
    launcher_cleanup_failed = False
    cleanup_failed = False
    registry = None
    actor_ids = set()
    old_handlers = {number: signal.getsignal(number) for number in (signal.SIGTERM, signal.SIGINT)}
    try:
        def interrupted(_signum, _frame):
            raise RuntimeError('owned helper interrupted')
        signal.signal(signal.SIGTERM, interrupted)
        signal.signal(signal.SIGINT, interrupted)
        require_gated_test_context()
        registry = Path(os.environ['SEBAVERSE_BROWSER_PROCESS_REGISTRY'])
        raw = sys.stdin.buffer.read(8193)
        require(len(raw) <= 8192)
        fixtures = json.loads(raw)
        require(type(fixtures) is dict and set(fixtures) == {'a', 'b'})
        require(NODE.is_file() and BROWSER.is_file())
        version = subprocess.run([str(NODE), '--version'], env=client_environment(os.environ['HOME']),
                                 capture_output=True, timeout=5, check=True)
        require(version.stdout.strip() == ('v' + (ROOT / '.node-version').read_text().strip()).encode())
        # Observed executable regression identity, not a replacement for the native gate.
        with BROWSER.open('rb') as image:
            require(hashlib.file_digest(image, 'sha256').hexdigest() == BROWSER_HASH)
        environment = dict(os.environ, SEBAVERSE_ENABLE_ACCOUNT_ALPHA='1',
                           DJANGO_SECRET_KEY=secrets.token_urlsafe(64))
        os.environ.update({key: environment[key] for key in ('SEBAVERSE_ENABLE_ACCOUNT_ALPHA', 'DJANGO_SECRET_KEY')})
        os.environ['DJANGO_SETTINGS_MODULE'] = 'teaching_alpha.account_settings'
        sys.path.insert(0, str(ROOT / 'backend'))
        import django
        django.setup()
        from django.contrib.auth import get_user_model
        from django.contrib.sessions.models import Session
        from teaching_alpha.models import OwnedLessonProgress
        from django.db import connections
        actor_ids = {str(get_user_model().objects.get(username=fixtures[key]['username']).pk) for key in ('a', 'b')}
        require(len(actor_ids) == 2)
        server = Server(environment)
        server.start()
        stage = 'browser_launch'
        pending = registry / 'launch-pending'
        pending_fd = os.open(pending, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(pending_fd, 'wb') as output:
            output.write(b'pending\n')
            output.flush()
            os.fsync(output.fileno())
        process = subprocess.Popen([str(NODE), str(ROOT / 'tools/browser/run-combined-account-journey.mjs')],
            cwd=ROOT, env=client_environment(os.environ['HOME']), stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
        register_owned(registry, process.pid, ancestor=os.getpid(), executable=NODE)
        frames = Frames(process.stdout)
        deadline = time.monotonic() + 100
        send(process, fixtures)
        stage = 'browser_registration'
        ready = message(frames, deadline)
        require(set(ready) == {'type', 'browser_pid'} and ready['type'] == 'ready')
        register_owned(registry, ready['browser_pid'], ancestor=process.pid, executable=BROWSER)
        pending.unlink()
        send(process, {'type': 'ready_ack'})
        stage = 'restart'
        request = message(frames, deadline)
        require(set(request) == {'type', 'progress_id'} and request['type'] == 'restart')
        progress_id = request['progress_id']
        require(type(progress_id) is str and str(UUID(progress_id)) == progress_id)
        row = OwnedLessonProgress.objects.get(pk=progress_id)
        expected_actor = get_user_model().objects.get(username=fixtures['a']['username']).pk
        try:
            before = restart_checkpoint(server, row, expected_actor)
        except Exception:
            raise Diagnostic('restart_failed') from None
        send(process, {'type': 'restart_ack', 'progress_id': progress_id})
        stage = 'browser_journey'
        result = message(frames, deadline)
        require(result == {'type': 'result', 'checks': CHECKS, 'provider_calls': 'none'})
        process.stdin.close()
        require(process.wait(timeout=5) == 0)
        # A terminal result cannot precede extra output or a partial IPC frame.
        require(frames.pending == b'' and process.stdout.read(1) == b'')
        row.refresh_from_db()
        require(row.expires_at == before[0])
        success = True
    except Exception as error:
        if isinstance(error, Diagnostic):
            reason = error.reason
            launcher_cleanup_failed = error.cleanup_failed
        elif isinstance(error, subprocess.TimeoutExpired):
            reason = 'process_timeout'
        elif isinstance(error, OSError):
            reason = 'io_failure'
        elif isinstance(error, (ValueError, AssertionError)):
            reason = 'assertion_or_protocol'
        else:
            reason = 'internal_failure'
        primary_failure = (stage, reason)
    finally:
        clean = True
        if server is not None:
            try:
                server.stop()
            except Exception:
                clean = False
        if registry is not None:
            try:
                cleanup_registry(registry)
            except Exception:
                clean = False
        if process is not None:
            try:
                process.wait(timeout=3)
            except Exception:
                clean = False
            for pipe in (process.stdin, process.stdout):
                if pipe and not pipe.closed:
                    pipe.close()
        if frames is not None:
            frames.close()
        try:
            port_closed()
        except Exception:
            clean = False
        if actor_ids:
            try:
                # Same independent secret as the HTTP server; delete only fixture owners.
                for session in Session.objects.all():
                    if session.get_decoded().get('_auth_user_id') in actor_ids:
                        session.delete()
                require(not any(session.get_decoded().get('_auth_user_id') in actor_ids for session in Session.objects.all()))
                connections.close_all()
            except Exception:
                clean = False
        cleanup_failed = not clean
        success = success and clean
        for number, handler in old_handlers.items():
            signal.signal(number, handler)
    if success:
        print(json.dumps({'checks': CHECKS, 'provider_calls': 'none',
                          'restart_deadline_preserved': True, 'owned_cleanup': True}))
        return 0
    if primary_failure is not None:
        print(line(*primary_failure), file=sys.stderr)
    if launcher_cleanup_failed and reason != 'node_cleanup':
        print(line('cleanup', 'node_cleanup'), file=sys.stderr)
    if cleanup_failed:
        print(line('cleanup', 'cleanup_failed'), file=sys.stderr)
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
