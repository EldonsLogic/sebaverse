from dataclasses import replace
from datetime import datetime, timezone
import json
import runpy

from django.core.exceptions import ImproperlyConfigured
from django.test import Client, override_settings
import pytest

from modules.curriculum.contracts import validate_bundle
from teaching_alpha import lessons, service, views


HOST = '127.0.0.1:5175'
ORIGIN = f'http://{HOST}'
LESSON = {'lesson_id': 'fractions-same-denominator'}


@pytest.fixture(autouse=True)
def settings_override():
    with override_settings(
        ROOT_URLCONF='teaching_alpha.urls',
        MIDDLEWARE=['teaching_alpha.views.AlphaBoundary', 'django.middleware.csrf.CsrfViewMiddleware'],
        CSRF_FAILURE_VIEW='teaching_alpha.views.csrf_denied',
        CSRF_COOKIE_NAME='alpha_csrf',
        CSRF_COOKIE_AGE=None,
        CSRF_COOKIE_HTTPONLY=True,
        CSRF_COOKIE_SAMESITE='Strict',
        CSRF_COOKIE_PATH='/api/alpha',
        CSRF_TRUSTED_ORIGINS=[],
        ALLOWED_HOSTS=['127.0.0.1'],
        DEBUG=False,
        DATA_UPLOAD_MAX_MEMORY_SIZE=4096,
    ):
        service._sessions.clear()
        yield
        service._sessions.clear()


@pytest.fixture
def browser():
    return Client(enforce_csrf_checks=True, HTTP_HOST=HOST)


def csrf(browser):
    response = browser.get('/api/alpha/bootstrap')
    assert response.status_code == 200
    cookie = response.cookies['alpha_csrf']
    assert cookie['httponly'] and cookie['samesite'] == 'Strict' and not cookie['expires']
    assert cookie['path'] == '/api/alpha'
    return response.json()['csrf_token']


def post(browser, path, body, token, **extra):
    return browser.post('/api/alpha/' + path, body, content_type='application/json',
                        HTTP_ORIGIN=ORIGIN, HTTP_X_CSRFTOKEN=token, **extra)


def error(response, status, code):
    assert response.status_code == status
    assert response.json() == {'error': code}
    assert response['Cache-Control'] == 'no-store'


def cmd(revision, action, choice=None, command_id=None):
    body = {'revision': revision, 'command_id': command_id or f'cmd-{revision}', 'action': action}
    if choice is not None:
        body['choice'] = choice
    return body


def test_requires_exact_transport_and_csrf(browser):
    token = csrf(browser)
    error(browser.get('/api/alpha/bootstrap', HTTP_HOST='127.0.0.1'), 403, 'invalid_host')
    error(browser.get('/api/alpha/bootstrap?fake=1'), 400, 'invalid_request')
    error(browser.post('/api/alpha/start', {}, content_type='application/json', HTTP_X_CSRFTOKEN=token),
          403, 'invalid_origin')
    error(browser.post('/api/alpha/start', {}, content_type='application/json', HTTP_ORIGIN=ORIGIN),
          403, 'csrf_denied')
    assert 'Access-Control-Allow-Origin' not in browser.get('/api/alpha/bootstrap')
    assert not service._sessions


@pytest.mark.parametrize(('content', 'status', 'code'), [
    ('{"marker":1,"marker":2}', 400, 'invalid_request'),
    ('null', 400, 'invalid_request'),
    ('{"private_marker":true}', 400, 'invalid_request'),
    (' ' * 4097, 413, 'body_too_large'),
])
def test_invalid_body_is_private_before_session_creation(browser, content, status, code):
    response = post(browser, 'start', content, csrf(browser))
    error(response, status, code)
    assert b'private_marker' not in response.content
    assert not service._sessions


def test_explicit_content_length_required(browser):
    token = csrf(browser)
    response = post(browser, 'start', '{}', token, CONTENT_LENGTH='')
    error(response, 400, 'invalid_request')
    assert not service._sessions


def test_scope_denial_covers_read_write_and_replay(browser, monkeypatch):
    token = csrf(browser)
    start = post(browser, 'start', LESSON, token)
    assert start.status_code == 200
    revision = start.json()['revision']
    payload = cmd(revision, 'continue')
    assert post(browser, 'action', payload, token).status_code == 200
    live = service._scope
    monkeypatch.setattr(service, '_scope', lambda *args: replace(live(*args), consent_valid=False))
    error(browser.get('/api/alpha/state'), 403, 'scope_denied')
    error(browser.get('/api/alpha/source'), 403, 'scope_denied')
    error(post(browser, 'action', payload, token), 403, 'scope_denied')
    error(post(browser, 'action', cmd(revision + 1, 'answer', 'b'), token), 403, 'scope_denied')


