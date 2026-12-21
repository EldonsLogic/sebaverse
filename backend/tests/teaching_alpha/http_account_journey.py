"""Qualified CI-only real HTTP/restart proof; credentials enter only through stdin."""
from pathlib import Path
import copy
import http.cookiejar
import json
import os
import re
import secrets
import signal
import selectors
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from uuid import UUID

ROOT = Path(__file__).resolve().parents[3]
ORIGIN = 'http://127.0.0.1:5175'
BASE = '/api/alpha-account'
CHECKS = ['network-cookie-csrf', 'restart-hint-deadline',
          'summary-logout-relogin', 'owner-denial-cleanup']
MARKER = 'Sebaverse synthetic account alpha: http://127.0.0.1:5175/'
OWNED_SESSION_KEYS = set()


def require(condition):
    if not condition:
        raise ValueError('journey assertion failed')


def require_gated_test_context():
    # The unchanged parent runner is the sole native/image policy authority.
    # It starts this test with its selected interpreter and sanitized environment.
    # These constraints do not independently approve or replay that policy.
    require(sys.platform == 'linux')
    require(os.environ.get('SEBAVERSE_TEST_POSTGRES') == '1'
            and os.environ.get('SEBAVERSE_ENV') == 'local'
            and os.environ.get('PSYCOPG_IMPL') == 'python'
            and os.environ.get('POSTGRES_HOST') == '127.0.0.1')
    require(all(os.environ.get(key) for key in
                ('POSTGRES_DB', 'POSTGRES_USER', 'POSTGRES_PASSWORD', 'POSTGRES_PORT')))
    require(Path(sys.executable).resolve(strict=True)
            == (ROOT / 'backend/.venv/bin/python').resolve(strict=True))
    require('.'.join(map(str, sys.version_info[:3])) == (ROOT / '.python-version').read_text().strip())


def port_closed():
    # A successful exclusive bind proves no listener remains on the exact address.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        probe.bind(('127.0.0.1', 5175))


class Server:
    def __init__(self, environment):
        self.environment = environment
        self.process = None

    def start(self):
        port_closed()
        self.process = subprocess.Popen(
            [sys.executable, str(ROOT / 'tools/run_account_alpha.py')], cwd=ROOT,
            env=self.environment, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL)
        deadline = time.monotonic() + 10
        pending = b''
        with selectors.DefaultSelector() as selector:
            selector.register(self.process.stdout, selectors.EVENT_READ)
            while time.monotonic() < deadline:
                require(self.process.poll() is None)
                if not selector.select(timeout=min(0.1, max(0, deadline-time.monotonic()))):
                    continue
                pending += os.read(self.process.stdout.fileno(), 512)
                require(len(pending) <= 2048)
                if (MARKER + '\n').encode() in pending:
                    require(self.process.poll() is None)
                    return
        raise ValueError('startup deadline')

    def stop(self):
        process, self.process = self.process, None
        if process is not None:
            if process.poll() is None:
                process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=2)
            if process.stdout:
                process.stdout.close()
        # TIME_WAIT can delay rebinding; the runner uses SO_REUSEADDR too.
        deadline = time.monotonic() + 5
        while True:
            try:
                port_closed()
                return
            except OSError:
                if time.monotonic() >= deadline:
                    raise ValueError('port cleanup failed') from None
                time.sleep(0.05)


def snapshot_cookie_jar(jar):
    # CookieJar itself contains an RLock and cannot be deep-copied. Copy only
    # the plain cookie records into a separately locked jar for the stale client.
    snapshot = http.cookiejar.CookieJar()
    for cookie in jar:
        snapshot.set_cookie(copy.deepcopy(cookie))
    return snapshot


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        return None


class Client:
    def __init__(self, jar=None):
        self.jar = jar if jar is not None else http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), NoRedirect(), urllib.request.HTTPCookieProcessor(self.jar))
        self.csrf = None

    def request(self, path, body=None, *, csrf=True, status=200, asset=False):
        require(path.startswith('/') and not path.startswith('//'))
        headers = {'Origin': ORIGIN}
        wire = None
        if body is not None:
            wire = json.dumps(body).encode()
            require(len(wire) <= 4096)
            headers['Content-Type'] = 'application/json'
            if csrf and self.csrf:
                headers['X-CSRFToken'] = self.csrf
        request = urllib.request.Request(ORIGIN + path, data=wire, headers=headers)
        try:
            response = self.opener.open(request, timeout=5)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            require(response.status == status)
            limit = 1024*1024 if asset else 16384
            payload = response.read(limit+1)
            require(len(payload) <= limit)
            if asset:
                return payload
            require(response.headers.get_content_type() == 'application/json')
            result = json.loads(payload)
        require(type(result) is dict)
        return result

    def bootstrap(self):
        result = self.request(BASE + '/bootstrap')
        self.csrf = result['csrf_token']
        require(type(self.csrf) is str and len(self.csrf) == 64)
        return result

    def login(self, owner):
        self.bootstrap()
        result = self.request(BASE + '/login', {'username': owner['username'], 'password': owner['password']})
        require(result['authenticated'] is True)
        self.csrf = result['csrf_token']
        cookies = {cookie.name: cookie for cookie in self.jar}
        OWNED_SESSION_KEYS.add(cookies['account_session'].value)
        for name in ('account_session', 'account_csrf'):
            cookie = cookies[name]
            require(cookie.path == BASE and cookie.has_nonstandard_attr('HttpOnly')
                    and cookie.get_nonstandard_attr('SameSite') == 'Strict')


