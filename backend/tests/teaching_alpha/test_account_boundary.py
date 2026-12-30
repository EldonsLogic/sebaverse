"""DB-free negative account boundary and execution-adapter isolation checks."""
from contextlib import contextmanager
from datetime import datetime, timezone
from dataclasses import replace
import os
import runpy
from pathlib import Path
from unittest.mock import patch

from django.test import Client, override_settings
from django.core.exceptions import ImproperlyConfigured
import pytest

from teaching_alpha import service, lessons


@pytest.mark.parametrize('endpoint', ['bootstrap', 'lessons', 'login', 'logout', 'start'])
def test_account_routes_disabled_without_explicit_scope(endpoint):
    with override_settings(ROOT_URLCONF='teaching_alpha.account_urls', ACCOUNT_ALPHA_ENABLED=False,
                           MIDDLEWARE=['teaching_alpha.views.AlphaBoundary'], ALLOWED_HOSTS=['127.0.0.1']):
        with patch('django.db.connection.cursor', side_effect=AssertionError('database')):
            reply = Client(HTTP_HOST='127.0.0.1:5175').get('/api/alpha-account/' + endpoint)
        assert reply.status_code == 404 and reply.json() == {'error': 'not_found'}


def test_context_adapter_is_complete_and_reset_after_exception():
    baseline = service._scope('alpha.test', lessons.get('melting-mass'))
    class Adapter:
        def scope(self, identity, lesson):
            return replace(baseline, learner_id='learner.owned')
        def allocate_revision(self, **kwargs):
            return 999
    adapter = Adapter()
    with pytest.raises(RuntimeError):
        with service._using_adapter(adapter):
            assert service._store() is adapter
            assert service._scope('alpha.test', lessons.get('melting-mass')).learner_id == 'learner.owned'
            assert service._allocate_revision() == 999
            with pytest.raises(service.AlphaError):
                with service._using_adapter(adapter):
                    pass
            raise RuntimeError('synthetic')
    assert service._scope('alpha.test', lessons.get('melting-mass')) == baseline
    assert service._store() is not adapter


def test_account_settings_refuse_missing_scope_secret_or_database():
    path = Path(__file__).resolve().parents[2] / 'teaching_alpha/account_settings.py'
    for env in ({}, {'SEBAVERSE_ENV': 'production', 'SEBAVERSE_ENABLE_ACCOUNT_ALPHA': '1'},
                {'SEBAVERSE_ENV': 'local', 'SEBAVERSE_ENABLE_ACCOUNT_ALPHA': '1'}):
        with patch.dict(os.environ, env, clear=True):
            with pytest.raises(ImproperlyConfigured):
                runpy.run_path(str(path))


def test_account_login_rejects_extra_privilege_fields_before_authentication():
    from teaching_alpha import account_views
    from django.test import RequestFactory
    request = RequestFactory().post('/api/alpha-account/login',
        data='{"username":"fixture","password":"synthetic","role":"staff"}', content_type='application/json')
    with override_settings(ACCOUNT_ALPHA_ENABLED=True, ALPHA_PROGRESS_STORE='postgres'), \
         patch('django.db.connection.vendor', 'postgresql'), \
         patch.object(account_views, 'authenticate', side_effect=AssertionError('dispatch')):
        assert account_views.login(request).status_code == 400


def test_explicit_account_settings_keep_database_sessions_and_exact_cookie_scope():
    from config import settings as base
    env = {'SEBAVERSE_ENV': 'local', 'SEBAVERSE_ENABLE_ACCOUNT_ALPHA': '1',
           'DJANGO_SECRET_KEY': 'synthetic-environment-secret-' * 3}
    path = Path(__file__).resolve().parents[2] / 'teaching_alpha/account_settings.py'
    with patch.dict(os.environ, env, clear=True), patch.object(base, 'DATABASES',
            {'default': {'ENGINE': 'django.db.backends.postgresql'}}):
        result = runpy.run_path(str(path))
    assert result['SECRET_KEY'] == env['DJANGO_SECRET_KEY']
    assert result['SESSION_ENGINE'] == 'django.contrib.sessions.backends.db'
    assert result['SESSION_COOKIE_HTTPONLY'] and result['CSRF_COOKIE_HTTPONLY']
    assert result['SESSION_COOKIE_SAMESITE'] == result['CSRF_COOKIE_SAMESITE'] == 'Strict'
    assert result['SESSION_COOKIE_PATH'] == result['CSRF_COOKIE_PATH'] == '/api/alpha-account'
    assert result['ACCOUNT_ALPHA_ENABLED'] is True


@pytest.mark.parametrize(('code', 'status', 'omit_resource'), [
    ('scope_denied', 403, True),
    ('progress_not_found', 404, True),
    ('expired_session', 410, True),
    ('authentication_required', 401, False),
    ('service_unavailable', 503, False),
    ('invalid_action', 409, False),
])
def test_lesson_list_refuses_partial_results_on_global_failure(code, status, omit_resource):
    import json
    from types import SimpleNamespace
    from django.test import RequestFactory
    from modules.access.models import ScopedResource
    from teaching_alpha import account_views

    class Store:
        lesson = lessons.LESSONS['fractions-same-denominator']

        def current(self):
            return None

        @contextmanager
        def operation(self):
            yield
            # A final authority check can fail after the list item was assembled.
            if self is second:
                raise service.AlphaError(code, status)

    second = Store()
    request = RequestFactory().get('/api/alpha-account/lessons')
    with override_settings(ACCOUNT_ALPHA_ENABLED=True, ALPHA_PROGRESS_STORE='postgres'), \
         patch('django.db.connection.vendor', 'postgresql'), \
         patch.object(account_views, '_actor', return_value=SimpleNamespace(pk=1)), \
         patch.object(ScopedResource.objects, 'filter') as resources, \
         patch.object(account_views, '_owned_store', side_effect=[Store(), second, Store()]):
        resources.return_value.order_by.return_value.values_list.return_value = [1, 2, 3]
        reply = account_views.lesson_list(request)
    body = json.loads(reply.content)
    if omit_resource:
        assert reply.status_code == 200
        assert [item['resource_id'] for item in body['lessons']] == ['1', '3']
    else:
        assert reply.status_code == status
        assert body == {'error': code}