def test_forged_and_stale_actions_do_not_mutate(browser):
    token = csrf(browser)
    start = post(browser, 'start', LESSON, token)
    assert start.status_code == 200
    revision = start.json()['revision']
    for payload in (
        {**cmd(revision, 'continue'), 'grade': 'correct'}, {**cmd(revision, 'continue'), 'role': 'guardian'},
        {**cmd(revision, 'continue'), 'revision': True}, cmd(revision, 'answer', 'alien'),
    ):
        error(post(browser, 'action', payload, token), 400, 'invalid_request')
    error(post(browser, 'action', cmd(revision + 1, 'continue'), token), 409, 'stale_revision')
    error(post(browser, 'action', cmd(revision, 'answer', 'b'), token), 409, 'invalid_action')
    assert browser.get('/api/alpha/state').json()['revision'] == revision


def test_bad_or_expired_cookie_and_separate_session(browser, monkeypatch):
    time = 3000
    monkeypatch.setattr(service, 'monotonic', lambda: time)
    token = csrf(browser)
    error(browser.get('/api/alpha/state'), 410, 'session_expired')
    first = post(browser, 'start', LESSON, token)
    assert first.status_code == 200
    other = Client(enforce_csrf_checks=True, HTTP_HOST=HOST)
    other.cookies['alpha_session'] = '0' * 64
    error(other.get('/api/alpha/state'), 410, 'session_expired')
    other_token = csrf(other)
    second = post(other, 'start', LESSON, other_token)
    assert second.status_code == 200
    assert post(browser, 'action', cmd(first.json()['revision'], 'continue'), token).status_code == 200
    assert other.get('/api/alpha/state').json()['revision'] == second.json()['revision']
    time += 1800
    error(browser.get('/api/alpha/state'), 410, 'session_expired')
    assert not service._sessions


def test_replaced_shared_cookie_does_not_accept_held_old_action(browser):
    token = csrf(browser)
    first = post(browser, 'start', LESSON, token)
    assert first.status_code == 200
    held = cmd(first.json()['revision'], 'continue')
    replacement = post(browser, 'start', LESSON, token)
    assert replacement.status_code == 200
    current = replacement.json()
    assert current['stage'] == first.json()['stage'] == 'explanation'
    assert current['revision'] > held['revision'] + service.MAX_ACTIONS
    error(post(browser, 'action', held, token), 409, 'stale_revision')
    assert browser.get('/api/alpha/state').json() == current
    assert len(service._sessions) == 1


def test_fixture_is_valid_and_source_expiry_cannot_be_bypassed(browser, monkeypatch):
    sample = datetime(2026, 11, 30, tzinfo=timezone.utc)
    assert len(validate_bundle(lessons.get('fractions-same-denominator').bundle, now=sample)) == 10
    monkeypatch.setattr(service, '_utc_now', lambda: sample)
    token = csrf(browser)
    start = post(browser, 'start', LESSON, token)
    assert start.status_code == 200
    command = cmd(start.json()['revision'], 'continue')
    assert browser.get('/api/alpha/source').status_code == 200
    sample = datetime(2028, 11, 29, tzinfo=timezone.utc)
    error(browser.get('/api/alpha/source'), 503, 'source_unavailable')
    error(post(browser, 'action', command, token), 503, 'source_unavailable')
    assert next(iter(service._sessions.values())).revision == command['revision']
    error(post(browser, 'start', LESSON, token), 503, 'source_unavailable')


def test_static_route_only_serves_fixed_build_assets(browser, monkeypatch, tmp_path):
    monkeypatch.setattr(views, 'ALPHA_BUILD_DIR', tmp_path)
    (tmp_path / 'index.html').write_text('<html>authored fixture</html>', encoding='utf-8')
    assets = tmp_path / 'assets'
    assets.mkdir()
    name = 'index-ABCDEFGH.js'
    (assets / name).write_text('/* authored asset */', encoding='utf-8')
    (assets / 'index-ABCDEFGH.js.map').write_text('do not serve', encoding='utf-8')
    (assets / 'secret-ABCDEFGH.js').symlink_to(tmp_path / 'index.html')
    assert browser.get('/').status_code == 200
    script = browser.get(f'/assets/{name}')
    assert script.status_code == 200 and script['Content-Type'] == 'application/javascript'
    assert script['X-Content-Type-Options'] == 'nosniff'
    assert "connect-src 'self'" in script['Content-Security-Policy']
    for url in ('/assets/index-ABCDEFGH.js.map', '/assets/secret-ABCDEFGH.js', '/assets/../index.html',
                '/api/v1/health/', '/demo/index.html'):
        error(browser.get(url), 404, 'not_found')