def credentials():
    raw = sys.stdin.buffer.read(8193)
    require(len(raw) <= 8192)
    data = json.loads(raw)
    require(type(data) is dict and set(data) == {'a', 'b'})
    for value in data.values():
        require(type(value) is dict and set(value) == {'username', 'password', 'resource_id'})
        require(all(type(item) is str and item for item in value.values()))
        require(str(UUID(value['resource_id'])) == value['resource_id'])
    return data


def main():
    stage = CHECKS[0]
    server = None
    completed = []
    try:
        def interrupted(_signum, _frame):
            raise RuntimeError('owned helper interrupted')
        signal.signal(signal.SIGTERM, interrupted)
        owners = credentials()
        require_gated_test_context()
        environment = dict(os.environ, SEBAVERSE_ENABLE_ACCOUNT_ALPHA='1',
                           DJANGO_SECRET_KEY=secrets.token_urlsafe(64))
        os.environ.update({key: environment[key] for key in
                           ('SEBAVERSE_ENABLE_ACCOUNT_ALPHA', 'DJANGO_SECRET_KEY')})
        os.environ['DJANGO_SETTINGS_MODULE'] = 'teaching_alpha.account_settings'
        sys.path.insert(0, str(ROOT / 'backend'))
        import django
        django.setup()
        from teaching_alpha.models import OwnedLessonProgress
        from django.db import connections
        server = Server(environment)
        stage = CHECKS[0]
        server.start()
        client = Client()
        html = client.request('/', asset=True)
        require(html == (ROOT / 'web/account-alpha-dist/index.html').read_bytes())
        assets = re.findall(rb'(?:src|href)="(/assets/[^"<>]+)"', html)
        require(bool(assets))
        for encoded in assets:
            asset = encoded.decode('ascii')
            require(re.fullmatch(r'/assets/[A-Za-z0-9._-]+', asset) is not None)
            require(client.request(asset, asset=True) ==
                    (ROOT / 'web/account-alpha-dist/assets' / asset.rsplit('/', 1)[1]).read_bytes())
        client.bootstrap()
        require(client.request(BASE + '/start', {'resource_id': owners['a']['resource_id']},
                               csrf=False, status=403)['error'] == 'csrf_denied')
        client.login(owners['a'])
        started = client.request(BASE + '/start', {'resource_id': owners['a']['resource_id']})
        progress = started['progress_id']
        require(str(UUID(progress)) == progress)
        prefix = BASE + '/progress/' + progress
        view = started['view']
        require(view['stage'] == 'explanation')
        completed.append(stage)
        stage = CHECKS[1]
        view = client.request(prefix + '/action', {'revision': view['revision'],
            'command_id': 'http-enter-practice', 'action': 'continue'})
        require(view['stage'] == 'question' and view['question']['hint_allowed'])
        hint_command = {'revision': view['revision'],
                        'command_id': 'http-first-hint', 'action': 'hint'}
        view = client.request(prefix + '/action', hint_command)
        require(view['question']['hint_used'] and len(view['question']['hints']) == 1)
        deadline = OwnedLessonProgress.objects.get(pk=progress).expires_at
        server.stop()
        server.start()
        resumed = client.request(prefix + '/state')
        require(resumed == view)
        # A lost response may be retried after restart with the original command.
        # It must not reveal/spend another hint or advance the durable revision.
        require(client.request(prefix + '/action', hint_command) == view)
        require(client.request(prefix + '/state') == view)
        require(OwnedLessonProgress.objects.get(pk=progress).expires_at == deadline)
        restarted = client.request(BASE + '/start', {'resource_id': owners['a']['resource_id']})
        require(restarted == {'progress_id': progress, 'view': view})
        completed.append(stage)
        stage = CHECKS[2]
        for index in range(12):
            if view['stage'] == 'summary':
                break
            command = {'revision': view['revision'], 'command_id': 'http-complete-' + str(index)}
            if view['stage'] == 'question':
                question = view['question']
                command.update(action='answer', **({'value': '0'} if question['answer_kind'] == 'numeric'
                               else {'choice': question['choices'][0]['id']}))
            else:
                command['action'] = 'continue'
            view = client.request(prefix + '/action', command)
        require(view['stage'] == 'summary' and view['summary']['support']['first'] == 'hint')
        require(OwnedLessonProgress.objects.get(pk=progress).expires_at == deadline)
        stale = Client(snapshot_cookie_jar(client.jar))
        result = client.request(BASE + '/logout', {})
        require(result['authenticated'] is False)
        require(stale.request(prefix + '/state', status=401)['error'] == 'unauthenticated')
        client = Client()
        client.login(owners['a'])
        require(client.request(prefix + '/state') == view)
        completed.append(stage)
        stage = CHECKS[3]
        other = Client()
        other.login(owners['b'])
        require(other.request(prefix + '/state', status=404)['error'] == 'progress_not_found')
        require(other.request(prefix + '/source', status=404)['error'] == 'progress_not_found')
        require(OwnedLessonProgress.objects.get(pk=progress).expires_at == deadline)
        server.stop()
        server = None
        # These sessions use the independent HTTP secret, so the parent cannot
        # identify them by decoding with its different test settings. Track only
        # this helper's cookie keys in memory and delete exactly those rows.
        from django.contrib.sessions.models import Session as AuthSession
        AuthSession.objects.filter(session_key__in=OWNED_SESSION_KEYS).delete()
        require(not AuthSession.objects.filter(session_key__in=OWNED_SESSION_KEYS).exists())
        OWNED_SESSION_KEYS.clear()
        connections.close_all()
        completed.append(stage)
        require(completed == CHECKS)
    except Exception:
        if server is not None:
            try:
                server.stop()
            except Exception:
                stage = 'owner-denial-cleanup'
        # Never emit exception details: request objects may contain synthetic secrets.
        print('http_account_case:' + stage, file=sys.stderr)
        return 1
    print(json.dumps({'checks': completed, 'provider_calls': 'none'}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
