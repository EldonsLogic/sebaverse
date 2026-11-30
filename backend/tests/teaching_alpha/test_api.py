from dataclasses import replace
import json

from django.test import Client
import pytest

from teaching_alpha import service


HOST = '127.0.0.1:5175'
ORIGIN = f'http://{HOST}'


@pytest.fixture(autouse=True)
def alpha_settings(settings_override):
    pass


@pytest.fixture
def settings_override():
    from django.test import override_settings

    with override_settings(
        ROOT_URLCONF='teaching_alpha.urls',
        MIDDLEWARE=['teaching_alpha.views.AlphaBoundary', 'django.middleware.csrf.CsrfViewMiddleware'],
        CSRF_FAILURE_VIEW='teaching_alpha.views.csrf_denied',
        CSRF_COOKIE_NAME='alpha_csrf',
        CSRF_COOKIE_HTTPONLY=True,
        CSRF_COOKIE_SAMESITE='Strict',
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
    assert post(browser, 'start', {}, token).status_code == 200
    payload = cmd(0, 'continue')
    assert post(browser, 'action', payload, token).status_code == 200
    live = service._scope
    monkeypatch.setattr(service, '_scope', lambda session_id: replace(live(session_id), consent_valid=False))
    error(browser.get('/api/alpha/state'), 403, 'scope_denied')
    error(browser.get('/api/alpha/source'), 403, 'scope_denied')
    error(post(browser, 'action', payload, token), 403, 'scope_denied')
    error(post(browser, 'action', cmd(1, 'answer', 'b'), token), 403, 'scope_denied')


def test_forged_and_stale_actions_do_not_mutate(browser):
    token = csrf(browser)
    assert post(browser, 'start', {}, token).status_code == 200
    for payload in (
        {**cmd(0, 'continue'), 'grade': 'correct'}, {**cmd(0, 'continue'), 'role': 'guardian'},
        {**cmd(0, 'continue'), 'revision': True}, cmd(0, 'answer', 'alien'),
    ):
        error(post(browser, 'action', payload, token), 400, 'invalid_request')
    error(post(browser, 'action', cmd(1, 'continue'), token), 409, 'stale_revision')
    error(post(browser, 'action', cmd(0, 'answer', 'b'), token), 409, 'invalid_action')
    assert browser.get('/api/alpha/state').json()['revision'] == 0


def test_bad_or_expired_cookie_and_separate_session(browser, monkeypatch):
    time = 3000
    monkeypatch.setattr(service, 'monotonic', lambda: time)
    token = csrf(browser)
    error(browser.get('/api/alpha/state'), 410, 'session_expired')
    assert post(browser, 'start', {}, token).status_code == 200
    other = Client(enforce_csrf_checks=True, HTTP_HOST=HOST)
    other.cookies['alpha_session'] = '0' * 64
    error(other.get('/api/alpha/state'), 410, 'session_expired')
    other_token = csrf(other)
    assert post(other, 'start', {}, other_token).status_code == 200
    assert post(browser, 'action', cmd(0, 'continue'), token).status_code == 200
    assert other.get('/api/alpha/state').json()['revision'] == 0
    time += 1800
    error(browser.get('/api/alpha/state'), 410, 'session_expired')
    assert not service._sessions


@pytest.mark.parametrize(('hints', 'fresh', 'expected'), [(True, 'c', True), (False, 'a', False)])
def test_connected_session_evidence_source_and_replay(browser, hints, fresh, expected):
    token = csrf(browser)
    start = post(browser, 'start', {}, token)
    assert start.status_code == 200
    cookie = start.cookies['alpha_session']
    assert cookie['httponly'] and cookie['samesite'] == 'Strict' and not cookie['expires']
    view = start.json()
    assert view['stage'] == 'explanation' and view['revision'] == 0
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
    assert view['question']['phase'] == 'guided' and view['question']['hint'] is None
    assert set(choice['id'] for choice in view['question']['choices']) == {'a', 'b', 'c'}
    for marker in ('correct', 'rubric', 'evidence', 'event_id', 'tenant_id'):
        assert marker not in json.dumps(view)
    if hints:
        action('hint')
        assert view['question']['hint_used'] and view['question']['hint']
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