def test_settings_require_local_explicit_opt_in_and_use_dummy_database(monkeypatch):
    monkeypatch.setenv('SEBAVERSE_ENV', 'local')
    monkeypatch.delenv('SEBAVERSE_ENABLE_TEACHING_ALPHA', raising=False)
    with pytest.raises(ImproperlyConfigured, match='Teaching alpha is disabled'):
        runpy.run_module('teaching_alpha.settings')
    monkeypatch.setenv('SEBAVERSE_ENABLE_TEACHING_ALPHA', '1')
    monkeypatch.delenv('SEBAVERSE_ALPHA_SECRET', raising=False)
    with pytest.raises(ImproperlyConfigured, match='ephemeral process secret'):
        runpy.run_module('teaching_alpha.settings')
    monkeypatch.setenv('SEBAVERSE_ALPHA_SECRET', 'x' * 64)
    settings = runpy.run_module('teaching_alpha.settings')
    assert settings['INSTALLED_APPS'] == []
    assert settings['DATABASES']['default']['ENGINE'] == 'django.db.backends.dummy'
    monkeypatch.setenv('SEBAVERSE_ENV', 'production')
    with pytest.raises(ImproperlyConfigured, match='Teaching alpha is disabled'):
        runpy.run_module('teaching_alpha.settings')


@pytest.mark.parametrize(('hints', 'fresh', 'expected'), [(True, 'c', True), (False, 'a', False)])
def test_connected_session_evidence_source_and_replay(browser, hints, fresh, expected):
    token = csrf(browser)
    start = post(browser, 'start', LESSON, token)
    assert start.status_code == 200
    cookie = start.cookies['alpha_session']
    assert cookie['httponly'] and cookie['samesite'] == 'Strict' and not cookie['expires']
    assert cookie['path'] == '/api/alpha'
    view = start.json()
    assert view['stage'] == 'explanation' and 0 <= view['revision'] <= service.MAX_REVISION
    source = browser.get('/api/alpha/source').json()
    assert view['body'] == source['text'] and source['provenance'] == 'original-authored' and source['version'] == 1

    def action(kind, choice=None):
        nonlocal view
        command = cmd(view['revision'], kind, choice)
        response = post(browser, 'action', command, token)
        assert response.status_code == 200, response.content
        view = response.json()
        return command

    action('continue')
    assert view['question']['phase'] == 'guided' and view['question']['hints'] == []
    assert set(choice['id'] for choice in view['question']['choices']) == {'a', 'b', 'c'}
    for marker in ('correct', 'rubric', 'evidence', 'event_id', 'tenant_id'):
        assert marker not in json.dumps(view)
    if hints:
        action('hint')
        assert view['question']['hint_used'] and view['question']['hints'] == list(lessons.get(LESSON['lesson_id']).items[0].hints)
        error(post(browser, 'action', cmd(view['revision'], 'hint', command_id='extra-hint'), token), 409, 'invalid_action')
    answer = action('answer', 'b')
    assert view['feedback']['correct'] is True
    assert post(browser, 'action', answer, token).json() == view
    error(post(browser, 'action', {**answer, 'choice': 'a'}, token), 409, 'conflicting_command')
    action('continue')
    assert view['question']['phase'] == 'practice' and not view['question']['hint_allowed']
    error(browser.get('/api/alpha/source'), 403, 'source_denied')
    assert post(browser, 'action', answer, token).json() == view
    action('answer', fresh)
    action('continue')
    assert view['stage'] == 'summary'
    assert view['summary']['first'] == {'correct': True, 'assisted': hints}
    assert view['summary']['practice'] == {'correct': expected, 'assisted': False}
    assert browser.get('/api/alpha/state').json() == view
    assert len(next(iter(service._sessions.values())).core.emitted_events) == 2
    assert post(browser, 'reset', {}, token).json() == {'reset': True}
    error(browser.get('/api/alpha/state'), 410, 'session_expired')
